"""Pure domain entities, value objects, and original NEXUS catalogs."""

from dataclasses import dataclass, field

from nexus_brawler.domain.states import LevelOutcome, SectorStatus

SUPPORTED_RESOLUTIONS: tuple[tuple[int, int], ...] = (
    (1280, 720),
    (1600, 900),
    (1920, 1080),
)

VOLUME_STEP = 10
MIN_VOLUME = 0
MAX_VOLUME = 100
VIDEO_CONFIRM_TIMEOUT_SECONDS = 10.0
INTRO_AUTO_ADVANCE_SECONDS = 3.0
MAX_DT_SECONDS = 0.05

DEFAULT_KEY_BINDINGS: dict[str, str] = {
    "MOVE_UP": "W",
    "MOVE_DOWN": "S",
    "MOVE_LEFT": "A",
    "MOVE_RIGHT": "D",
    "ATTACK_LIGHT": "J",
    "ATTACK_HEAVY": "K",
    "JUMP": "SPACE",
    "GUARD": "L",
    "PAUSE": "ESCAPE",
    "CONFIRM": "RETURN",
    "CANCEL": "BACKSPACE",
}


def _clamp_volume(value: int) -> int:
    snapped = round(value / VOLUME_STEP) * VOLUME_STEP
    return max(MIN_VOLUME, min(MAX_VOLUME, snapped))


@dataclass(frozen=True)
class AudioSettings:
    """Discrete 10%-step audio mixer configuration."""

    master_volume: int = 80
    music_volume: int = 70
    sfx_volume: int = 90

    def __post_init__(self) -> None:
        object.__setattr__(self, "master_volume", _clamp_volume(self.master_volume))
        object.__setattr__(self, "music_volume", _clamp_volume(self.music_volume))
        object.__setattr__(self, "sfx_volume", _clamp_volume(self.sfx_volume))

    def adjust(self, channel: str, delta_steps: int) -> "AudioSettings":
        """Return updated AudioSettings adjusted by discrete 10% increments."""
        delta = delta_steps * VOLUME_STEP
        if channel == "master":
            return AudioSettings(
                master_volume=_clamp_volume(self.master_volume + delta),
                music_volume=self.music_volume,
                sfx_volume=self.sfx_volume,
            )
        if channel == "music":
            return AudioSettings(
                master_volume=self.master_volume,
                music_volume=_clamp_volume(self.music_volume + delta),
                sfx_volume=self.sfx_volume,
            )
        if channel == "sfx":
            return AudioSettings(
                master_volume=self.master_volume,
                music_volume=self.music_volume,
                sfx_volume=_clamp_volume(self.sfx_volume + delta),
            )
        raise ValueError(f"Unsupported audio channel: {channel}")

    def effective_music_gain(self) -> float:
        """Compute normalized BGM gain in [0.0, 1.0]."""
        return (self.master_volume / 100.0) * (self.music_volume / 100.0)

    def effective_sfx_gain(self) -> float:
        """Compute normalized SFX gain in [0.0, 1.0]."""
        return (self.master_volume / 100.0) * (self.sfx_volume / 100.0)


@dataclass(frozen=True)
class VideoSettings:
    """Display configuration with focus-loss pause preference."""

    width: int = 1280
    height: int = 720
    fullscreen: bool = False
    pause_on_focus_loss: bool = True

    def cycle_resolution(self, step: int) -> "VideoSettings":
        """Return a new VideoSettings cycling through supported resolutions."""
        current = (self.width, self.height)
        try:
            idx = SUPPORTED_RESOLUTIONS.index(current)
        except ValueError:
            idx = 0
        next_idx = (idx + step) % len(SUPPORTED_RESOLUTIONS)
        next_w, next_h = SUPPORTED_RESOLUTIONS[next_idx]
        return VideoSettings(
            width=next_w,
            height=next_h,
            fullscreen=self.fullscreen,
            pause_on_focus_loss=self.pause_on_focus_loss,
        )

    def toggle_fullscreen(self) -> "VideoSettings":
        """Return a new VideoSettings with inverted fullscreen flag."""
        return VideoSettings(
            width=self.width,
            height=self.height,
            fullscreen=not self.fullscreen,
            pause_on_focus_loss=self.pause_on_focus_loss,
        )


@dataclass
class AppConfig:
    """Aggregate configuration persisted in SQLite app_config and backed up to JSON."""

    audio: AudioSettings = field(default_factory=AudioSettings)
    video: VideoSettings = field(default_factory=VideoSettings)
    key_bindings: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_KEY_BINDINGS))
    updated_at: str = ""


def default_app_config(updated_at: str = "") -> AppConfig:
    """Create a fresh AppConfig initialized to SPEC.md defaults."""
    return AppConfig(
        audio=AudioSettings(),
        video=VideoSettings(),
        key_bindings=dict(DEFAULT_KEY_BINDINGS),
        updated_at=updated_at,
    )


@dataclass(frozen=True)
class ArchetypeSpec:
    """Original playable synthetic unit specification."""

    archetype_id: str
    codename: str
    role: str
    max_hp: int
    move_speed: float
    light_damage: int
    heavy_damage: int
    accent_hex: str


