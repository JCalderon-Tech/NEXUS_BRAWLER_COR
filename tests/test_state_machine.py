"""TDD tests for StateMachine transitions, timers, focus loss, and pause exits."""

import pytest

from nexus_brawler.domain.entities import (
    INTRO_AUTO_ADVANCE_SECONDS,
    VIDEO_CONFIRM_TIMEOUT_SECONDS,
    VideoSettings,
)
from nexus_brawler.domain.state_machine import StateMachine
from nexus_brawler.domain.states import GameState, InvalidStateTransitionError


def test_intro_advances_on_confirm_or_timeout() -> None:
    sm_confirm = StateMachine()
    assert sm_confirm.state == GameState.INTRO
    assert sm_confirm.advance_intro(0.1, confirmed=True) == GameState.MAIN_MENU

    sm_timeout = StateMachine()
    assert sm_timeout.advance_intro(1.5, confirmed=False) == GameState.INTRO
    assert sm_timeout.advance_intro(INTRO_AUTO_ADVANCE_SECONDS, confirmed=False) == GameState.MAIN_MENU


def test_settings_returns_to_caller_main_menu_or_pause_menu() -> None:
    sm = StateMachine(GameState.MAIN_MENU)
    sm.open_settings()
    assert sm.state == GameState.SETTINGS
    assert sm.close_settings() == GameState.MAIN_MENU

    sm_level = StateMachine(GameState.LEVEL)
    sm_level.pause_level()
    sm_level.open_settings()
    assert sm_level.state == GameState.SETTINGS
    assert sm_level.close_settings() == GameState.PAUSE_MENU


def test_video_confirm_reverts_on_10s_timeout_and_commits_on_confirm() -> None:
    prev = VideoSettings(width=1280, height=720, fullscreen=False)
    sm = StateMachine(GameState.SETTINGS)
    sm.begin_video_confirm(prev)
    assert sm.state == GameState.VIDEO_CONFIRM

    timed_out, rollback = sm.tick_video_confirm(4.0)
    assert not timed_out
    assert rollback is None
    assert sm.video_confirm_remaining == pytest.approx(VIDEO_CONFIRM_TIMEOUT_SECONDS - 4.0)

    timed_out, rollback = sm.tick_video_confirm(6.5)
    assert timed_out
    assert rollback == prev
    assert sm.state == GameState.SETTINGS

    sm.begin_video_confirm(prev)
    assert sm.confirm_video_change() == GameState.SETTINGS
    assert sm.previous_video_settings is None


def test_pause_exit_confirmation_cancel_and_confirm() -> None:
    sm = StateMachine(GameState.LEVEL)
    sm.pause_level()
    assert sm.state == GameState.PAUSE_MENU

    sm.request_exit_from_pause(GameState.WORLD_MAP)
    assert sm.state == GameState.EXIT_CONFIRM_TO_MAP
    assert sm.cancel_exit_from_pause() == GameState.PAUSE_MENU

    sm.request_exit_from_pause(GameState.MAIN_MENU)
    assert sm.state == GameState.EXIT_CONFIRM_TO_MENU
    assert sm.confirm_exit_from_pause() == GameState.MAIN_MENU


def test_focus_loss_and_gamepad_disconnect_pause_only_in_level() -> None:
    sm_menu = StateMachine(GameState.MAIN_MENU)
    assert not sm_menu.handle_focus_loss(pause_on_focus_loss=True)
    assert not sm_menu.handle_gamepad_disconnect()

    sm_level = StateMachine(GameState.LEVEL)
    assert not sm_level.handle_focus_loss(pause_on_focus_loss=False)
    assert sm_level.state == GameState.LEVEL
    assert sm_level.handle_focus_loss(pause_on_focus_loss=True)
    assert sm_level.state == GameState.PAUSE_MENU

    sm_level.resume_level()
    assert sm_level.handle_gamepad_disconnect()
    assert sm_level.state == GameState.PAUSE_MENU


def test_invalid_transition_raises_error() -> None:
    sm = StateMachine(GameState.INTRO)
    with pytest.raises(InvalidStateTransitionError):
        sm.enter_level()
