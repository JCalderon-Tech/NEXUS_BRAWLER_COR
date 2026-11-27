"""Real integration tests for SQLite persistence, JSON timestamp backup, and TimestampLogger."""

import json
from pathlib import Path
import sqlite3

from nexus_brawler import SIGNATURE
from nexus_brawler.application.boot_use_case import BootUseCase
from nexus_brawler.application.campaign_use_case import CampaignUseCase
from nexus_brawler.application.settings_use_case import SettingsUseCase
from nexus_brawler.application.shutdown_use_case import ShutdownUseCase
from nexus_brawler.domain.state_machine import StateMachine
from nexus_brawler.domain.states import GameState, NetworkStatus, SectorStatus
from nexus_brawler.infrastructure.json_backup_service import JsonBackupService
from nexus_brawler.infrastructure.local_network_adapter import LocalNetworkAdapter
from nexus_brawler.infrastructure.sqlite_repository import SqliteRepository
from nexus_brawler.infrastructure.timestamp_logger import TimestampLogger
from tests.fakes import FakeAudioPort, FakeInputPort


def test_full_sqlite_backup_and_logger_lifecycle(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "nexus_brawler.db"
    backup_dir = tmp_path / "backups"
    log_dir = tmp_path / "logs"

    repo = SqliteRepository(db_path)
    backup = JsonBackupService(backup_dir)
    logger = TimestampLogger(log_dir)
    audio = FakeAudioPort()
    inp = FakeInputPort()

    boot = BootUseCase(repo, backup, audio, logger).execute("data/nexus_brawler.db")
    assert db_path.exists()
    backup_file = Path(boot.backup_path)
    assert backup_file.exists()

    payload = json.loads(backup_file.read_text(encoding="utf-8"))
    assert payload["signature"] == SIGNATURE
    assert payload["config"]["master_volume"] == 80

    sm = StateMachine(GameState.SETTINGS)
    settings_uc = SettingsUseCase(boot.config, sm, repo, audio, logger)
    settings_uc.adjust_audio("master", +1)

    campaign = CampaignUseCase(repo, logger)
    campaign.select_or_create_slot(1)
    campaign.select_archetype(1, "NEXUS-03")
    campaign.record_sector_result(1, "SEC-01", victory=True, score=1450, elapsed_ms=19500)

    ShutdownUseCase(sm, repo, audio, inp, logger).execute(boot.config, boot.session_id, exit_code=0)

    # Re-open SQLite independently to verify ACID persistence across restarts
    reloaded_repo = SqliteRepository(db_path)
    reloaded_cfg = reloaded_repo.load_config()
    assert reloaded_cfg.audio.master_volume == 90

    reloaded_slot = reloaded_repo.get_slot(1)
    assert reloaded_slot.is_occupied is True
    assert reloaded_slot.archetype_id == "NEXUS-03"
    assert reloaded_slot.score == 1450

    sectors = reloaded_repo.get_sectors(1)
    assert sectors[0].status == SectorStatus.CLEARED
    assert sectors[1].status == SectorStatus.UNLOCKED

    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT exit_code, ended_at FROM session_audit WHERE session_id = ?",
            (boot.session_id,),
        ).fetchone()
        assert row is not None
        assert row[0] == 0
        assert row[1] is not None

    log_text = logger.log_path.read_text(encoding="utf-8")
    assert "LAUNCHER | Backup creado:" in log_text
    assert "SHUTDOWN | Cierre limpio" in log_text


def test_local_network_adapter_non_blocking_probe_and_cancel() -> None:
    net = LocalNetworkAdapter(connect_delay_seconds=0.5)
    net.begin_connect()
    st, _ = net.poll_status(0.2)
    assert st == NetworkStatus.CONNECTING

    st, msg = net.poll_status(0.4)
    assert st == NetworkStatus.ERROR_RETRY
    assert "LOCAL_FIRST_MODE" in msg

    net.begin_connect()
    net.cancel()
    st, _ = net.poll_status(0.1)
    assert st == NetworkStatus.CANCELLED
