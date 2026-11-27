"""In-memory test doubles implementing domain/ports.py for TDD."""

from copy import deepcopy

from nexus_brawler.domain.entities import (
    AppConfig,
    AudioSettings,
    SaveSlot,
    SectorProgress,
    SessionAuditRecord,
    create_initial_sectors,
    default_app_config,
)
from nexus_brawler.domain.ports import (
    AudioPort,
    BackupPort,
    ConfigRepository,
    InputPort,
    LoggerPort,
    NetworkPort,
    SaveRepository,
)
from nexus_brawler.domain.states import InputAction, NetworkStatus


class FakeConfigRepository(ConfigRepository):
    """In-memory ConfigRepository double."""

    def __init__(self, initial_config: AppConfig | None = None) -> None:
        self.schema_initialized = False
        self.config: AppConfig | None = deepcopy(initial_config)
        self.sessions: dict[str, SessionAuditRecord] = {}
        self.save_calls = 0

    def initialize_schema(self) -> None:
        self.schema_initialized = True

    def has_existing_config(self) -> bool:
        return self.config is not None

    def load_config(self) -> AppConfig:
        if self.config is None:
            return default_app_config()
        return deepcopy(self.config)

    def save_config(self, config: AppConfig) -> None:
        self.config = deepcopy(config)
        self.save_calls += 1

    def record_session_start(self, record: SessionAuditRecord) -> None:
        self.sessions[record.session_id] = deepcopy(record)

    def record_session_end(self, session_id: str, ended_at: str, exit_code: int, notes: str = "") -> None:
        rec = self.sessions[session_id]
        rec.ended_at = ended_at
        rec.exit_code = exit_code
        rec.notes = notes


class FakeSaveRepository(SaveRepository):
    """In-memory SaveRepository double for 3 save slots and sectors."""

    def __init__(self) -> None:
        self.slots: dict[int, SaveSlot] = {i: SaveSlot(slot_id=i) for i in (1, 2, 3)}
        self.sectors: dict[int, list[SectorProgress]] = {
            i: create_initial_sectors(i) for i in (1, 2, 3)
        }

    def list_slots(self) -> list[SaveSlot]:
        return [deepcopy(self.slots[i]) for i in (1, 2, 3)]

    def get_slot(self, slot_id: int) -> SaveSlot:
        return deepcopy(self.slots[slot_id])

    def upsert_slot(self, slot: SaveSlot) -> None:
        self.slots[slot.slot_id] = deepcopy(slot)

    def reset_slot(self, slot_id: int, updated_at: str) -> SaveSlot:
        fresh = SaveSlot(slot_id=slot_id, updated_at=updated_at)
        self.slots[slot_id] = fresh
        self.sectors[slot_id] = create_initial_sectors(slot_id)
        return deepcopy(fresh)

    def get_sectors(self, slot_id: int) -> list[SectorProgress]:
        return deepcopy(self.sectors[slot_id])

    def save_sectors(self, slot_id: int, sectors: list[SectorProgress]) -> None:
        self.sectors[slot_id] = deepcopy(sectors)


class FakeBackupPort(BackupPort):
    """In-memory BackupPort double."""

    def __init__(self) -> None:
        self.backups: list[tuple[AppConfig, str, str]] = []

    def create_config_backup(self, config: AppConfig, source_db: str) -> str:
        path = f"backups/config_backup_20261127_08000{len(self.backups)}.json"
        self.backups.append((deepcopy(config), source_db, path))
        return path


class FakeAudioPort(AudioPort):
    """In-memory AudioPort double with optional device-loss simulation."""

    def __init__(self, should_succeed: bool = True, teardown_log: list[str] | None = None) -> None:
        self.should_succeed = should_succeed
        self.initialized = False
        self.applied_settings: list[AudioSettings] = []
        self.cues: list[str] = []
        self.bgm_started = False
        self.paused = False
        self.shutdown_called = False
        self._teardown_log = teardown_log

    def initialize(self, settings: AudioSettings) -> bool:
        self.initialized = True
        self.applied_settings.append(settings)
        return self.should_succeed

    def apply_settings(self, settings: AudioSettings) -> None:
        self.applied_settings.append(settings)

    def play_sfx(self, cue: str) -> None:
        self.cues.append(cue)

    def start_bgm(self) -> None:
        self.bgm_started = True

    def set_paused(self, paused: bool) -> None:
        self.paused = paused

    def shutdown(self) -> None:
        self.shutdown_called = True
        if self._teardown_log is not None:
            self._teardown_log.append("audio")


class FakeInputPort(InputPort):
    """In-memory InputPort double."""

    def __init__(self, teardown_log: list[str] | None = None) -> None:
        self.gamepad_count = 0
        self.disconnected_flag = False
        self.shutdown_called = False
        self._teardown_log = teardown_log

    def poll_actions(self, bindings: dict[str, str]) -> tuple[set[InputAction], set[InputAction]]:
        return set(), set()

    def get_connected_gamepad_count(self) -> int:
        return self.gamepad_count

    def pop_gamepad_disconnected(self) -> bool:
        flag = self.disconnected_flag
        self.disconnected_flag = False
        return flag

    def shutdown(self) -> None:
        self.shutdown_called = True
        if self._teardown_log is not None:
            self._teardown_log.append("input")


class FakeNetworkPort(NetworkPort):
    """Controllable non-blocking NetworkPort double."""

    def __init__(self, target_outcome: NetworkStatus = NetworkStatus.ERROR_RETRY, delay: float = 0.5) -> None:
        self.target_outcome = target_outcome
        self.delay = delay
        self.elapsed = 0.0
        self.active = False
        self.cancelled = False

    def begin_connect(self) -> None:
        self.elapsed = 0.0
        self.active = True
        self.cancelled = False

    def poll_status(self, dt: float) -> tuple[NetworkStatus, str]:
        if self.cancelled:
            return NetworkStatus.CANCELLED, "CANCELLED"
        if not self.active:
            return NetworkStatus.OFFLINE, "OFFLINE"
        self.elapsed += dt
        if self.elapsed < self.delay:
            return NetworkStatus.CONNECTING, "PROBING"
        self.active = False
        if self.target_outcome == NetworkStatus.CONNECTED:
            return NetworkStatus.CONNECTED, "ONLINE_READY"
        return NetworkStatus.ERROR_RETRY, "GATEWAY_UNREACHABLE"

    def cancel(self) -> None:
        self.cancelled = True
        self.active = False


class FakeLoggerPort(LoggerPort):
    """In-memory LoggerPort double."""

    def __init__(self, teardown_log: list[str] | None = None) -> None:
        self.entries: list[tuple[str, str, str]] = []
        self.closed = False
        self._teardown_log = teardown_log

    def log(self, level: str, component: str, message: str) -> None:
        self.entries.append((level, component, message))

    def close(self) -> None:
        self.closed = True
        if self._teardown_log is not None:
            self._teardown_log.append("logger")
