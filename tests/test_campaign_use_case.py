"""TDD tests for CampaignUseCase: 3 save slots, archetype selection, sector unlocking."""

import pytest

from nexus_brawler.application.campaign_use_case import CampaignUseCase
from nexus_brawler.domain.states import SectorStatus
from tests.fakes import FakeLoggerPort, FakeSaveRepository


def test_create_slot_initializes_sec01_unlocked_and_others_locked() -> None:
    repo = FakeSaveRepository()
    uc = CampaignUseCase(repo, FakeLoggerPort())

    slots = uc.list_slots()
    assert len(slots) == 3
    assert all(not s.is_occupied for s in slots)

    slot, sectors = uc.select_or_create_slot(1)
    assert slot.is_occupied is True
    assert sectors[0].sector_id == "SEC-01"
    assert sectors[0].status == SectorStatus.UNLOCKED
    assert all(s.status == SectorStatus.LOCKED for s in sectors[1:])
    assert uc.can_enter_sector(1, "SEC-01") is True
    assert uc.can_enter_sector(1, "SEC-02") is False


def test_select_archetype_and_unlock_next_sector_on_victory() -> None:
    repo = FakeSaveRepository()
    uc = CampaignUseCase(repo, FakeLoggerPort())
    uc.select_or_create_slot(2)

    slot = uc.select_archetype(2, "NEXUS-02")
    assert slot.archetype_id == "NEXUS-02"

    updated_slot, sectors = uc.record_sector_result(
        slot_id=2,
        sector_id="SEC-01",
        victory=True,
        score=1200,
        elapsed_ms=25000,
    )
    assert updated_slot.score == 1200
    assert updated_slot.credits == 120
    assert updated_slot.playtime_seconds == 25
    assert updated_slot.level == 2
    assert sectors[0].status == SectorStatus.CLEARED
    assert sectors[0].best_score == 1200
    assert sectors[0].best_time_ms == 25000
    assert sectors[1].status == SectorStatus.UNLOCKED
    assert uc.can_enter_sector(2, "SEC-02") is True


def test_reset_slot_clears_progress_and_rejects_unknown_archetype() -> None:
    repo = FakeSaveRepository()
    uc = CampaignUseCase(repo, FakeLoggerPort())
    uc.select_or_create_slot(1)
    uc.select_archetype(1, "NEXUS-01")
    uc.record_sector_result(1, "SEC-01", victory=True, score=900, elapsed_ms=15000)

    reset_slot, sectors = uc.reset_slot(1)
    assert reset_slot.is_occupied is False
    assert reset_slot.score == 0
    assert sectors[0].status == SectorStatus.UNLOCKED
    assert sectors[1].status == SectorStatus.LOCKED

    with pytest.raises(ValueError):
        uc.select_archetype(1, "INVALID-99")
