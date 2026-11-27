"""TDD tests for 2.5D combat rules and LevelSessionUseCase."""

import pytest

from nexus_brawler.application.campaign_use_case import CampaignUseCase
from nexus_brawler.application.level_session_use_case import LevelSessionUseCase
from nexus_brawler.domain.combat_rules import create_level_snapshot, step_level
from nexus_brawler.domain.entities import ARCHETYPE_CATALOG, SECTOR_CATALOG
from nexus_brawler.domain.state_machine import StateMachine
from nexus_brawler.domain.states import GameState, InputAction, LevelOutcome, SectorStatus
from tests.fakes import FakeAudioPort, FakeLoggerPort, FakeSaveRepository


def test_combat_movement_clamps_bounds_and_dt() -> None:
    snap = create_level_snapshot(SECTOR_CATALOG[0], ARCHETYPE_CATALOG[0])
    step_level(snap, {InputAction.MOVE_LEFT, InputAction.MOVE_UP}, dt=5.0)
    assert snap.elapsed_seconds <= 0.05
    assert snap.fighter.x >= 48.0
    assert snap.fighter.y >= snap.arena_y_min


def test_combat_jump_and_attack_defeats_enemies_across_waves() -> None:
    snap = create_level_snapshot(SECTOR_CATALOG[0], ARCHETYPE_CATALOG[1])
    events = step_level(snap, {InputAction.JUMP}, dt=0.016)
    assert "PLAYER_JUMP" in events
    assert snap.fighter.z > 0.0

    # Position fighter directly in front of all wave enemies to verify wave clear -> victory
    while snap.outcome == LevelOutcome.IN_PROGRESS:
        target = snap.enemies[0]
        snap.fighter.x = target.x - 40.0
        snap.fighter.y = target.y
        snap.fighter.z = 0.0
        snap.fighter.vz = 0.0
        snap.fighter.facing = 1
        snap.fighter.attack_cooldown = 0.0
        step_level(snap, {InputAction.ATTACK_HEAVY}, dt=0.016)

    assert snap.outcome == LevelOutcome.VICTORY
    assert snap.score >= 500


def test_level_session_blocks_locked_sector_and_persists_victory() -> None:
    repo = FakeSaveRepository()
    logger = FakeLoggerPort()
    audio = FakeAudioPort()
    campaign = CampaignUseCase(repo, logger)
    campaign.select_or_create_slot(1)
    campaign.select_archetype(1, "NEXUS-01")

    sm = StateMachine(GameState.WORLD_MAP)
    session = LevelSessionUseCase(sm, campaign, audio, logger)

    with pytest.raises(ValueError):
        session.start_sector(1, "SEC-02", "NEXUS-01")

    snap = session.start_sector(1, "SEC-01", "NEXUS-01")
    assert sm.state == GameState.LEVEL

    assert session.on_focus_lost(pause_on_focus_loss=True) is True
    assert sm.state == GameState.PAUSE_MENU
    assert audio.paused is True

    session.resume()
    assert sm.state == GameState.LEVEL
    assert audio.paused is False

    # Clear all enemies through LevelSessionUseCase.step to verify persistence
    while sm.state == GameState.LEVEL:
        target = snap.enemies[0]
        snap.fighter.x = target.x - 36.0
        snap.fighter.y = target.y
        snap.fighter.facing = 1
        snap.fighter.attack_cooldown = 0.0
        session.step({InputAction.ATTACK_HEAVY}, dt=0.016)

    assert sm.state == GameState.SECTOR_SUMMARY
    sectors = campaign.get_sectors(1)
    assert sectors[0].status == SectorStatus.CLEARED
    assert sectors[1].status == SectorStatus.UNLOCKED
    assert "victory" in audio.cues


def test_abandon_level_keeps_saved_sectors_intact() -> None:
    repo = FakeSaveRepository()
    logger = FakeLoggerPort()
    audio = FakeAudioPort()
    campaign = CampaignUseCase(repo, logger)
    campaign.select_or_create_slot(1)
    campaign.select_archetype(1, "NEXUS-01")

    sm = StateMachine(GameState.WORLD_MAP)
    session = LevelSessionUseCase(sm, campaign, audio, logger)
    session.start_sector(1, "SEC-01", "NEXUS-01")
    session.pause()
    sm.request_exit_from_pause(GameState.WORLD_MAP)
    dest = session.abandon_level()

    assert dest == GameState.WORLD_MAP
    assert session.snapshot is None
    assert campaign.get_sectors(1)[0].status == SectorStatus.UNLOCKED
