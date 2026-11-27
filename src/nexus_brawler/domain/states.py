"""Domain enums and state-transition exceptions."""

from enum import Enum


class InvalidStateTransitionError(ValueError):
    """Raised when an operation is triggered from an incompatible GameState."""


class GameState(str, Enum):
    """Finite application screens and modal states defined in SPEC.md."""

    INTRO = "INTRO"
    MAIN_MENU = "MAIN_MENU"
    MODE_SELECT = "MODE_SELECT"
    ONLINE_CONNECTING = "ONLINE_CONNECTING"
    ONLINE_ERROR = "ONLINE_ERROR"
    SLOT_SELECT = "SLOT_SELECT"
    CHARACTER_SELECT = "CHARACTER_SELECT"
    WORLD_MAP = "WORLD_MAP"
    LEVEL = "LEVEL"
    PAUSE_MENU = "PAUSE_MENU"
    SETTINGS = "SETTINGS"
    VIDEO_CONFIRM = "VIDEO_CONFIRM"
    EXTRAS = "EXTRAS"
    SECTOR_SUMMARY = "SECTOR_SUMMARY"
    EXIT_CONFIRM_TO_MAP = "EXIT_CONFIRM_TO_MAP"
    EXIT_CONFIRM_TO_MENU = "EXIT_CONFIRM_TO_MENU"
    EXIT_CONFIRM_APP = "EXIT_CONFIRM_APP"
    SHUTDOWN = "SHUTDOWN"


class NetworkStatus(str, Enum):
    """Non-blocking local-first connectivity state."""

    OFFLINE = "OFFLINE"
    CONNECTING = "CONNECTING"
    CONNECTED = "CONNECTED"
    CANCELLED = "CANCELLED"
    ERROR_RETRY = "ERROR_RETRY"


class SectorStatus(str, Enum):
    """Progression state of a sector node on the tactical map."""

    LOCKED = "LOCKED"
    UNLOCKED = "UNLOCKED"
    CLEARED = "CLEARED"


class InputAction(str, Enum):
    """Abstract logical actions decoupled from physical keyboard/gamepad codes."""

    NAV_UP = "NAV_UP"
    NAV_DOWN = "NAV_DOWN"
    NAV_LEFT = "NAV_LEFT"
    NAV_RIGHT = "NAV_RIGHT"
    CONFIRM = "CONFIRM"
    CANCEL = "CANCEL"
    PAUSE = "PAUSE"
    MOVE_UP = "MOVE_UP"
    MOVE_DOWN = "MOVE_DOWN"
    MOVE_LEFT = "MOVE_LEFT"
    MOVE_RIGHT = "MOVE_RIGHT"
    ATTACK_LIGHT = "ATTACK_LIGHT"
    ATTACK_HEAVY = "ATTACK_HEAVY"
    JUMP = "JUMP"
    GUARD = "GUARD"


class SettingsTab(str, Enum):
    """Subsections inside Pantalla_Configuracion."""

    AUDIO = "AUDIO"
    VIDEO = "VIDEO"
    CONTROLS = "CONTROLS"


class LevelOutcome(str, Enum):
    """Outcome of a single sector combat session."""

    IN_PROGRESS = "IN_PROGRESS"
    VICTORY = "VICTORY"
    DEFEAT = "DEFEAT"
