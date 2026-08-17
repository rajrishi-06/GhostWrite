"""Platform-correct locations for GhostWrite's user data.

Everything the app writes at runtime (config, session history, autosaves,
logs) lives outside the source tree so that the app behaves the same no
matter which directory it was launched from, and so that a `git pull`
never clobbers a user's settings.

Set ``GHOSTWRITE_DATA_DIR`` to override the root - the test-suite uses it,
and it also makes portable/USB-stick installs possible.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "GhostWrite"
ENV_OVERRIDE = "GHOSTWRITE_DATA_DIR"


def _default_data_root() -> Path:
    """Return the conventional per-user data directory for this platform."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming"
        return Path(base) / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    # Linux/BSD: follow the XDG Base Directory spec.
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(base) / "ghostwrite"


def data_root() -> Path:
    """Root directory for all persistent app data."""
    override = os.environ.get(ENV_OVERRIDE)
    return Path(override).expanduser() if override else _default_data_root()


def ensure_dir(path: Path) -> Path:
    """Create ``path`` (and parents) if needed and return it."""
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_file() -> Path:
    """Path to the JSON settings file."""
    return data_root() / "config.json"


def sessions_dir() -> Path:
    """Directory holding autosave and recovery snapshots."""
    return data_root() / "sessions"


def history_file() -> Path:
    """Path to the rolling session-history database."""
    return data_root() / "history.json"


def log_file() -> Path:
    """Path to the application log."""
    return data_root() / "ghostwrite.log"


def default_output_dir() -> Path:
    """Where finished pieces are written when the user hits save.

    Documents belong with the user's documents, not buried in app data.
    """
    documents = Path.home() / "Documents"
    base = documents if documents.is_dir() else Path.home()
    return base / APP_NAME


def legacy_paths() -> dict[str, Path]:
    """Pre-1.0 locations, relative to the current working directory.

    Version 0.x wrote ``config.json`` and ``app/assets/sessions`` next to
    the source. :func:`migrate_legacy_data` moves those aside once.
    """
    cwd = Path.cwd()
    return {
        "config": cwd / "config.json",
        "history": cwd / "app" / "assets" / "sessions" / "history.json",
        "sessions": cwd / "app" / "assets" / "sessions",
    }


def migrate_legacy_data() -> list[str]:
    """Copy any pre-1.0 data into the new locations.

    Returns a list of human-readable descriptions of what was migrated so
    the caller can log it. Never raises: a failed migration must not stop
    the app from starting.
    """
    migrated: list[str] = []
    legacy = legacy_paths()

    try:
        ensure_dir(data_root())

        if legacy["config"].is_file() and not config_file().exists():
            config_file().write_bytes(legacy["config"].read_bytes())
            migrated.append(f"settings from {legacy['config']}")

        if legacy["history"].is_file() and not history_file().exists():
            history_file().write_bytes(legacy["history"].read_bytes())
            migrated.append(f"history from {legacy['history']}")

        if legacy["sessions"].is_dir():
            ensure_dir(sessions_dir())
            for item in legacy["sessions"].glob("*.txt"):
                target = sessions_dir() / item.name
                if not target.exists():
                    target.write_bytes(item.read_bytes())
                    migrated.append(f"snapshot {item.name}")
    except OSError:
        return migrated

    return migrated
