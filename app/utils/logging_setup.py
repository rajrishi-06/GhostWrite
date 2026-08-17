"""Application logging.

The pre-1.0 code printed diagnostics to stdout, which is invisible when the
app is launched from a desktop icon. Log to a size-capped file in the user
data directory instead, and mirror to stderr when developing.
"""

from __future__ import annotations

import logging
import logging.handlers
import os

from app.utils import paths

_CONFIGURED = False
_MAX_BYTES = 512 * 1024
_BACKUPS = 2


def configure(verbose: bool = False) -> logging.Logger:
    """Set up the ``ghostwrite`` logger once and return it."""
    global _CONFIGURED
    logger = logging.getLogger("ghostwrite")

    if _CONFIGURED:
        return logger

    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)-7s %(name)s: %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )

    try:
        paths.ensure_dir(paths.data_root())
        file_handler = logging.handlers.RotatingFileHandler(
            paths.log_file(), maxBytes=_MAX_BYTES, backupCount=_BACKUPS, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except OSError:
        # A read-only home directory is not a reason to refuse to start.
        pass

    if verbose or os.environ.get("GHOSTWRITE_DEBUG"):
        console = logging.StreamHandler()
        console.setFormatter(formatter)
        logger.addHandler(console)

    logger.propagate = False
    _CONFIGURED = True
    return logger


def get_logger(name: str = "ghostwrite") -> logging.Logger:
    """Return a named child of the application logger."""
    if name == "ghostwrite":
        return logging.getLogger(name)
    return logging.getLogger(f"ghostwrite.{name}")
