#!/usr/bin/env python3
"""Render GhostWrite to PNG files, headless.

Used to produce the screenshots in the README without needing a display::

    QT_QPA_PLATFORM=offscreen python tools/screenshot.py docs/images

Every shot is captured from the real widget tree, so the images cannot
drift away from what the app actually looks like.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("GHOSTWRITE_DATA_DIR", str(Path("/tmp/ghostwrite-screenshots")))

from PyQt6.QtCore import QEventLoop, QTimer  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from app.utils.config import Config  # noqa: E402

SAMPLE = (
    "The rule is simple: keep moving.\n\n"
    "Stop for more than a few seconds and the page begins to eat itself, "
    "one word at a time, from the end backwards. There is no undo and no "
    "warning beyond the thin bar at the top of the window draining from "
    "green to red.\n\n"
    "It turns out that is enough. The part of you that wants to rewrite the "
    "opening sentence for the fourth time goes quiet, because it has to. "
    "What is left is the part that just writes."
)


_APPLICATION = None


def _settle(milliseconds: int = 220) -> None:
    """Let Qt finish laying out and painting."""
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


def _shoot(widget, path: Path) -> None:
    """Grab a widget to a PNG."""
    _settle()
    path.parent.mkdir(parents=True, exist_ok=True)
    widget.grab().save(str(path))
    print(f"wrote {path}")


def main() -> int:
    """Render every screenshot."""
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/images")
    if not out.is_absolute():
        out = REPO_ROOT / out

    # Kept in a module-level name: a local would be garbage-collected and
    # every subsequent widget construction would abort.
    global _APPLICATION
    _APPLICATION = QApplication(sys.argv[:1])

    from app.core.goals import GoalKind
    from app.ui.main_window import MainWindow
    from app.ui.session_dialog import SessionDialog
    from app.ui.settings_panel import SettingsPanel
    from app.ui.stats_dialog import StatsDialog
    from app.ui.theme import get_theme

    config = Config()
    config.update(
        {
            "theme": "midnight",
            "inactivity_timeout": 5.0,
            "font_family": "Georgia",
            "font_size": 18,
            "goal_kind": "words",
            "goal_words": 500,
        }
    )

    window = MainWindow(config)
    window.resize(1100, 720)
    window.show()

    window.editor.set_text(SAMPLE)
    window.editor.start_goal(GoalKind.WORDS, 500, hardcore=False)
    window.editor._set_status("Writing.")
    _shoot(window, out / "editor-midnight.png")

    # The countdown mid-drain, with the ember glow on the trailing words.
    window.editor.decay_bar.set_progress(0.82)
    window.editor.deletion_engine.show_ember(0.75)
    window.editor._set_status("1.1s", tone="warn")
    _shoot(window, out / "editor-warning.png")

    # Active decay.
    window.editor.decay_bar.set_decaying(True)
    window.editor._set_status("Vanishing - type to stop it", tone="danger")
    _shoot(window, out / "editor-decaying.png")
    window.editor.decay_bar.set_decaying(False)

    # Light theme.
    config.set("theme", "paper")
    window.apply_theme()
    window.editor.deletion_engine.clear_formatting()
    window.editor._set_status("Writing.")
    _shoot(window, out / "editor-paper.png")

    config.set("theme", "sepia")
    window.apply_theme()
    window.editor._set_status("Writing.")
    _shoot(window, out / "editor-sepia.png")

    config.set("theme", "midnight")
    window.apply_theme()

    settings = SettingsPanel(config, window)
    settings.resize(560, 580)
    settings.show()
    _shoot(settings, out / "settings.png")
    settings.close()

    session = SessionDialog(config, window)
    session.show()
    _shoot(session, out / "session.png")
    session.close()

    stats = StatsDialog(window.history, get_theme("midnight"), window)
    stats.resize(600, 600)
    stats.show()
    _shoot(stats, out / "stats.png")
    stats.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
