"""Procedural pygame audio adapter with silent fallback on device failure."""

from array import array
import math
import pygame

from nexus_brawler.domain.entities import AudioSettings
from nexus_brawler.domain.ports import AudioPort

SAMPLE_RATE = 22050


def _synthesize_tone(
    freq_hz: float,
    duration_s: float,
    amplitude: float = 0.28,
    sweep_hz: float = 0.0,
) -> pygame.mixer.Sound:
    """Generate a clean 16-bit stereo procedural tone without external audio assets."""
    total_samples = max(1, int(SAMPLE_RATE * duration_s))
    buf = array("h")
    for idx in range(total_samples):
        t = idx / SAMPLE_RATE
        env = max(0.0, 1.0 - (idx / total_samples))
        inst_freq = max(40.0, freq_hz + sweep_hz * (idx / total_samples))
        val = int(32767 * amplitude * env * math.sin(2.0 * math.pi * inst_freq * t))
        buf.append(val)
        buf.append(val)
    return pygame.mixer.Sound(buffer=buf.tobytes())


def _synthesize_ambient_loop(duration_s: float = 2.0) -> pygame.mixer.Sound:
    """Generate a subtle seamless synth pad loop for background atmosphere."""
    total_samples = max(1, int(SAMPLE_RATE * duration_s))
    buf = array("h")
    for idx in range(total_samples):
        t = idx / SAMPLE_RATE
        wave = (
            0.55 * math.sin(2.0 * math.pi * 110.0 * t)
            + 0.30 * math.sin(2.0 * math.pi * 165.0 * t)
            + 0.15 * math.sin(2.0 * math.pi * 220.0 * t)
        )
        val = int(32767 * 0.10 * wave)
        buf.append(val)
        buf.append(val)
    return pygame.mixer.Sound(buffer=buf.tobytes())


class PygameAudioAdapter(AudioPort):
    """Pygame mixer adapter with automatic NullAudio degradation on error."""

    def __init__(self) -> None:
        self._enabled = False
        self._sounds: dict[str, pygame.mixer.Sound] = {}
        self._bgm_sound: pygame.mixer.Sound | None = None
        self._bgm_channel: pygame.mixer.Channel | None = None
        self._settings = AudioSettings()
        self._paused = False

    def initialize(self, settings: AudioSettings) -> bool:
        self._settings = settings
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=2, buffer=512)
            self._sounds = {
                "cursor": _synthesize_tone(660.0, 0.05, 0.22),
                "confirm": _synthesize_tone(520.0, 0.10, 0.26, sweep_hz=260.0),
                "cancel": _synthesize_tone(420.0, 0.11, 0.24, sweep_hz=-180.0),
                "attack_light": _synthesize_tone(320.0, 0.08, 0.30, sweep_hz=-140.0),
                "attack_heavy": _synthesize_tone(190.0, 0.15, 0.36, sweep_hz=-90.0),
                "jump": _synthesize_tone(300.0, 0.11, 0.24, sweep_hz=240.0),
                "hit": _synthesize_tone(140.0, 0.09, 0.35, sweep_hz=-60.0),
                "damage": _synthesize_tone(110.0, 0.16, 0.38, sweep_hz=-40.0),
                "block": _synthesize_tone(880.0, 0.07, 0.22, sweep_hz=-120.0),
                "victory": _synthesize_tone(440.0, 0.35, 0.30, sweep_hz=440.0),
                "defeat": _synthesize_tone(260.0, 0.40, 0.30, sweep_hz=-150.0),
            }
            self._bgm_sound = _synthesize_ambient_loop()
            self._enabled = True
            self.apply_settings(settings)
            return True
        except pygame.error:
            self._enabled = False
            self._sounds.clear()
            self._bgm_sound = None
            return False

    def apply_settings(self, settings: AudioSettings) -> None:
        self._settings = settings
        if not self._enabled:
            return
        try:
            sfx_gain = settings.effective_sfx_gain()
            bgm_gain = 0.0 if self._paused else settings.effective_music_gain()
            for sound in self._sounds.values():
                sound.set_volume(sfx_gain)
            if self._bgm_sound is not None:
                self._bgm_sound.set_volume(bgm_gain)
            if self._bgm_channel is not None:
                self._bgm_channel.set_volume(bgm_gain)
        except pygame.error:
            self._enabled = False

    def play_sfx(self, cue: str) -> None:
        if not self._enabled:
            return
        sound = self._sounds.get(cue)
        if sound is None:
            return
        try:
            sound.set_volume(self._settings.effective_sfx_gain())
            sound.play()
        except pygame.error:
            self._enabled = False

    def start_bgm(self) -> None:
        if not self._enabled or self._bgm_sound is None:
            return
        try:
            if self._bgm_channel is None or not self._bgm_channel.get_busy():
                self._bgm_channel = self._bgm_sound.play(loops=-1)
            self.apply_settings(self._settings)
        except pygame.error:
            self._enabled = False

    def set_paused(self, paused: bool) -> None:
        self._paused = paused
        if not self._enabled:
            return
        try:
            if self._bgm_channel is not None:
                if paused:
                    self._bgm_channel.set_volume(self._settings.effective_music_gain() * 0.2)
                else:
                    self._bgm_channel.set_volume(self._settings.effective_music_gain())
        except pygame.error:
            self._enabled = False

    def shutdown(self) -> None:
        try:
            if pygame.mixer.get_init():
                pygame.mixer.stop()
                pygame.mixer.quit()
        except pygame.error:
            pass
        finally:
            self._enabled = False
            self._sounds.clear()
            self._bgm_sound = None
            self._bgm_channel = None
