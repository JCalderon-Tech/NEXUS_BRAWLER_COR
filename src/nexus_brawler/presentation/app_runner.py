"""Main 60 FPS pygame application runner decoupled from infrastructure details."""

from typing import Callable
import pygame

from nexus_brawler import APP_NAME
from nexus_brawler.application.campaign_use_case import CampaignUseCase
from nexus_brawler.application.level_session_use_case import LevelSessionUseCase
from nexus_brawler.application.network_use_case import NetworkUseCase
from nexus_brawler.application.settings_use_case import SettingsUseCase
from nexus_brawler.domain.entities import ARCHETYPE_CATALOG, SECTOR_CATALOG
from nexus_brawler.domain.ports import AudioPort, InputPort, LoggerPort
from nexus_brawler.domain.state_machine import StateMachine
from nexus_brawler.domain.states import GameState, InputAction, SettingsTab
from nexus_brawler.presentation.screen_level import render_level
from nexus_brawler.presentation.screens_campaign import (
    render_character_select,
    render_sector_summary,
    render_slot_select,
    render_world_map,
)
from nexus_brawler.presentation.screens_menu import (
    render_exit_app_confirm,
    render_extras,
    render_intro,
    render_main_menu,
    render_mode_select,
    render_online_status,
    render_settings,
    render_video_confirm_overlay,
)
from nexus_brawler.presentation.theme import LOGICAL_HEIGHT, LOGICAL_WIDTH, FontRegistry
from nexus_brawler.presentation.widgets import UIButton