ARCHETYPE_CATALOG: tuple[ArchetypeSpec, ...] = (
    ArchetypeSpec(
        archetype_id="NEXUS-01",
        codename="NEXUS-01 VANGUARD",
        role="BALANCED BREACHER",
        max_hp=120,
        move_speed=240.0,
        light_damage=16,
        heavy_damage=30,
        accent_hex="#00FF41",
    ),
    ArchetypeSpec(
        archetype_id="NEXUS-02",
        codename="NEXUS-02 STRIKER",
        role="HIGH-VELOCITY RUSHER",
        max_hp=100,
        move_speed=300.0,
        light_damage=18,
        heavy_damage=28,
        accent_hex="#00D4FF",
    ),
    ArchetypeSpec(
        archetype_id="NEXUS-03",
        codename="NEXUS-03 SENTINEL",
        role="ARMORED ENFORCER",
        max_hp=150,
        move_speed=195.0,
        light_damage=14,
        heavy_damage=38,
        accent_hex="#FF9540",
    ),
    ArchetypeSpec(
        archetype_id="NEXUS-04",
        codename="NEXUS-04 PHANTOM",
        role="PRECISION INTERCEPTOR",
        max_hp=110,
        move_speed=275.0,
        light_damage=20,
        heavy_damage=34,
        accent_hex="#00FF41",
    ),
)


@dataclass(frozen=True)
class SectorDefinition:
    """Static definition of an original tactical combat sector."""

    sector_id: str
    order_index: int
    title: str
    wave_count: int
    enemies_per_wave: int
    arena_width: float = 1120.0
    arena_y_min: float = 280.0
    arena_y_max: float = 540.0


SECTOR_CATALOG: tuple[SectorDefinition, ...] = (
    SectorDefinition(
        sector_id="SEC-01",
        order_index=1,
        title="SECTOR 01 // PERIMETER RELAY",
        wave_count=2,
        enemies_per_wave=3,
    ),
    SectorDefinition(
        sector_id="SEC-02",
        order_index=2,
        title="SECTOR 02 // SUBGRID FOUNDRY",
        wave_count=3,
        enemies_per_wave=3,
    ),
    SectorDefinition(
        sector_id="SEC-03",
        order_index=3,
        title="SECTOR 03 // TRANSIT CONDUIT",
        wave_count=3,
        enemies_per_wave=4,
    ),
    SectorDefinition(
        sector_id="SEC-04",
        order_index=4,
        title="SECTOR 04 // CORE CITADEL",
        wave_count=4,
        enemies_per_wave=4,
    ),
)


@dataclass
class SectorProgress:
    """Persistent progression record for one sector in one save slot."""

    slot_id: int
    sector_id: str
    status: SectorStatus
    best_score: int = 0
    best_time_ms: int | None = None


def create_initial_sectors(slot_id: int) -> list[SectorProgress]:
    """Initialize progression nodes: first sector UNLOCKED, remaining LOCKED."""
    sectors: list[SectorProgress] = []
    for sector in SECTOR_CATALOG:
        status = SectorStatus.UNLOCKED if sector.order_index == 1 else SectorStatus.LOCKED
        sectors.append(
            SectorProgress(
                slot_id=slot_id,
                sector_id=sector.sector_id,
                status=status,
                best_score=0,
                best_time_ms=None,
            )
        )
    return sectors


@dataclass
class SaveSlot:
    """Persistent campaign save slot (1..3)."""

    slot_id: int
    is_occupied: bool = False
    archetype_id: str | None = None
    level: int = 1
    score: int = 0
    credits: int = 0
    playtime_seconds: int = 0
    updated_at: str = ""

    def __post_init__(self) -> None:
        if not 1 <= self.slot_id <= 3:
            raise ValueError(f"slot_id must be between 1 and 3, got {self.slot_id}")


@dataclass
class FighterState:
    """Mutable player entity state inside an active 2.5D combat sector."""

    archetype_id: str
    x: float
    y: float
    z: float = 0.0
    vz: float = 0.0
    facing: int = 1
    hp: int = 120
    max_hp: int = 120
    move_speed: float = 240.0
    light_damage: int = 16
    heavy_damage: int = 30
    attack_cooldown: float = 0.0
    active_attack_timer: float = 0.0
    active_attack_kind: str | None = None
    guarding: bool = False
    invuln_timer: float = 0.0
    combo_count: int = 0


@dataclass
class EnemyEntity:
    """Mutable hostile synthetic unit inside an active sector wave."""

    enemy_id: int
    kind: str
    x: float
    y: float
    hp: int
    max_hp: int
    speed: float
    attack_damage: int
    attack_cooldown: float = 0.0
    hit_flash_timer: float = 0.0


@dataclass
class LevelSnapshot:
    """Complete deterministic simulation state for Pantalla_Nivel."""

    sector_id: str
    arena_width: float
    arena_y_min: float
    arena_y_max: float
    fighter: FighterState
    enemies: list[EnemyEntity]
    current_wave: int
    total_waves: int
    enemies_per_wave: int
    score: int = 0
    elapsed_seconds: float = 0.0
    outcome: LevelOutcome = LevelOutcome.IN_PROGRESS
    next_enemy_seq: int = 1


@dataclass
class SessionAuditRecord:
    """Execution lifecycle record persisted in session_audit."""

    session_id: str
    started_at: str
    ended_at: str | None = None
    exit_code: int | None = None
    notes: str = ""
