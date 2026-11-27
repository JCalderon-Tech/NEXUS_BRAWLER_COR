"""Campaign use case: 3 save slots, archetype assignment, sector unlocking."""

from datetime import datetime

from nexus_brawler.domain.entities import (
    ARCHETYPE_CATALOG,
    SECTOR_CATALOG,
    SaveSlot,
    SectorProgress,
    create_initial_sectors,
)
from nexus_brawler.domain.ports import LoggerPort, SaveRepository
from nexus_brawler.domain.states import SectorStatus


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class CampaignUseCase:
    """Handles persistent save slots, archetype selection, and sector progression."""

    def __init__(self, save_repo: SaveRepository, logger: LoggerPort) -> None:
        self._save_repo = save_repo
        self._logger = logger

    def list_slots(self) -> list[SaveSlot]:
        """Return all 3 campaign save slots."""
        return self._save_repo.list_slots()

    def select_or_create_slot(self, slot_id: int) -> tuple[SaveSlot, list[SectorProgress]]:
        """Load an occupied slot or initialize a fresh slot with SEC-01 unlocked."""
        slot = self._save_repo.get_slot(slot_id)
        sectors = self._save_repo.get_sectors(slot_id)
        if not slot.is_occupied:
            slot = SaveSlot(
                slot_id=slot_id,
                is_occupied=True,
                archetype_id=None,
                level=1,
                score=0,
                credits=0,
                playtime_seconds=0,
                updated_at=_now_iso(),
            )
            self._save_repo.upsert_slot(slot)
            sectors = create_initial_sectors(slot_id)
            self._save_repo.save_sectors(slot_id, sectors)
            self._logger.log("INFO", "CAMPAIGN", f"Ranura {slot_id} inicializada")
        elif not sectors:
            sectors = create_initial_sectors(slot_id)
            self._save_repo.save_sectors(slot_id, sectors)
        return slot, sectors

    def reset_slot(self, slot_id: int) -> tuple[SaveSlot, list[SectorProgress]]:
        """Erase and reset a save slot and its sectors."""
        slot = self._save_repo.reset_slot(slot_id, _now_iso())
        sectors = self._save_repo.get_sectors(slot_id)
        self._logger.log("INFO", "CAMPAIGN", f"Ranura {slot_id} reiniciada")
        return slot, sectors

    def select_archetype(self, slot_id: int, archetype_id: str) -> SaveSlot:
        """Bind a validated original archetype to an active save slot."""
        valid_ids = {item.archetype_id for item in ARCHETYPE_CATALOG}
        if archetype_id not in valid_ids:
            raise ValueError(f"Unknown archetype_id: {archetype_id}")

        slot = self._save_repo.get_slot(slot_id)
        slot.is_occupied = True
        slot.archetype_id = archetype_id
        slot.updated_at = _now_iso()
        self._save_repo.upsert_slot(slot)
        self._logger.log("INFO", "CAMPAIGN", f"Ranura {slot_id} -> arquetipo {archetype_id}")
        return slot

    def get_sectors(self, slot_id: int) -> list[SectorProgress]:
        """Return sector nodes for the given slot."""
        return self._save_repo.get_sectors(slot_id)

    def can_enter_sector(self, slot_id: int, sector_id: str) -> bool:
        """Return True when sector exists and is not LOCKED."""
        sectors = self._save_repo.get_sectors(slot_id)
        for item in sectors:
            if item.sector_id == sector_id:
                return item.status != SectorStatus.LOCKED
        return False

    def record_sector_result(
        self,
        slot_id: int,
        sector_id: str,
        victory: bool,
        score: int,
        elapsed_ms: int,
    ) -> tuple[SaveSlot, list[SectorProgress]]:
        """Persist sector outcome, update best records, and unlock next sector on victory."""
        slot = self._save_repo.get_slot(slot_id)
        sectors = self._save_repo.get_sectors(slot_id)
        if not sectors:
            sectors = create_initial_sectors(slot_id)

        slot.playtime_seconds += max(0, elapsed_ms // 1000)
        slot.updated_at = _now_iso()

        if victory:
            slot.score += max(0, score)
            slot.credits += max(0, score // 10)
            cleared_idx: int | None = None
            order_map = {s.sector_id: s.order_index for s in SECTOR_CATALOG}

            for sector in sectors:
                if sector.sector_id == sector_id:
                    sector.status = SectorStatus.CLEARED
                    sector.best_score = max(sector.best_score, score)
                    if sector.best_time_ms is None or elapsed_ms < sector.best_time_ms:
                        sector.best_time_ms = elapsed_ms
                    cleared_idx = order_map.get(sector_id)

            if cleared_idx is not None:
                next_sector_id = next(
                    (s.sector_id for s in SECTOR_CATALOG if s.order_index == cleared_idx + 1),
                    None,
                )
                if next_sector_id is not None:
                    for sector in sectors:
                        if sector.sector_id == next_sector_id and sector.status == SectorStatus.LOCKED:
                            sector.status = SectorStatus.UNLOCKED

            cleared_count = sum(1 for s in sectors if s.status == SectorStatus.CLEARED)
            slot.level = max(1, 1 + cleared_count)
            self._logger.log(
                "INFO",
                "CAMPAIGN",
                f"Sector {sector_id} completado en ranura {slot_id} (score={score})",
            )
        else:
            self._logger.log(
                "INFO",
                "CAMPAIGN",
                f"Sector {sector_id} finalizado sin victoria en ranura {slot_id}",
            )

        self._save_repo.upsert_slot(slot)
        self._save_repo.save_sectors(slot_id, sectors)
        return slot, sectors