class NexusAppRunner:
    """Drives the 60 FPS pygame loop and routes events to application use cases."""

    def __init__(
        self,
        state_machine: StateMachine,
        settings_uc: SettingsUseCase,
        campaign_uc: CampaignUseCase,
        level_uc: LevelSessionUseCase,
        network_uc: NetworkUseCase,
        audio_port: AudioPort,
        input_port: InputPort,
        logger: LoggerPort,
        raw_event_hook: Callable[[pygame.event.Event], None] | None = None,
    ) -> None:
        self._sm = state_machine
        self._settings = settings_uc
        self._campaign = campaign_uc
        self._level = level_uc
        self._network = network_uc
        self._audio = audio_port
        self._input = input_port
        self._logger = logger
        self._raw_event_hook = raw_event_hook

        self._screen: pygame.Surface | None = None
        self._canvas = pygame.Surface((LOGICAL_WIDTH, LOGICAL_HEIGHT))
        self._fonts: FontRegistry | None = None

        self._menu_idx = 0
        self._mode_idx = 0
        self._slot_idx = 0
        self._arch_idx = 0
        self._sector_idx = 0
        self._pause_idx = 0
        self._modal_idx = 0
        self._summary_idx = 0
        self._settings_tab = SettingsTab.AUDIO
        self._settings_row = 0
        self._capturing_bind: str | None = None

        self._active_slot_id = 1
        self._active_archetype_id = ARCHETYPE_CATALOG[0].archetype_id
        self._buttons: list[UIButton] = []
        self._running = True

    def _apply_display_mode(self) -> None:
        v = self._settings.config.video
        flags = pygame.FULLSCREEN if v.fullscreen else 0
        self._screen = pygame.display.set_mode((v.width, v.height), flags)
        pygame.display.set_caption(f"{APP_NAME} // NEXUS_CALDERON")

    def _window_to_logical(self, pos: tuple[int, int]) -> tuple[int, int]:
        if self._screen is None:
            return pos
        sw, sh = self._screen.get_size()
        if sw <= 0 or sh <= 0:
            return pos
        return (int(pos[0] * LOGICAL_WIDTH / sw), int(pos[1] * LOGICAL_HEIGHT / sh))

    def run(self, max_frames: int | None = None) -> int:
        """Execute the 60 FPS event/update/render loop until shutdown or max_frames."""
        pygame.init()
        self._apply_display_mode()
        self._fonts = FontRegistry()
        self._audio.start_bgm()
        clock = pygame.time.Clock()
        frames = 0

        try:
            while self._running and self._sm.state != GameState.SHUTDOWN:
                dt = min(0.05, clock.tick(60) / 1000.0)
                self._process_events()
                if not self._running or self._sm.state == GameState.SHUTDOWN:
                    break

                if self._input.pop_gamepad_disconnected():
                    self._level.on_gamepad_disconnected()

                edges, held = self._input.poll_actions(self._settings.config.key_bindings)
                self._update(dt, edges, held)
                self._render(clock.get_fps())

                frames += 1
                if max_frames is not None and frames >= max_frames:
                    break
        finally:
            pygame.display.quit()
            pygame.quit()

        return 0

    def _process_events(self) -> None:
        for event in pygame.event.get():
            if self._raw_event_hook is not None:
                self._raw_event_hook(event)

            if event.type == pygame.QUIT:
                self._running = False
                return

            if event.type == pygame.WINDOWFOCUSLOST:
                self._level.on_focus_lost(self._settings.config.video.pause_on_focus_loss)
                continue

            if event.type == pygame.KEYDOWN and self._capturing_bind is not None:
                key_name = pygame.key.name(event.key).upper()
                if key_name == "ESCAPE":
                    self._capturing_bind = None
                else:
                    self._settings.rebind_key(self._capturing_bind, key_name)
                    self._capturing_bind = None
                    self._audio.play_sfx("confirm")
                continue

            if event.type == pygame.KEYDOWN and event.key == pygame.K_TAB and self._sm.state == GameState.SETTINGS:
                order = [SettingsTab.AUDIO, SettingsTab.VIDEO, SettingsTab.CONTROLS]
                self._settings_tab = order[(order.index(self._settings_tab) + 1) % len(order)]
                self._settings_row = 0
                self._audio.play_sfx("cursor")
                continue

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                lx, ly = self._window_to_logical(event.pos)
                for btn in self._buttons:
                    if btn.rect.collidepoint(lx, ly):
                        self._trigger_ui_action(btn.action_id)
                        break

    def _update(self, dt: float, edges: set[InputAction], held: set[InputAction]) -> None:
        state = self._sm.state
        if state == GameState.INTRO:
            confirmed = InputAction.CONFIRM in edges or InputAction.JUMP in edges
            if self._sm.advance_intro(dt, confirmed=confirmed) == GameState.MAIN_MENU:
                self._audio.play_sfx("confirm")
            return

        if state == GameState.LEVEL:
            if InputAction.PAUSE in edges:
                self._level.pause()
                self._pause_idx = 0
                self._audio.play_sfx("cancel")
                return
            self._level.step(held, dt)
            return

        if state == GameState.ONLINE_CONNECTING:
            self._network.poll(dt)
            if InputAction.CANCEL in edges or InputAction.PAUSE in edges:
                self._network.cancel_and_return()
                self._audio.play_sfx("cancel")
            return

        if state == GameState.VIDEO_CONFIRM:
            if self._settings.tick_video_confirm(dt):
                self._apply_display_mode()
                self._audio.play_sfx("cancel")
                return
            self._handle_modal_keys(edges, ("VIDEO_CONFIRM_YES", "VIDEO_CONFIRM_NO"))
            return

        if state == GameState.MAIN_MENU:
            self._menu_idx = self._nav_vertical(edges, self._menu_idx, 4)
            if InputAction.CONFIRM in edges:
                ids = ["MENU_MODES", "MENU_SETTINGS", "MENU_EXTRAS", "MENU_EXIT"]
                self._trigger_ui_action(ids[self._menu_idx])
            elif InputAction.PAUSE in edges:
                self._trigger_ui_action("MENU_EXIT")
        elif state == GameState.MODE_SELECT:
            self._mode_idx = self._nav_vertical(edges, self._mode_idx, 3)
            if InputAction.CONFIRM in edges:
                self._trigger_ui_action(["MODE_LOCAL", "MODE_ONLINE", "BACK"][self._mode_idx])
            elif InputAction.CANCEL in edges or InputAction.PAUSE in edges:
                self._trigger_ui_action("BACK")
        elif state == GameState.ONLINE_ERROR:
            if InputAction.CONFIRM in edges or InputAction.CANCEL in edges or InputAction.PAUSE in edges:
                self._trigger_ui_action("ONLINE_CANCEL")
        elif state == GameState.SETTINGS:
            self._handle_settings_keys(edges)
        elif state == GameState.EXTRAS:
            if InputAction.CONFIRM in edges or InputAction.CANCEL in edges or InputAction.PAUSE in edges:
                self._trigger_ui_action("BACK")
        elif state == GameState.EXIT_CONFIRM_APP:
            self._handle_modal_keys(edges, ("APP_EXIT_YES", "APP_EXIT_NO"))
        elif state == GameState.SLOT_SELECT:
            self._slot_idx = self._nav_horizontal(edges, self._slot_idx, 3)
            if InputAction.CONFIRM in edges:
                self._trigger_ui_action(f"SLOT_PICK:{self._slot_idx + 1}")
            elif InputAction.CANCEL in edges or InputAction.PAUSE in edges:
                self._trigger_ui_action("BACK")
        elif state == GameState.CHARACTER_SELECT:
            self._arch_idx = self._nav_horizontal(edges, self._arch_idx, len(ARCHETYPE_CATALOG))
            if InputAction.CONFIRM in edges:
                self._trigger_ui_action(f"ARCH_PICK:{ARCHETYPE_CATALOG[self._arch_idx].archetype_id}")
            elif InputAction.CANCEL in edges or InputAction.PAUSE in edges:
                self._trigger_ui_action("BACK")
        elif state == GameState.WORLD_MAP:
            self._sector_idx = self._nav_horizontal(edges, self._sector_idx, len(SECTOR_CATALOG))
            if InputAction.CONFIRM in edges:
                self._trigger_ui_action(f"SECTOR_START:{SECTOR_CATALOG[self._sector_idx].sector_id}")
            elif InputAction.CANCEL in edges or InputAction.PAUSE in edges:
                self._trigger_ui_action("MAP_TO_MENU")
        elif state == GameState.PAUSE_MENU:
            self._pause_idx = self._nav_vertical(edges, self._pause_idx, 4)
            if InputAction.PAUSE in edges or InputAction.CANCEL in edges:
                self._trigger_ui_action("PAUSE_RESUME")
            elif InputAction.CONFIRM in edges:
                ids = ["PAUSE_RESUME", "PAUSE_SETTINGS", "PAUSE_EXIT_MAP", "PAUSE_EXIT_MENU"]
                self._trigger_ui_action(ids[self._pause_idx])
        elif state in (GameState.EXIT_CONFIRM_TO_MAP, GameState.EXIT_CONFIRM_TO_MENU):
            self._handle_modal_keys(edges, ("LEVEL_EXIT_YES", "LEVEL_EXIT_NO"))
        elif state == GameState.SECTOR_SUMMARY:
            self._summary_idx = self._nav_horizontal(edges, self._summary_idx, 2)
            if InputAction.CONFIRM in edges:
                self._trigger_ui_action(["SUMMARY_MAP", "SUMMARY_RETRY"][self._summary_idx])

    def _nav_vertical(self, edges: set[InputAction], cur: int, count: int) -> int:
        if InputAction.NAV_UP in edges:
            self._audio.play_sfx("cursor")
            return (cur - 1) % count
        if InputAction.NAV_DOWN in edges:
            self._audio.play_sfx("cursor")
            return (cur + 1) % count
        return cur

    def _nav_horizontal(self, edges: set[InputAction], cur: int, count: int) -> int:
        if InputAction.NAV_LEFT in edges:
            self._audio.play_sfx("cursor")
            return (cur - 1) % count
        if InputAction.NAV_RIGHT in edges:
            self._audio.play_sfx("cursor")
            return (cur + 1) % count
        return cur

    def _handle_modal_keys(self, edges: set[InputAction], actions_pair: tuple[str, str]) -> None:
        self._modal_idx = self._nav_horizontal(edges, self._modal_idx, 2)
        if InputAction.CONFIRM in edges:
            self._trigger_ui_action(actions_pair[self._modal_idx])
        elif InputAction.CANCEL in edges or InputAction.PAUSE in edges:
            self._trigger_ui_action(actions_pair[1])

    def _handle_settings_keys(self, edges: set[InputAction]) -> None:
        if InputAction.CANCEL in edges or InputAction.PAUSE in edges:
            self._trigger_ui_action("BACK")
            return

        row_counts = {SettingsTab.AUDIO: 3, SettingsTab.VIDEO: 3, SettingsTab.CONTROLS: 11}
        self._settings_row = self._nav_vertical(edges, self._settings_row, row_counts[self._settings_tab])

        if self._settings_tab == SettingsTab.AUDIO:
            channels = ["master", "music", "sfx"]
            if InputAction.NAV_LEFT in edges:
                self._settings.adjust_audio(channels[self._settings_row], -1)
            elif InputAction.NAV_RIGHT in edges:
                self._settings.adjust_audio(channels[self._settings_row], +1)
        elif self._settings_tab == SettingsTab.VIDEO:
            if self._settings_row == 0:
                if InputAction.NAV_LEFT in edges:
                    self._trigger_ui_action("VIDEO_RES_PREV")
                elif InputAction.NAV_RIGHT in edges or InputAction.CONFIRM in edges:
                    self._trigger_ui_action("VIDEO_RES_NEXT")
            elif self._settings_row == 1 and InputAction.CONFIRM in edges:
                self._trigger_ui_action("VIDEO_TOGGLE_FS")
            elif self._settings_row == 2 and InputAction.CONFIRM in edges:
                self._trigger_ui_action("VIDEO_TOGGLE_FOCUS")
        elif self._settings_tab == SettingsTab.CONTROLS and InputAction.CONFIRM in edges:
            keys = list(self._settings.config.key_bindings.keys())
            if self._settings_row < len(keys):
                self._capturing_bind = keys[self._settings_row]

    def _trigger_ui_action(self, action_id: str) -> None:
        if action_id == "INTRO_SKIP":
            self._sm.advance_intro(0.0, confirmed=True)
            self._audio.play_sfx("confirm")
        elif action_id == "MENU_MODES":
            self._sm.open_mode_select()
            self._mode_idx = 0
            self._audio.play_sfx("confirm")
        elif action_id == "MENU_SETTINGS":
            self._sm.open_settings()
            self._settings_row = 0
            self._audio.play_sfx("confirm")
        elif action_id == "MENU_EXTRAS":
            self._sm.open_extras()
            self._audio.play_sfx("confirm")
        elif action_id == "MENU_EXIT":
            self._sm.open_exit_app_confirm()
            self._modal_idx = 1
            self._audio.play_sfx("cursor")
        elif action_id == "APP_EXIT_YES":
            self._running = False
        elif action_id == "APP_EXIT_NO":
            self._sm.cancel_exit_app()
            self._audio.play_sfx("cancel")
        elif action_id == "MODE_LOCAL":
            self._sm.enter_local_slots()
            self._audio.play_sfx("confirm")
        elif action_id == "MODE_ONLINE":
            self._network.start_online_check()
            self._audio.play_sfx("confirm")
        elif action_id == "ONLINE_CANCEL":
            self._network.cancel_and_return()
            self._audio.play_sfx("cancel")
        elif action_id == "TAB_AUDIO":
            self._settings_tab = SettingsTab.AUDIO
            self._settings_row = 0
            self._audio.play_sfx("cursor")
        elif action_id == "TAB_VIDEO":
            self._settings_tab = SettingsTab.VIDEO
            self._settings_row = 0
            self._audio.play_sfx("cursor")
        elif action_id == "TAB_CONTROLS":
            self._settings_tab = SettingsTab.CONTROLS
            self._settings_row = 0
            self._audio.play_sfx("cursor")
        elif action_id == "AUDIO_MASTER_MINUS":
            self._settings.adjust_audio("master", -1)
        elif action_id == "AUDIO_MASTER_PLUS":
            self._settings.adjust_audio("master", +1)
        elif action_id == "AUDIO_MUSIC_MINUS":
            self._settings.adjust_audio("music", -1)
        elif action_id == "AUDIO_MUSIC_PLUS":
            self._settings.adjust_audio("music", +1)
        elif action_id == "AUDIO_SFX_MINUS":
            self._settings.adjust_audio("sfx", -1)
        elif action_id == "AUDIO_SFX_PLUS":
            self._settings.adjust_audio("sfx", +1)
        elif action_id == "VIDEO_RES_PREV":
            self._settings.request_video_resolution_change(-1)
            self._apply_display_mode()
            self._modal_idx = 0
        elif action_id == "VIDEO_RES_NEXT":
            self._settings.request_video_resolution_change(+1)
            self._apply_display_mode()
            self._modal_idx = 0
        elif action_id == "VIDEO_TOGGLE_FS":
            self._settings.request_fullscreen_toggle()
            self._apply_display_mode()
            self._modal_idx = 0
        elif action_id == "VIDEO_TOGGLE_FOCUS":
            self._settings.toggle_pause_on_focus_loss()
            self._audio.play_sfx("confirm")
        elif action_id == "VIDEO_CONFIRM_YES":
            self._settings.confirm_video_change()
            self._audio.play_sfx("confirm")
        elif action_id == "VIDEO_CONFIRM_NO":
            self._settings.cancel_video_change()
            self._apply_display_mode()
            self._audio.play_sfx("cancel")
        elif action_id.startswith("REBIND:"):
            self._capturing_bind = action_id.split(":", 1)[1]
            self._audio.play_sfx("cursor")
        elif action_id.startswith("SLOT_PICK:"):
            slot_id = int(action_id.split(":", 1)[1])
            self._active_slot_id = slot_id
            slot, _ = self._campaign.select_or_create_slot(slot_id)
            if slot.archetype_id:
                self._active_archetype_id = slot.archetype_id
            self._sm.enter_character_select()
            self._audio.play_sfx("confirm")
        elif action_id.startswith("SLOT_RESET:"):
            slot_id = int(action_id.split(":", 1)[1])
            self._campaign.reset_slot(slot_id)
            self._audio.play_sfx("cancel")
        elif action_id.startswith("ARCH_PICK:"):
            arch_id = action_id.split(":", 1)[1]
            self._active_archetype_id = arch_id
            self._campaign.select_archetype(self._active_slot_id, arch_id)
            self._sm.enter_world_map()
            self._audio.play_sfx("confirm")
        elif action_id.startswith("SECTOR_START:"):
            sector_id = action_id.split(":", 1)[1]
            if self._campaign.can_enter_sector(self._active_slot_id, sector_id):
                self._level.start_sector(self._active_slot_id, sector_id, self._active_archetype_id)
                self._audio.play_sfx("confirm")
            else:
                self._audio.play_sfx("cancel")
        elif action_id == "MAP_CHANGE_ARCH":
            self._sm.enter_character_select()
            self._audio.play_sfx("cursor")
        elif action_id == "MAP_TO_MENU":
            self._sm.go_back()
            self._audio.play_sfx("cancel")
        elif action_id == "PAUSE_RESUME":
            self._level.resume()
            self._audio.play_sfx("confirm")
        elif action_id == "PAUSE_SETTINGS":
            self._sm.open_settings()
            self._audio.play_sfx("cursor")
        elif action_id == "PAUSE_EXIT_MAP":
            self._sm.request_exit_from_pause(GameState.WORLD_MAP)
            self._modal_idx = 1
            self._audio.play_sfx("cursor")
        elif action_id == "PAUSE_EXIT_MENU":
            self._sm.request_exit_from_pause(GameState.MAIN_MENU)
            self._modal_idx = 1
            self._audio.play_sfx("cursor")
        elif action_id == "LEVEL_EXIT_YES":
            self._level.abandon_level()
            self._audio.play_sfx("cancel")
        elif action_id == "LEVEL_EXIT_NO":
            self._sm.cancel_exit_from_pause()
            self._audio.play_sfx("cursor")
        elif action_id == "SUMMARY_MAP":
            self._sm.continue_after_summary()
            self._audio.play_sfx("confirm")
        elif action_id == "SUMMARY_RETRY":
            self._level.retry_current_sector()
            self._audio.play_sfx("confirm")
        elif action_id == "BACK":
            self._sm.go_back()
            self._audio.play_sfx("cancel")

    def _render(self, fps: float) -> None:
        if self._screen is None or self._fonts is None:
            return
        state = self._sm.state
        pads = self._input.get_connected_gamepad_count()

        if state == GameState.INTRO:
            self._buttons = render_intro(self._canvas, self._fonts, self._sm.intro_elapsed)
        elif state == GameState.MAIN_MENU:
            self._buttons = render_main_menu(self._canvas, self._fonts, self._menu_idx, pads)
        elif state == GameState.MODE_SELECT:
            self._buttons = render_mode_select(self._canvas, self._fonts, self._mode_idx, pads)
        elif state in (GameState.ONLINE_CONNECTING, GameState.ONLINE_ERROR):
            self._buttons = render_online_status(
                self._canvas,
                self._fonts,
                state,
                self._network.status,
                self._network.message,
                pads,
            )
        elif state == GameState.SETTINGS:
            self._buttons = render_settings(
                self._canvas,
                self._fonts,
                self._settings.config,
                self._settings_tab,
                self._settings_row,
                self._capturing_bind,
                pads,
            )
        elif state == GameState.VIDEO_CONFIRM:
            render_settings(
                self._canvas,
                self._fonts,
                self._settings.config,
                self._settings_tab,
                self._settings_row,
                None,
                pads,
            )
            self._buttons = render_video_confirm_overlay(
                self._canvas,
                self._fonts,
                self._sm.video_confirm_remaining,
                self._modal_idx,
                pads,
            )
        elif state == GameState.EXTRAS:
            self._buttons = render_extras(self._canvas, self._fonts, pads)
        elif state == GameState.EXIT_CONFIRM_APP:
            render_main_menu(self._canvas, self._fonts, self._menu_idx, pads)
            self._buttons = render_exit_app_confirm(self._canvas, self._fonts, self._modal_idx, pads)
        elif state == GameState.SLOT_SELECT:
            self._buttons = render_slot_select(
                self._canvas,
                self._fonts,
                self._campaign.list_slots(),
                self._slot_idx,
                pads,
            )
        elif state == GameState.CHARACTER_SELECT:
            self._buttons = render_character_select(
                self._canvas,
                self._fonts,
                self._arch_idx,
                self._active_slot_id,
                pads,
            )
        elif state == GameState.WORLD_MAP:
            slots = self._campaign.list_slots()
            slot = next((s for s in slots if s.slot_id == self._active_slot_id), slots[0])
            sectors = self._campaign.get_sectors(self._active_slot_id)
            self._buttons = render_world_map(
                self._canvas,
                self._fonts,
                slot,
                sectors,
                self._sector_idx,
                pads,
            )
        elif state in (
            GameState.LEVEL,
            GameState.PAUSE_MENU,
            GameState.EXIT_CONFIRM_TO_MAP,
            GameState.EXIT_CONFIRM_TO_MENU,
        ):
            snap = self._level.snapshot
            if snap is not None:
                self._buttons = render_level(
                    self._canvas,
                    self._fonts,
                    snap,
                    fps,
                    state,
                    self._pause_idx,
                    self._modal_idx,
                    pads,
                )
        elif state == GameState.SECTOR_SUMMARY:
            self._buttons = render_sector_summary(
                self._canvas,
                self._fonts,
                self._level.snapshot,
                self._summary_idx,
                pads,
            )

        sw, sh = self._screen.get_size()
        if (sw, sh) == (LOGICAL_WIDTH, LOGICAL_HEIGHT):
            self._screen.blit(self._canvas, (0, 0))
        else:
            scaled = pygame.transform.smoothscale(self._canvas, (sw, sh))
            self._screen.blit(scaled, (0, 0))
        pygame.display.flip()
