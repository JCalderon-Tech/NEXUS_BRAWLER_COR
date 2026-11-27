"""Pygame keyboard and hot-plug gamepad adapter implementing InputPort."""

import pygame

from nexus_brawler.domain.ports import InputPort
from nexus_brawler.domain.states import InputAction

_KEY_SPECIALS: dict[str, int] = {
    "SPACE": pygame.K_SPACE,
    "ESCAPE": pygame.K_ESCAPE,
    "RETURN": pygame.K_RETURN,
    "ENTER": pygame.K_RETURN,
    "BACKSPACE": pygame.K_BACKSPACE,
    "UP": pygame.K_UP,
    "DOWN": pygame.K_DOWN,
    "LEFT": pygame.K_LEFT,
    "RIGHT": pygame.K_RIGHT,
    "LSHIFT": pygame.K_LSHIFT,
    "RSHIFT": pygame.K_RSHIFT,
}


def _resolve_keycode(label: str) -> int | None:
    upper = label.strip().upper()
    if upper in _KEY_SPECIALS:
        return _KEY_SPECIALS[upper]
    if len(upper) == 1:
        attr = f"K_{upper.lower()}"
        return getattr(pygame, attr, None)
    return getattr(pygame, f"K_{upper}", None)


class PygameInputAdapter(InputPort):
    """Maps keyboard bindings and hot-plugged gamepads to domain InputAction sets."""

    def __init__(self) -> None:
        self._joysticks: dict[int, pygame.joystick.Joystick] = {}
        self._prev_held: set[InputAction] = set()
        self._gamepad_disconnected_flag = False
        self._initialized = False

    def initialize(self) -> None:
        """Initialize pygame joystick subsystem and enumerate attached pads."""
        try:
            if not pygame.joystick.get_init():
                pygame.joystick.init()
            for idx in range(pygame.joystick.get_count()):
                joy = pygame.joystick.Joystick(idx)
                joy.init()
                self._joysticks[joy.get_instance_id()] = joy
            self._initialized = True
        except pygame.error:
            self._initialized = False

    def handle_pygame_event(self, event: pygame.event.Event) -> None:
        """Process hot-plug controller events from the pygame event queue."""
        if event.type == pygame.JOYDEVICEADDED:
            try:
                joy = pygame.joystick.Joystick(event.device_index)
                joy.init()
                self._joysticks[joy.get_instance_id()] = joy
            except pygame.error:
                pass
        elif event.type == pygame.JOYDEVICEREMOVED:
            removed_id = getattr(event, "instance_id", None)
            if removed_id in self._joysticks:
                try:
                    self._joysticks[removed_id].quit()
                except pygame.error:
                    pass
                del self._joysticks[removed_id]
            self._gamepad_disconnected_flag = True

    def poll_actions(self, bindings: dict[str, str]) -> tuple[set[InputAction], set[InputAction]]:
        """Sample keyboard and connected gamepads, returning (edge_pressed, held)."""
        held: set[InputAction] = set()
        pressed_keys = pygame.key.get_pressed()

        binding_map: list[tuple[str, InputAction]] = [
            ("MOVE_UP", InputAction.MOVE_UP),
            ("MOVE_DOWN", InputAction.MOVE_DOWN),
            ("MOVE_LEFT", InputAction.MOVE_LEFT),
            ("MOVE_RIGHT", InputAction.MOVE_RIGHT),
            ("ATTACK_LIGHT", InputAction.ATTACK_LIGHT),
            ("ATTACK_HEAVY", InputAction.ATTACK_HEAVY),
            ("JUMP", InputAction.JUMP),
            ("GUARD", InputAction.GUARD),
            ("PAUSE", InputAction.PAUSE),
            ("CONFIRM", InputAction.CONFIRM),
            ("CANCEL", InputAction.CANCEL),
        ]
        for key_name, action in binding_map:
            code = _resolve_keycode(bindings.get(key_name, ""))
            if code is not None and pressed_keys[code]:
                held.add(action)

        # Always keep arrow keys + Enter + Space + Esc + Backspace responsive for UI navigation
        if pressed_keys[pygame.K_UP] or InputAction.MOVE_UP in held:
            held.add(InputAction.NAV_UP)
        if pressed_keys[pygame.K_DOWN] or InputAction.MOVE_DOWN in held:
            held.add(InputAction.NAV_DOWN)
        if pressed_keys[pygame.K_LEFT] or InputAction.MOVE_LEFT in held:
            held.add(InputAction.NAV_LEFT)
        if pressed_keys[pygame.K_RIGHT] or InputAction.MOVE_RIGHT in held:
            held.add(InputAction.NAV_RIGHT)
        if pressed_keys[pygame.K_RETURN] or pressed_keys[pygame.K_KP_ENTER]:
            held.add(InputAction.CONFIRM)
        if pressed_keys[pygame.K_ESCAPE]:
            held.add(InputAction.PAUSE)
        if pressed_keys[pygame.K_BACKSPACE]:
            held.add(InputAction.CANCEL)

        self._poll_joysticks(held)

        edges = held - self._prev_held
        self._prev_held = set(held)
        return edges, held

    def _poll_joysticks(self, held: set[InputAction]) -> None:
        deadzone = 0.45
        for joy in list(self._joysticks.values()):
            try:
                if joy.get_numaxes() >= 2:
                    ax_x = joy.get_axis(0)
                    ax_y = joy.get_axis(1)
                    if ax_x < -deadzone:
                        held.update((InputAction.MOVE_LEFT, InputAction.NAV_LEFT))
                    elif ax_x > deadzone:
                        held.update((InputAction.MOVE_RIGHT, InputAction.NAV_RIGHT))
                    if ax_y < -deadzone:
                        held.update((InputAction.MOVE_UP, InputAction.NAV_UP))
                    elif ax_y > deadzone:
                        held.update((InputAction.MOVE_DOWN, InputAction.NAV_DOWN))

                if joy.get_numhats() >= 1:
                    hx, hy = joy.get_hat(0)
                    if hx < 0:
                        held.update((InputAction.MOVE_LEFT, InputAction.NAV_LEFT))
                    elif hx > 0:
                        held.update((InputAction.MOVE_RIGHT, InputAction.NAV_RIGHT))
                    if hy > 0:
                        held.update((InputAction.MOVE_UP, InputAction.NAV_UP))
                    elif hy < 0:
                        held.update((InputAction.MOVE_DOWN, InputAction.NAV_DOWN))

                nb = joy.get_numbuttons()
                if nb > 0 and joy.get_button(0):
                    held.update((InputAction.CONFIRM, InputAction.JUMP))
                if nb > 1 and joy.get_button(1):
                    held.update((InputAction.CANCEL, InputAction.GUARD))
                if nb > 2 and joy.get_button(2):
                    held.add(InputAction.ATTACK_LIGHT)
                if nb > 3 and joy.get_button(3):
                    held.add(InputAction.ATTACK_HEAVY)
                if nb > 7 and joy.get_button(7):
                    held.add(InputAction.PAUSE)
            except pygame.error:
                continue

    def get_connected_gamepad_count(self) -> int:
        return len(self._joysticks)

    def pop_gamepad_disconnected(self) -> bool:
        flag = self._gamepad_disconnected_flag
        self._gamepad_disconnected_flag = False
        return flag

    def shutdown(self) -> None:
        for joy in list(self._joysticks.values()):
            try:
                joy.quit()
            except pygame.error:
                pass
        self._joysticks.clear()
        try:
            if pygame.joystick.get_init():
                pygame.joystick.quit()
        except pygame.error:
            pass
