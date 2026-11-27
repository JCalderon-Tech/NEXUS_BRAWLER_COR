"""Pure deterministic state machine implementing SPEC.md Section 2."""

from nexus_brawler.domain.entities import (
    INTRO_AUTO_ADVANCE_SECONDS,
    VIDEO_CONFIRM_TIMEOUT_SECONDS,
    VideoSettings,
)
from nexus_brawler.domain.states import GameState, InvalidStateTransitionError


class StateMachine:
    """Manages valid screen/modal transitions and timers without UI dependencies."""

    def __init__(self, initial_state: GameState = GameState.INTRO) -> None:
        self._state: GameState = initial_state
        self._intro_elapsed: float = 0.0
        self._settings_return_state: GameState = GameState.MAIN_MENU
        self._previous_video_settings: VideoSettings | None = None
        self._video_confirm_remaining: float = 0.0

    @property
    def state(self) -> GameState:
        return self._state

    @property
    def intro_elapsed(self) -> float:
        return self._intro_elapsed

    @property
    def settings_return_state(self) -> GameState:
        return self._settings_return_state

    @property
    def video_confirm_remaining(self) -> float:
        return self._video_confirm_remaining

    @property
    def previous_video_settings(self) -> VideoSettings | None:
        return self._previous_video_settings

    def _require(self, *allowed: GameState) -> None:
        if self._state not in allowed:
            allowed_names = ", ".join(s.value for s in allowed)
            raise InvalidStateTransitionError(
                f"Action not allowed in state {self._state.value}; expected one of [{allowed_names}]"
            )

    def advance_intro(self, dt: float, confirmed: bool = False) -> GameState:
        """Advance INTRO timer or skip to MAIN_MENU on confirmation."""
        self._require(GameState.INTRO)
        self._intro_elapsed += max(0.0, dt)
        if confirmed or self._intro_elapsed >= INTRO_AUTO_ADVANCE_SECONDS:
            self._state = GameState.MAIN_MENU
        return self._state

    def open_mode_select(self) -> GameState:
        self._require(GameState.MAIN_MENU)
        self._state = GameState.MODE_SELECT
        return self._state

    def open_settings(self) -> GameState:
        self._require(GameState.MAIN_MENU, GameState.PAUSE_MENU)
        self._settings_return_state = self._state
        self._state = GameState.SETTINGS
        return self._state

    def close_settings(self) -> GameState:
        self._require(GameState.SETTINGS)
        self._state = self._settings_return_state
        return self._state

    def open_extras(self) -> GameState:
        self._require(GameState.MAIN_MENU)
        self._state = GameState.EXTRAS
        return self._state

    def open_exit_app_confirm(self) -> GameState:
        self._require(GameState.MAIN_MENU)
        self._state = GameState.EXIT_CONFIRM_APP
        return self._state

    def cancel_exit_app(self) -> GameState:
        self._require(GameState.EXIT_CONFIRM_APP)
        self._state = GameState.MAIN_MENU
        return self._state

    def confirm_exit_app(self) -> GameState:
        self._require(
            GameState.EXIT_CONFIRM_APP,
            GameState.MAIN_MENU,
            GameState.MODE_SELECT,
            GameState.SETTINGS,
            GameState.EXTRAS,
            GameState.SLOT_SELECT,
            GameState.CHARACTER_SELECT,
            GameState.WORLD_MAP,
            GameState.PAUSE_MENU,
            GameState.LEVEL,
            GameState.SECTOR_SUMMARY,
            GameState.ONLINE_CONNECTING,
            GameState.ONLINE_ERROR,
            GameState.VIDEO_CONFIRM,
            GameState.EXIT_CONFIRM_TO_MAP,
            GameState.EXIT_CONFIRM_TO_MENU,
            GameState.INTRO,
        )
        self._state = GameState.SHUTDOWN
        return self._state

    def begin_video_confirm(
        self,
        previous_video: VideoSettings,
        timeout_seconds: float = VIDEO_CONFIRM_TIMEOUT_SECONDS,
    ) -> GameState:
        self._require(GameState.SETTINGS)
        self._previous_video_settings = previous_video
        self._video_confirm_remaining = max(0.1, timeout_seconds)
        self._state = GameState.VIDEO_CONFIRM
        return self._state

    def tick_video_confirm(self, dt: float) -> tuple[bool, VideoSettings | None]:
        """Tick the 10 s video confirmation countdown. Returns (timed_out, previous_video)."""
        self._require(GameState.VIDEO_CONFIRM)
        self._video_confirm_remaining = max(0.0, self._video_confirm_remaining - max(0.0, dt))
        if self._video_confirm_remaining <= 0.0:
            rollback = self._previous_video_settings
            self._previous_video_settings = None
            self._state = GameState.SETTINGS
            return True, rollback
        return False, None

    def confirm_video_change(self) -> GameState:
        self._require(GameState.VIDEO_CONFIRM)
        self._previous_video_settings = None
        self._video_confirm_remaining = 0.0
        self._state = GameState.SETTINGS
        return self._state

    def cancel_video_change(self) -> VideoSettings | None:
        self._require(GameState.VIDEO_CONFIRM)
        rollback = self._previous_video_settings
        self._previous_video_settings = None
        self._video_confirm_remaining = 0.0
        self._state = GameState.SETTINGS
        return rollback

    def enter_local_slots(self) -> GameState:
        self._require(GameState.MODE_SELECT, GameState.ONLINE_CONNECTING)
        self._state = GameState.SLOT_SELECT
        return self._state

    def enter_online_connecting(self) -> GameState:
        self._require(GameState.MODE_SELECT)
        self._state = GameState.ONLINE_CONNECTING
        return self._state

    def on_online_connected(self) -> GameState:
        self._require(GameState.ONLINE_CONNECTING)
        self._state = GameState.SLOT_SELECT
        return self._state

    def on_online_error(self) -> GameState:
        self._require(GameState.ONLINE_CONNECTING)
        self._state = GameState.ONLINE_ERROR
        return self._state

    def cancel_online(self) -> GameState:
        self._require(GameState.ONLINE_CONNECTING, GameState.ONLINE_ERROR)
        self._state = GameState.MAIN_MENU
        return self._state

    def enter_character_select(self) -> GameState:
        self._require(GameState.SLOT_SELECT, GameState.WORLD_MAP)
        self._state = GameState.CHARACTER_SELECT
        return self._state

    def enter_world_map(self) -> GameState:
        self._require(
            GameState.CHARACTER_SELECT,
            GameState.EXIT_CONFIRM_TO_MAP,
            GameState.SECTOR_SUMMARY,
        )
        self._state = GameState.WORLD_MAP
        return self._state

    def enter_level(self) -> GameState:
        self._require(GameState.WORLD_MAP, GameState.SECTOR_SUMMARY)
        self._state = GameState.LEVEL
        return self._state

    def pause_level(self) -> GameState:
        self._require(GameState.LEVEL)
        self._state = GameState.PAUSE_MENU
        return self._state

    def resume_level(self) -> GameState:
        self._require(GameState.PAUSE_MENU)
        self._state = GameState.LEVEL
        return self._state

    def request_exit_from_pause(self, destination: GameState) -> GameState:
        self._require(GameState.PAUSE_MENU)
        if destination == GameState.WORLD_MAP:
            self._state = GameState.EXIT_CONFIRM_TO_MAP
        elif destination == GameState.MAIN_MENU:
            self._state = GameState.EXIT_CONFIRM_TO_MENU
        else:
            raise InvalidStateTransitionError(
                f"Invalid pause exit destination: {destination.value}"
            )
        return self._state

    def cancel_exit_from_pause(self) -> GameState:
        self._require(GameState.EXIT_CONFIRM_TO_MAP, GameState.EXIT_CONFIRM_TO_MENU)
        self._state = GameState.PAUSE_MENU
        return self._state

    def confirm_exit_from_pause(self) -> GameState:
        self._require(GameState.EXIT_CONFIRM_TO_MAP, GameState.EXIT_CONFIRM_TO_MENU)
        if self._state == GameState.EXIT_CONFIRM_TO_MAP:
            self._state = GameState.WORLD_MAP
        else:
            self._state = GameState.MAIN_MENU
        return self._state

    def complete_level(self) -> GameState:
        self._require(GameState.LEVEL)
        self._state = GameState.SECTOR_SUMMARY
        return self._state

    def retry_level(self) -> GameState:
        self._require(GameState.SECTOR_SUMMARY)
        self._state = GameState.LEVEL
        return self._state

    def continue_after_summary(self) -> GameState:
        self._require(GameState.SECTOR_SUMMARY)
        self._state = GameState.WORLD_MAP
        return self._state

    def handle_focus_loss(self, pause_on_focus_loss: bool) -> bool:
        """Pause active combat when window loses focus if configured."""
        if pause_on_focus_loss and self._state == GameState.LEVEL:
            self._state = GameState.PAUSE_MENU
            return True
        return False

    def handle_gamepad_disconnect(self) -> bool:
        """Pause active combat cleanly when a controller disconnects mid-level."""
        if self._state == GameState.LEVEL:
            self._state = GameState.PAUSE_MENU
            return True
        return False

    def go_back(self) -> GameState:
        """Standard CANCEL navigation across non-combat screens."""
        mapping: dict[GameState, GameState] = {
            GameState.MODE_SELECT: GameState.MAIN_MENU,
            GameState.EXTRAS: GameState.MAIN_MENU,
            GameState.SLOT_SELECT: GameState.MODE_SELECT,
            GameState.CHARACTER_SELECT: GameState.SLOT_SELECT,
            GameState.WORLD_MAP: GameState.MAIN_MENU,
            GameState.ONLINE_CONNECTING: GameState.MAIN_MENU,
            GameState.ONLINE_ERROR: GameState.MAIN_MENU,
            GameState.PAUSE_MENU: GameState.LEVEL,
            GameState.EXIT_CONFIRM_APP: GameState.MAIN_MENU,
            GameState.EXIT_CONFIRM_TO_MAP: GameState.PAUSE_MENU,
            GameState.EXIT_CONFIRM_TO_MENU: GameState.PAUSE_MENU,
        }
        if self._state == GameState.SETTINGS:
            return self.close_settings()
        if self._state in mapping:
            self._state = mapping[self._state]
            return self._state
        raise InvalidStateTransitionError(f"Cannot go_back from state {self._state.value}")
