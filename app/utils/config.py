"""Validated, crash-safe application settings.

Settings are stored as JSON in the per-user data directory (see
:mod:`app.utils.paths`). Every value is described by a :class:`Setting`, so
a hand-edited or out-of-date config file can never put the app into an
unusable state - unknown keys are dropped and out-of-range values are
clamped back into their legal span rather than crashing the editor.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from app.utils import paths
from app.utils.atomic import read_json, write_json_atomic
from app.utils.coerce import to_bool
from app.utils.logging_setup import get_logger

log = get_logger("config")


@dataclass(frozen=True)
class Setting:
    """Description of a single configuration key."""

    default: Any
    kind: type
    minimum: float | None = None
    maximum: float | None = None
    choices: Sequence[Any] | None = None

    def coerce(self, value: Any) -> Any:
        """Return ``value`` converted and clamped, or the default if unusable."""
        try:
            if self.kind is bool:
                # Not bool(value): bool("false") is True, and a hand-edited
                # config saying "false" must not switch the setting on.
                coerced = to_bool(value, default=bool(self.default))
            elif self.kind is float:
                coerced = float(value)
            elif self.kind is int:
                coerced = int(round(float(value)))
            elif self.kind is str:
                coerced = str(value)
            else:  # pragma: no cover - no other kinds are declared
                coerced = value
        except (TypeError, ValueError):
            return self.default

        if self.choices is not None and coerced not in self.choices:
            return self.default
        if self.minimum is not None and coerced < self.minimum:
            coerced = self.kind(self.minimum)
        if self.maximum is not None and coerced > self.maximum:
            coerced = self.kind(self.maximum)
        return coerced


THEMES = ("midnight", "paper", "focus", "sepia", "contrast")
DELETION_MODES = ("character", "word", "line", "fade")
GOAL_KINDS = ("none", "words", "minutes")

SCHEMA: dict[str, Setting] = {
    # --- the decay mechanic -------------------------------------------------
    "inactivity_timeout": Setting(5.0, float, minimum=1.0, maximum=60.0),
    "deletion_mode": Setting("word", str, choices=DELETION_MODES),
    "deletion_speed": Setting(0.06, float, minimum=0.01, maximum=1.0),
    "decay_acceleration": Setting(True, bool),
    "grace_period": Setting(2.0, float, minimum=0.0, maximum=15.0),
    "ember_preview": Setting(True, bool),
    # --- appearance ---------------------------------------------------------
    "theme": Setting("midnight", str, choices=THEMES),
    "font_family": Setting("Georgia", str),
    "font_size": Setting(18, int, minimum=10, maximum=48),
    "line_height": Setting(1.6, float, minimum=1.0, maximum=2.5),
    "measure": Setting(72, int, minimum=40, maximum=140),
    "paragraph_focus": Setting(False, bool),
    "typewriter_scroll": Setting(False, bool),
    "show_statistics": Setting(True, bool),
    # --- behaviour ----------------------------------------------------------
    "sound_enabled": Setting(False, bool),
    "sound_volume": Setting(0.4, float, minimum=0.0, maximum=1.0),
    "visual_warning": Setting(True, bool),
    "undo_enabled": Setting(False, bool),
    "motivation_mode": Setting(True, bool),
    "hardcore_mode": Setting(False, bool),
    "confirm_on_exit": Setting(True, bool),
    # --- goals & persistence ------------------------------------------------
    "goal_kind": Setting("none", str, choices=GOAL_KINDS),
    "goal_words": Setting(500, int, minimum=25, maximum=20000),
    "goal_minutes": Setting(15, int, minimum=1, maximum=480),
    "auto_save_interval": Setting(30, int, minimum=5, maximum=600),
    "output_directory": Setting("", str),
    "export_format": Setting("md", str, choices=("md", "txt")),
}

DEFAULT_CONFIG: dict[str, Any] = {key: item.default for key, item in SCHEMA.items()}

# Keys renamed between 0.x and 1.0.
_ALIASES = {"fullscreen_mode": None}

# 0.x shipped a shorter theme list; map the old names onto the new palette.
_LEGACY_THEMES = {"dark": "midnight", "light": "paper"}


class Config:
    """Application settings with validation and atomic persistence."""

    DEFAULT_CONFIG = DEFAULT_CONFIG

    def __init__(self, config_path: str | None = None):
        """Load settings, creating the file with defaults on first run.

        Args:
            config_path: Override for the settings file location.
        """
        self.config_path = paths.config_file() if config_path is None else Path(config_path)
        self._deferred = 0
        self._dirty = False
        self._listeners: list[Callable[[str, Any], None]] = []
        self.settings = self.load()

    # ------------------------------------------------------------------ load
    def load(self) -> dict[str, Any]:
        """Read settings from disk, validating every value.

        Returns:
            A complete settings dictionary; defaults fill any gaps.
        """
        raw = read_json(self.config_path)

        if raw is None:
            settings = dict(DEFAULT_CONFIG)
            self._write(settings)
            return settings

        if not isinstance(raw, dict):
            log.warning("Config file is not a JSON object; falling back to defaults.")
            return dict(DEFAULT_CONFIG)

        return self._validate(raw)

    def _validate(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Coerce a raw dictionary into a valid settings dictionary."""
        settings = dict(DEFAULT_CONFIG)

        if raw.get("theme") in _LEGACY_THEMES:
            raw = dict(raw, theme=_LEGACY_THEMES[raw["theme"]])

        for key, value in raw.items():
            if key in _ALIASES:
                continue
            setting = SCHEMA.get(key)
            if setting is None:
                log.debug("Ignoring unknown setting %r", key)
                continue
            coerced = setting.coerce(value)
            if coerced != value:
                log.debug("Setting %r adjusted from %r to %r", key, value, coerced)
            settings[key] = coerced

        return settings

    # ------------------------------------------------------------------ save
    def _write(self, settings: dict[str, Any]) -> None:
        try:
            write_json_atomic(self.config_path, settings)
        except OSError as error:
            log.error("Could not save settings to %s: %s", self.config_path, error)

    def save(self, settings: dict[str, Any] | None = None) -> None:
        """Persist settings to disk.

        Args:
            settings: Optional dictionary to store instead of the live one.
        """
        if settings is not None:
            self.settings = self._validate(settings)
        self._write(self.settings)
        self._dirty = False

    def flush(self) -> None:
        """Write pending changes accumulated inside a :meth:`batch` block."""
        if self._dirty:
            self.save()

    @contextmanager
    def batch(self) -> Iterator[Config]:
        """Group many writes into a single disk write.

        Used for high-frequency controls such as the timeout slider, which
        would otherwise rewrite the settings file on every pixel of drag.
        """
        self._deferred += 1
        try:
            yield self
        finally:
            self._deferred -= 1
            if self._deferred == 0:
                self.flush()

    # ----------------------------------------------------------------- access
    def get(self, key: str, default: Any = None) -> Any:
        """Return the value for ``key``.

        Args:
            key: Configuration key.
            default: Returned only for keys outside the schema.
        """
        if key in self.settings:
            return self.settings[key]
        if key in SCHEMA:
            return SCHEMA[key].default
        return default

    def set(self, key: str, value: Any) -> Any:
        """Validate and store a single value, then persist.

        Args:
            key: Configuration key. Unknown keys are ignored.
            value: New value; coerced into the key's legal range.

        Returns:
            The value actually stored.
        """
        setting = SCHEMA.get(key)
        if setting is None:
            log.debug("Refusing to set unknown setting %r", key)
            return None

        coerced = setting.coerce(value)
        if self.settings.get(key) == coerced:
            return coerced

        self.settings[key] = coerced
        self._dirty = True
        if self._deferred == 0:
            self.save()
        self._notify(key, coerced)
        return coerced

    def update(self, settings: dict[str, Any]) -> None:
        """Set several values at once with a single disk write."""
        with self.batch():
            for key, value in settings.items():
                self.set(key, value)

    def reset_to_defaults(self) -> None:
        """Restore every setting to its shipped default."""
        self.settings = dict(DEFAULT_CONFIG)
        self.save()
        self._notify("*", None)

    # --------------------------------------------------------------- observers
    def on_change(self, callback: Callable[[str, Any], None]) -> None:
        """Register ``callback(key, value)``, invoked after each change."""
        self._listeners.append(callback)

    def _notify(self, key: str, value: Any) -> None:
        for callback in list(self._listeners):
            try:
                callback(key, value)
            except Exception:  # pragma: no cover - a bad listener must not break saving
                log.exception("Config listener failed for %r", key)
