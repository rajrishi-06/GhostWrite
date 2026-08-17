"""Procedurally generated audio cues.

The 0.x code had a ``sound_enabled`` setting wired to ``pass`` - the README
promised sound effects that did not exist. Rather than ship binary assets,
the four cues are synthesised as WAV files on first use from the standard
library alone, then cached in the app data directory.

Audio is strictly optional. If ``PyQt6.QtMultimedia`` is missing or the
machine has no output device (CI, servers, minimal containers), every call
here becomes a no-op instead of an error.
"""
from __future__ import annotations

import math
import struct
import wave
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.utils import paths
from app.utils.logging_setup import get_logger

log = get_logger("sound")

SAMPLE_RATE = 44100
_CACHE_DIRNAME = "sounds"


class Cue:
    """Names of the available audio cues."""

    WARNING = "warning"
    DECAY = "decay"
    RESCUE = "rescue"
    GOAL = "goal"


#: Each cue is a list of ``(frequency_hz, duration_s, amplitude)`` segments.
_RECIPES: Dict[str, List[Tuple[float, float, float]]] = {
    # A soft, dry tick - a metronome for the last seconds.
    Cue.WARNING: [(880.0, 0.045, 0.28)],
    # A descending pair: something is being taken away.
    Cue.DECAY: [(320.0, 0.10, 0.30), (196.0, 0.16, 0.24)],
    # A rising perfect fifth: you got out.
    Cue.RESCUE: [(523.25, 0.07, 0.26), (783.99, 0.11, 0.22)],
    # A major triad: the goal is met.
    Cue.GOAL: [(523.25, 0.10, 0.26), (659.25, 0.10, 0.26), (783.99, 0.22, 0.28)],
}


def _render_wav(path: Path, segments: List[Tuple[float, float, float]]) -> None:
    """Synthesise a short cue and write it as a 16-bit mono WAV.

    Each segment is a sine tone with an exponential decay envelope and a
    2 ms fade-in, which keeps the attack from clicking.
    """
    frames = bytearray()

    for frequency, duration, amplitude in segments:
        count = int(SAMPLE_RATE * duration)
        attack = max(1, int(SAMPLE_RATE * 0.002))
        for index in range(count):
            position = index / count
            envelope = math.exp(-4.0 * position)
            if index < attack:
                envelope *= index / attack
            sample = amplitude * envelope * math.sin(2.0 * math.pi * frequency * index / SAMPLE_RATE)
            frames += struct.pack("<h", int(max(-1.0, min(1.0, sample)) * 32767))

    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(bytes(frames))


class SoundPlayer:
    """Plays the app's audio cues, degrading silently when audio is absent."""

    def __init__(self, enabled: bool = False, volume: float = 0.4):
        """
        Args:
            enabled: Whether cues should play.
            volume: Playback volume from 0.0 to 1.0.
        """
        self.enabled = bool(enabled)
        self.volume = max(0.0, min(1.0, float(volume)))
        self._effects: Dict[str, object] = {}
        self._available: Optional[bool] = None

    # ------------------------------------------------------------ settings
    def set_enabled(self, enabled: bool) -> None:
        """Turn cues on or off."""
        self.enabled = bool(enabled)
        if self.enabled:
            self._ensure_loaded()

    def set_volume(self, volume: float) -> None:
        """Set playback volume from 0.0 to 1.0."""
        self.volume = max(0.0, min(1.0, float(volume)))
        for effect in self._effects.values():
            try:
                effect.setVolume(self.volume)  # type: ignore[attr-defined]
            except Exception:  # pragma: no cover - backend specific
                pass

    # ------------------------------------------------------------ playback
    def play(self, cue: str) -> None:
        """Play a cue by name, doing nothing if audio is unavailable."""
        if not self.enabled or not self._ensure_loaded():
            return

        effect = self._effects.get(cue)
        if effect is None:
            return
        try:
            effect.play()  # type: ignore[attr-defined]
        except Exception:  # pragma: no cover - backend specific
            log.debug("Could not play cue %r", cue)

    # -------------------------------------------------------------- loading
    def _cache_dir(self) -> Path:
        return paths.data_root() / _CACHE_DIRNAME

    def _ensure_files(self) -> bool:
        """Render any missing WAV files. Returns whether they all exist."""
        try:
            for name, recipe in _RECIPES.items():
                path = self._cache_dir() / f"{name}.wav"
                if not path.exists():
                    _render_wav(path, recipe)
            return True
        except OSError as error:
            log.debug("Could not create sound cache: %s", error)
            return False

    def _ensure_loaded(self) -> bool:
        """Load the cues into Qt sound effects, once."""
        if self._available is not None:
            return self._available

        self._available = False
        try:
            from PyQt6.QtCore import QUrl
            from PyQt6.QtMultimedia import QSoundEffect
        except ImportError:
            log.info("QtMultimedia unavailable; audio cues disabled.")
            return False

        if not self._ensure_files():
            return False

        try:
            for name in _RECIPES:
                effect = QSoundEffect()
                effect.setSource(QUrl.fromLocalFile(str(self._cache_dir() / f"{name}.wav")))
                effect.setVolume(self.volume)
                self._effects[name] = effect
            self._available = True
        except Exception as error:  # pragma: no cover - backend specific
            log.info("Audio backend unavailable (%s); cues disabled.", error)
            self._effects.clear()

        return self._available
