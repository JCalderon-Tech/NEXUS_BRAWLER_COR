"""Level session use case: 60 FPS combat stepping, pause/focus/gamepad resilience."""

from nexus_brawler.application.campaign_use_case import CampaignUseCase
from nexus_brawler.domain.combat_rules import create_level_snapshot, step_level
from nexus_brawler.domain.entities import (
    ARCHETYPE_CATALOG,
    SECTOR_CATALOG,
    ArchetypeSpec,
    LevelSnapshot,
    SectorDefinition,
)
from nexus_brawler.domain.ports import AudioPort, LoggerPort
from nexus_brawler.domain.state_machine import StateMachine
from nexus_brawler.domain.states import GameState, InputAction, LevelOutcome


class LevelSessionUseCase:
    """Orchestrates active sector combat lifecycle and side effects."""

    def __init__(
        self,
        state_machine: StateMachine,
        campaign: CampaignUseCase,
        audio_port: AudioPort,
        logger: LoggerPort,
    ) -> None:
        self._state_machine = state_machine
        self._campaign = campaign
        self._audio_port = audio_port
        self._logger = logger
        self._snapshot: LevelSnapshot | None = None
        self._slot_id: int | None = None
        self._sector: SectorDefinition | None = None
        self._archetype: ArchetypeSpec | None = None

    @property
    def snapshot(self) -> LevelSnapshot | None:
        return self._snapshot

    def start_sector(self, slot_id: int, sector_id: str, archetype_id: str) -> LevelSnapshot:
        """Start an unlocked sector and transition to GameState.LEVEL."""
        if not self._campaign.can_enter_sector(slot_id, sector_id):
            raise ValueError(f"Sector {sector_id} is locked or missing for slot {slot_id}")

        sector = next((s for s in SECTOR_CATALOG if s.sector_id == sector_id), None)
        if sector is None:
            raise ValueError(f"Unknown sector_id: {sector_id}")

        archetype = next((a for a in ARCHETYPE_CATALOG if a.archetype_id == archetype_id), None)
        if archetype is None:
            raise ValueError(f"Unknown archetype_id: {archetype_id}")

        self._slot_id = slot_id
        self._sector = sector
        self._archetype = archetype
        self._snapshot = create_level_snapshot(sector, archetype)
        self._state_machine.enter_level()
        self._audio_port.set_paused(False)
        self._logger.log("INFO", "LEVEL", f"Inicio de sector {sector_id} con {archetype_id}")
        return self._snapshot

    def retry_current_sector(self) -> LevelSnapshot:
        """Reinitialize the current sector from SECTOR_SUMMARY."""
        if self._sector is None or self._archetype is None or self._slot_id is None:
            raise RuntimeError("No active sector to retry")
        self._snapshot = create_level_snapshot(self._sector, self._archetype)
        self._state_machine.retry_level()
        self._audio_port.set_paused(False)
        self._logger.log("INFO", "LEVEL", f"Reintento de sector {self._sector.sector_id}")
        return self._snapshot

    def step(self, actions: set[InputAction], dt: float) -> list[str]:
        """Advance combat simulation one tick while in GameState.LEVEL."""
        if self._state_machine.state != GameState.LEVEL or self._snapshot is None:
            return []

        events = step_level(self._snapshot, actions, dt)
        self._dispatch_audio_cues(events)

        if self._snapshot.outcome != LevelOutcome.IN_PROGRESS:
            self._state_machine.complete_level()
            if self._slot_id is not None:
                elapsed_ms = int(self._snapshot.elapsed_seconds * 1000)
                self._campaign.record_sector_result(
                    slot_id=self._slot_id,
                    sector_id=self._snapshot.sector_id,
                    victory=(self._snapshot.outcome == LevelOutcome.VICTORY),
                    score=self._snapshot.score,
                    elapsed_ms=elapsed_ms,
                )
        return events

    def _dispatch_audio_cues(self, events: list[str]) -> None:
        cue_map = {
            "PLAYER_ATTACK_LIGHT": "attack_light",
            "PLAYER_ATTACK_HEAVY": "attack_heavy",
            "PLAYER_JUMP": "jump",
            "ENEMY_HIT": "hit",
            "PLAYER_HIT": "damage",
            "PLAYER_BLOCK": "block",
            "SECTOR_VICTORY": "victory",
            "SECTOR_DEFEAT": "defeat",
        }
        for event in events:
            cue = cue_map.get(event)
            if cue:
                self._audio_port.play_sfx(cue)

    def pause(self) -> None:
        self._state_machine.pause_level()
        self._audio_port.set_paused(True)
        self._logger.log("INFO", "LEVEL", "Simulacion pausada")

    def resume(self) -> None:
        self._state_machine.resume_level()
        self._audio_port.set_paused(False)
        self._logger.log("INFO", "LEVEL", "Simulacion reanudada")

    def on_focus_lost(self, pause_on_focus_loss: bool) -> bool:
        """Pause combat and audio when window loses focus."""
        paused = self._state_machine.handle_focus_loss(pause_on_focus_loss)
        if paused:
            self._audio_port.set_paused(True)
            self._logger.log("INFO", "FOCUS", "Pausa automatica por perdida de foco")
        return paused

    def on_gamepad_disconnected(self) -> bool:
        """Pause combat cleanly when a controller disconnects mid-level."""
        paused = self._state_machine.handle_gamepad_disconnect()
        if paused:
            self._audio_port.set_paused(True)
            self._logger.log("WARN", "INPUT", "Mando desconectado; partida pausada con teclado activo")
        return paused

    def abandon_level(self) -> GameState:
        """Confirm pause exit and discard uncompleted wave state safely."""
        target = self._state_machine.confirm_exit_from_pause()
        self._snapshot = None
        self._audio_port.set_paused(False)
        self._logger.log("INFO", "LEVEL", f"Salida confirmada hacia {target.value}")
        return target
