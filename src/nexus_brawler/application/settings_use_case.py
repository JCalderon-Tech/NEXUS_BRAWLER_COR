"""Settings use case: discrete [+]/[-] audio, 10s video confirm/rollback, keybindings."""

from datetime import datetime

from nexus_brawler.domain.entities import (
    DEFAULT_KEY_BINDINGS,
    VIDEO_CONFIRM_TIMEOUT_SECONDS,
    AppConfig,
    AudioSettings,
    VideoSettings,
)
from nexus_brawler.domain.ports import AudioPort, ConfigRepository, LoggerPort
from nexus_brawler.domain.state_machine import StateMachine


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class SettingsUseCase:
    """Manages audio, video, and control configuration transitions and persistence."""

    def __init__(
        self,
        config: AppConfig,
        state_machine: StateMachine,
        config_repo: ConfigRepository,
        audio_port: AudioPort,
        logger: LoggerPort,
    ) -> None:
        self._config = config
        self._state_machine = state_machine
        self._config_repo = config_repo
        self._audio_port = audio_port
        self._logger = logger

    @property
    def config(self) -> AppConfig:
        return self._config

    def adjust_audio(self, channel: str, delta_steps: int) -> AudioSettings:
        """Adjust audio channel in discrete 10% steps, apply live, and persist."""
        updated = self._config.audio.adjust(channel, delta_steps)
        self._config.audio = updated
        self._config.updated_at = _now_iso()
        self._audio_port.apply_settings(updated)
        self._audio_port.play_sfx("cursor")
        self._config_repo.save_config(self._config)
        self._logger.log(
            "INFO",
            "SETTINGS",
            f"Audio actualizado ({channel}): master={updated.master_volume}, music={updated.music_volume}, sfx={updated.sfx_volume}",
        )
        return updated

    def request_video_resolution_change(
        self,
        step: int,
        timeout_seconds: float = VIDEO_CONFIRM_TIMEOUT_SECONDS,
    ) -> VideoSettings:
        """Apply new resolution temporarily and enter VIDEO_CONFIRM countdown."""
        previous = self._config.video
        candidate = previous.cycle_resolution(step)
        self._config.video = candidate
        self._state_machine.begin_video_confirm(previous, timeout_seconds=timeout_seconds)
        self._logger.log(
            "INFO",
            "SETTINGS",
            f"Cambio de resolucion pendiente de confirmacion: {candidate.width}x{candidate.height}",
        )
        return candidate

    def request_fullscreen_toggle(
        self,
        timeout_seconds: float = VIDEO_CONFIRM_TIMEOUT_SECONDS,
    ) -> VideoSettings:
        """Toggle fullscreen temporarily and enter VIDEO_CONFIRM countdown."""
        previous = self._config.video
        candidate = previous.toggle_fullscreen()
        self._config.video = candidate
        self._state_machine.begin_video_confirm(previous, timeout_seconds=timeout_seconds)
        self._logger.log(
            "INFO",
            "SETTINGS",
            f"Cambio de modo pantalla pendiente: fullscreen={candidate.fullscreen}",
        )
        return candidate

    def tick_video_confirm(self, dt: float) -> bool:
        """Advance video confirmation timer; revert automatically if expired."""
        timed_out, rollback = self._state_machine.tick_video_confirm(dt)
        if timed_out and rollback is not None:
            self._config.video = rollback
            self._logger.log(
                "WARN",
                "SETTINGS",
                f"Timeout de confirmacion de video; revertido a {rollback.width}x{rollback.height} fullscreen={rollback.fullscreen}",
            )
            return True
        return False

    def confirm_video_change(self) -> VideoSettings:
        """Confirm pending video change and persist it."""
        self._state_machine.confirm_video_change()
        self._config.updated_at = _now_iso()
        self._config_repo.save_config(self._config)
        self._logger.log(
            "INFO",
            "SETTINGS",
            f"Video confirmado: {self._config.video.width}x{self._config.video.height} fullscreen={self._config.video.fullscreen}",
        )
        return self._config.video

    def cancel_video_change(self) -> VideoSettings:
        """Cancel pending video change and restore previous video settings."""
        rollback = self._state_machine.cancel_video_change()
        if rollback is not None:
            self._config.video = rollback
        self._logger.log("INFO", "SETTINGS", "Cambio de video cancelado y revertido")
        return self._config.video

    def toggle_pause_on_focus_loss(self) -> bool:
        """Toggle auto-pause on Alt+Tab / focus loss and persist."""
        v = self._config.video
        self._config.video = VideoSettings(
            width=v.width,
            height=v.height,
            fullscreen=v.fullscreen,
            pause_on_focus_loss=not v.pause_on_focus_loss,
        )
        self._config.updated_at = _now_iso()
        self._config_repo.save_config(self._config)
        return self._config.video.pause_on_focus_loss

    def rebind_key(self, action_name: str, key_label: str) -> dict[str, str]:
        """Reassign a keyboard action binding and persist."""
        if action_name not in DEFAULT_KEY_BINDINGS:
            raise ValueError(f"Unsupported bindable action: {action_name}")
        cleaned = key_label.strip().upper()
        if not cleaned:
            raise ValueError("key_label cannot be empty")
        self._config.key_bindings[action_name] = cleaned
        self._config.updated_at = _now_iso()
        self._config_repo.save_config(self._config)
        return dict(self._config.key_bindings)
