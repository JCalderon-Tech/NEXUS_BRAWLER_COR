"""TDD tests for SettingsUseCase: discrete [+]/[-] audio and 10s video rollback."""

from nexus_brawler.application.settings_use_case import SettingsUseCase
from nexus_brawler.domain.entities import default_app_config
from nexus_brawler.domain.state_machine import StateMachine
from nexus_brawler.domain.states import GameState
from tests.fakes import FakeAudioPort, FakeConfigRepository, FakeLoggerPort


def _make_settings_uc() -> tuple[SettingsUseCase, StateMachine, FakeConfigRepository, FakeAudioPort]:
    cfg = default_app_config()
    sm = StateMachine(GameState.SETTINGS)
    repo = FakeConfigRepository(cfg)
    audio = FakeAudioPort()
    logger = FakeLoggerPort()
    uc = SettingsUseCase(cfg, sm, repo, audio, logger)
    return uc, sm, repo, audio


def test_discrete_audio_adjustments_clamp_and_apply_live() -> None:
    uc, _, repo, audio = _make_settings_uc()

    updated = uc.adjust_audio("master", +1)
    assert updated.master_volume == 90
    assert audio.applied_settings[-1].master_volume == 90
    assert "cursor" in audio.cues
    assert repo.load_config().audio.master_volume == 90

    updated = uc.adjust_audio("master", +5)
    assert updated.master_volume == 100

    updated = uc.adjust_audio("sfx", -20)
    assert updated.sfx_volume == 0


def test_video_change_reverts_after_timeout_without_saving_candidate() -> None:
    uc, sm, repo, _ = _make_settings_uc()
    assert uc.config.video.width == 1280
    initial_saves = repo.save_calls

    candidate = uc.request_video_resolution_change(+1, timeout_seconds=10.0)
    assert candidate.width == 1600
    assert sm.state == GameState.VIDEO_CONFIRM

    assert not uc.tick_video_confirm(5.0)
    assert uc.tick_video_confirm(5.1)
    assert sm.state == GameState.SETTINGS
    assert uc.config.video.width == 1280
    assert repo.save_calls == initial_saves


def test_video_change_persists_when_confirmed() -> None:
    uc, sm, repo, _ = _make_settings_uc()

    uc.request_video_resolution_change(-1, timeout_seconds=10.0)
    assert uc.config.video.width == 1920
    confirmed = uc.confirm_video_change()
    assert sm.state == GameState.SETTINGS
    assert confirmed.width == 1920
    assert repo.load_config().video.width == 1920


def test_rebind_key_and_focus_loss_toggle() -> None:
    uc, _, repo, _ = _make_settings_uc()
    bindings = uc.rebind_key("ATTACK_LIGHT", "z")
    assert bindings["ATTACK_LIGHT"] == "Z"
    assert repo.load_config().key_bindings["ATTACK_LIGHT"] == "Z"

    new_focus = uc.toggle_pause_on_focus_loss()
    assert new_focus is False
    assert repo.load_config().video.pause_on_focus_loss is False
