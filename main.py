"""GhostWrite - write or vanish.

Entry point. Run with ``python main.py`` or, after ``pip install -e .``,
with the ``ghostwrite`` command.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QIcon
from PyQt6.QtWidgets import QApplication

from app import __version__
from app.utils import paths
from app.utils.config import Config
from app.utils.logging_setup import configure


def _parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse command-line options."""
    parser = argparse.ArgumentParser(
        prog="ghostwrite",
        description="A writing app that deletes your words if you stop typing.",
    )
    parser.add_argument("--version", action="version", version=f"GhostWrite {__version__}")
    parser.add_argument(
        "file", nargs="?", help="Open an existing text file instead of starting empty."
    )
    parser.add_argument(
        "--theme",
        help="Start with a specific theme (midnight, paper, focus, sepia, contrast).",
    )
    parser.add_argument(
        "--timeout", type=float, help="Seconds of stillness before decay begins."
    )
    parser.add_argument(
        "--fullscreen", action="store_true", help="Start in distraction-free mode."
    )
    parser.add_argument("--verbose", action="store_true", help="Log debug output to stderr.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Start the application.

    Returns:
        The process exit code.
    """
    args = _parse_args(sys.argv[1:] if argv is None else argv)

    log = configure(verbose=args.verbose)
    for note in paths.migrate_legacy_data():
        log.info("Migrated %s", note)

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    application = QApplication(sys.argv[:1] + (argv or []))
    application.setApplicationName("GhostWrite")
    application.setApplicationDisplayName("GhostWrite")
    application.setOrganizationName("GhostWrite")
    application.setApplicationVersion(__version__)
    application.setFont(QFont(application.font().family(), 10))

    icon_path = Path(__file__).parent / "logo.png"
    if icon_path.exists():
        application.setWindowIcon(QIcon(str(icon_path)))

    config = Config()
    if args.theme:
        config.set("theme", args.theme)
    if args.timeout:
        config.set("inactivity_timeout", args.timeout)

    # Imported after QApplication exists so widget construction is safe.
    from app.ui.main_window import MainWindow

    window = MainWindow(config)
    window.centre_on_screen()
    window.show()

    if args.fullscreen:
        window.toggle_fullscreen()

    if args.file:
        try:
            window.editor.set_text(window.file_handler.load_text(args.file))
        except OSError as error:
            log.error("Could not open %s: %s", args.file, error)
    else:
        window.offer_recovery()

    log.info("GhostWrite %s started", __version__)
    return application.exec()


if __name__ == "__main__":
    sys.exit(main())
