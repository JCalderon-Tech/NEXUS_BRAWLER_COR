"""TDD tests for BootUseCase, NetworkUseCase, and ShutdownUseCase."""

from nexus_brawler.application.boot_use_case import BootUseCase
from nexus_brawler.application.network_use_case import NetworkUseCase
from nexus_brawler.application.shutdown_use_case import ShutdownUseCase
from nexus_brawler.domain.state_machine import StateMachine
from nexus_brawler.domain.states import GameState, NetworkStatus
from tests.fakes import (
    FakeAudioPort,
    FakeBackupPort,
    FakeConfigRepository,
    FakeInputPort,
    FakeLoggerPort,
    FakeNetworkPort,
)


def test_boot_creates_backup_and_falls_back_when_audio_unavailable() -> None:
    config_repo = FakeConfigRepository()
    backup_port = FakeBackupPort()
    audio_port = FakeAudioPort(should_succeed=False)
    logger = FakeLoggerPort()

    boot = BootUseCase(config_repo, backup_port, audio_port, logger)
    result = boot.execute("data/nexus_brawler.db")

    assert config_repo.schema_initialized is True
    assert config_repo.has_existing_config() is True
    assert len(backup_port.backups) == 1
    assert result.backup_path.startswith("backups/config_backup_")
    assert result.audio_active is False
    assert result.session_id in config_repo.sessions
    assert any(level == "WARN" and comp == "AUDIO" for level, comp, _ in logger.entries)


def test_network_error_and_cancellation_return_cleanly_to_main_menu() -> None:
    sm = StateMachine(GameState.MODE_SELECT)
    net = FakeNetworkPort(target_outcome=NetworkStatus.ERROR_RETRY, delay=0.4)
    logger = FakeLoggerPort()
    uc = NetworkUseCase(sm, net, logger)

    uc.start_online_check()
    assert sm.state == GameState.ONLINE_CONNECTING

    status, _ = uc.poll(0.2)
    assert status == NetworkStatus.CONNECTING
    assert sm.state == GameState.ONLINE_CONNECTING

    status, _ = uc.poll(0.3)
    assert status == NetworkStatus.ERROR_RETRY
    assert sm.state == GameState.ONLINE_ERROR

    assert uc.cancel_and_return() == GameState.MAIN_MENU


def test_shutdown_releases_subsystems_in_order_and_closes_audit() -> None:
    teardown_order: list[str] = []
    config_repo = FakeConfigRepository()
    backup_port = FakeBackupPort()
    audio_port = FakeAudioPort(teardown_log=teardown_order)
    input_port = FakeInputPort(teardown_log=teardown_order)
    logger = FakeLoggerPort(teardown_log=teardown_order)

    boot_res = BootUseCase(config_repo, backup_port, audio_port, logger).execute("data/nexus_brawler.db")
    sm = StateMachine(GameState.EXIT_CONFIRM_APP)
    shutdown = ShutdownUseCase(sm, config_repo, audio_port, input_port, logger)
    shutdown.execute(boot_res.config, boot_res.session_id, exit_code=0)

    assert sm.state == GameState.SHUTDOWN
    assert teardown_order == ["audio", "input", "logger"]
    assert config_repo.sessions[boot_res.session_id].exit_code == 0
    assert config_repo.sessions[boot_res.session_id].ended_at is not None
