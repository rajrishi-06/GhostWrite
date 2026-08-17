"""Shared pytest fixtures.

Every test runs against an isolated data directory and Qt's offscreen
platform, so the suite never touches the developer's real settings and
needs no display server.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    """Point every path helper at a throwaway directory."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    monkeypatch.setenv("GHOSTWRITE_DATA_DIR", str(data_dir))
    return data_dir


@pytest.fixture(scope="session")
def qapp():
    """A single QApplication for the whole session."""
    from PyQt6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    yield application


@pytest.fixture
def config(isolated_data_dir):
    """A fresh configuration backed by the isolated directory."""
    from app.utils.config import Config

    return Config()


@pytest.fixture
def pump(qapp):
    """Return a helper that runs the Qt event loop for a set time."""
    from PyQt6.QtCore import QEventLoop, QTimer

    def _pump(milliseconds: int = 50) -> None:
        loop = QEventLoop()
        QTimer.singleShot(milliseconds, loop.quit)
        loop.exec()

    return _pump


@pytest.fixture
def editor(qapp, config, pump):
    """A live editor widget wired to a short, deterministic timeout."""
    from app.ui.editor import EditorWidget

    # Short timeout so tests are quick, but a deletion speed slow enough
    # that a run is still observably in flight when a test looks at it.
    config.update(
        {
            "inactivity_timeout": 1.0,
            "grace_period": 0.4,
            "deletion_speed": 0.15,
            "decay_acceleration": False,
            "deletion_mode": "word",
            "sound_enabled": False,
        }
    )
    widget = EditorWidget(config)
    widget.resize(800, 600)
    yield widget
    widget.cleanup()
    widget.deleteLater()
