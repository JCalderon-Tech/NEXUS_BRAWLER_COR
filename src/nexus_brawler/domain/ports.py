"""Abstract ports (hexagonal boundaries) defined by the domain layer."""

from abc import ABC, abstractmethod

from nexus_brawler.domain.entities import (
    AppConfig,
    AudioSettings,
    SaveSlot,
    SectorProgress,
    SessionAuditRecord,
)
from nexus_brawler.domain.states import InputAction, NetworkStatus


class ConfigRepository(ABC):
    """Persistence contract for application configuration and session audit."""

    @abstractmethod
    def initialize_schema(self) -> None:
        """Create tables if missing."""

    @abstractmethod
    def has_existing_config(self) -> bool:
        """Return True if app_config already exists."""

    @abstractmethod
    def load_config(self) -> AppConfig:
        """Load persisted AppConfig or default when absent."""

    @abstractmethod
    def save_config(self, config: AppConfig) -> None:
        """Persist AppConfig atomically."""

    @abstractmethod
    def record_session_start(self, record: SessionAuditRecord) -> None:
        """Insert a session audit row at startup."""

    @abstractmethod
    def record_session_end(self, session_id: str, ended_at: str, exit_code: int, notes: str = "") -> None:
        """Update session audit row on clean shutdown."""


class SaveRepository(ABC):
    """Persistence contract for the 3 campaign save slots and sector progression."""

    @abstractmethod
    def list_slots(self) -> list[SaveSlot]:
        """Return all 3 save slots ordered 1..3."""

    @abstractmethod
    def get_slot(self, slot_id: int) -> SaveSlot:
        """Return one slot by ID."""

    @abstractmethod
    def upsert_slot(self, slot: SaveSlot) -> None:
        """Create or update one save slot."""

    @abstractmethod
    def reset_slot(self, slot_id: int, updated_at: str) -> SaveSlot:
        """Clear a save slot and reset its sectors to initial state."""

    @abstractmethod
    def get_sectors(self, slot_id: int) -> list[SectorProgress]:
        """Return ordered sector progression rows for a save slot."""

    @abstractmethod
    def save_sectors(self, slot_id: int, sectors: list[SectorProgress]) -> None:
        """Persist sector progression atomically."""


class BackupPort(ABC):
    """Contract for timestamped JSON configuration backups."""

    @abstractmethod
    def create_config_backup(self, config: AppConfig, source_db: str) -> str:
        """Write config_backup_YYYYMMDD_HHMMSS.json and return its path."""


class AudioPort(ABC):
    """Contract for audio mixer lifecycle and procedural feedback."""

    @abstractmethod
    def initialize(self, settings: AudioSettings) -> bool:
        """Initialize audio backend; return False if degraded to silent fallback."""

    @abstractmethod
    def apply_settings(self, settings: AudioSettings) -> None:
        """Apply master/music/sfx volumes live."""

    @abstractmethod
    def play_sfx(self, cue: str) -> None:
        """Trigger a short synthesized sound effect cue."""

    @abstractmethod
    def start_bgm(self) -> None:
        """Start background loop if not already playing."""

    @abstractmethod
    def set_paused(self, paused: bool) -> None:
        """Pause or attenuate active audio when losing focus or pausing."""

    @abstractmethod
    def shutdown(self) -> None:
        """Release audio resources cleanly."""


class InputPort(ABC):
    """Contract for keyboard and hot-plug gamepad input polling."""

    @abstractmethod
    def poll_actions(self, bindings: dict[str, str]) -> tuple[set[InputAction], set[InputAction]]:
        """Return (pressed_now_edges, held_actions) for the current frame."""

    @abstractmethod
    def get_connected_gamepad_count(self) -> int:
        """Return active connected gamepad count."""

    @abstractmethod
    def pop_gamepad_disconnected(self) -> bool:
        """Return True once if a gamepad disconnected since the last frame."""

    @abstractmethod
    def shutdown(self) -> None:
        """Release input devices cleanly."""


class NetworkPort(ABC):
    """Contract for non-blocking local-first connectivity state."""

    @abstractmethod
    def begin_connect(self) -> None:
        """Start a non-blocking connectivity probe."""

    @abstractmethod
    def poll_status(self, dt: float) -> tuple[NetworkStatus, str]:
        """Advance/poll connectivity state and return (status, diagnostic_message)."""

    @abstractmethod
    def cancel(self) -> None:
        """Abort an ongoing connectivity attempt cleanly."""


class LoggerPort(ABC):
    """Contract for structured timestamped diagnostic logging."""

    @abstractmethod
    def log(self, level: str, component: str, message: str) -> None:
        """Write one structured ISO-8601 log entry."""

    @abstractmethod
    def close(self) -> None:
        """Flush and close the log sink."""
