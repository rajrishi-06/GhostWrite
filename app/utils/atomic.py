"""Crash-safe file writing.

GhostWrite deletes people's words on purpose; it must never lose them by
accident. Every persistent write goes through :func:`write_text_atomic`,
which writes to a sibling temp file, flushes it to disk, and then renames
it over the target. A power cut leaves either the old file or the new one,
never a half-written one.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def write_text_atomic(path: Path, text: str, encoding: str = "utf-8") -> None:
    """Write ``text`` to ``path`` atomically, creating parent dirs.

    Raises:
        OSError: if the file could not be written.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    handle, tmp_name = tempfile.mkstemp(
        dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp"
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(handle, "w", encoding=encoding, newline="") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def write_json_atomic(path: Path, payload: Any, indent: int = 2) -> None:
    """Serialise ``payload`` as JSON and write it atomically."""
    write_text_atomic(path, json.dumps(payload, indent=indent, ensure_ascii=False) + "\n")


def read_json(path: Path, default: Any = None) -> Any:
    """Read JSON from ``path``, returning ``default`` if it is missing or corrupt."""
    try:
        with open(path, "r", encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return default
