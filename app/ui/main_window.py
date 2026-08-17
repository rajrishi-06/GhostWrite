"""The application window: shortcuts, saving, recovery, lifecycle."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QCloseEvent, QGuiApplication, QKeySequence, QShortcut
from PyQt6.QtWidgets import (QApplication, QFileDialog, QMainWindow,
                             QMessageBox, QWidget)

from app.core.goals import GoalKind
from app.ui.editor import EditorWidget
from app.ui.session_dialog import SessionDialog
from app.ui.settings_panel import SettingsPanel
from app.ui.stats_dialog import StatsDialog
from app.ui.theme import build_stylesheet, get_theme, theme_keys
from app.utils.config import Config
from app.utils.file_handler import FileHandler
from app.utils.history import HistoryStore
from app.utils.logging_setup import get_logger

log = get_logger("window")


class MainWindow(QMainWindow):
    """Hosts the editor and owns everything outside the writing surface."""

    def __init__(self, config: Optional[Config] = None):
        """
        Args:
            config: Optional pre-built configuration, mainly for tests.
        """
        super().__init__()

        self.config = config if config is not None else Config()
        self.history = HistoryStore()
        self.file_handler = FileHandler(self.config.get("output_directory") or None)
        self._last_saved_path: Optional[Path] = None
        self._dirty_since_save = False

        self.setWindowTitle("GhostWrite")
        self.setMinimumSize(760, 560)
        self.resize(1000, 720)

        self.editor = EditorWidget(self.config, history=self.history)
        self.setCentralWidget(self.editor)

        self._connect_signals()
        self._setup_shortcuts()
        self.apply_theme()

    # =====================================================================
    # setup
    # =====================================================================
    def _connect_signals(self) -> None:
        self.editor.save_requested.connect(self.panic_save)
        self.editor.settings_requested.connect(self.show_settings)
        self.editor.stats_requested.connect(self.show_stats)
        self.editor.goal_requested.connect(self.show_session_dialog)
        self.editor.notify.connect(self.editor.show_toast)
        self.editor.text_changed.connect(self._on_text_changed)
        self.editor.session_manager.autosave_due.connect(self.autosave)
        self.editor.goal_chip.mousePressEvent = self._on_goal_chip_clicked

    def _setup_shortcuts(self) -> None:
        """Bind every keyboard shortcut."""
        bindings = (
            ("Ctrl+S", self.panic_save),
            ("Ctrl+Shift+S", self.save_as),
            ("Ctrl+O", self.open_file),
            ("Ctrl+E", self.export_file),
            ("Ctrl+G", self.show_session_dialog),
            ("Ctrl+H", self.show_stats),
            ("Ctrl+,", self.show_settings),
            ("Ctrl+F", self.toggle_fullscreen),
            ("F11", self.toggle_fullscreen),
            ("Ctrl+Shift+T", self.cycle_theme),
            ("Ctrl+N", self.new_session),
            ("Ctrl+Q", self.close),
            ("Esc", self.exit_fullscreen),
        )
        for sequence, handler in bindings:
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.activated.connect(handler)

    # =====================================================================
    # theming
    # =====================================================================
    def apply_theme(self) -> None:
        """Apply the configured theme to the whole application.

        Order matters: the repolish pass re-resolves every stylesheet rule,
        so the editor's typography must be applied *after* it. Doing it the
        other way round let the chrome font rules win and shrank the prose.
        """
        theme = get_theme(self.config.get("theme"))
        application = QApplication.instance()
        if application is not None:
            application.setStyleSheet(build_stylesheet(theme))
        self._repolish()
        self.editor.apply_theme()

    def _repolish(self) -> None:
        """Force Qt to re-evaluate property-based selectors after a restyle."""
        for widget in self.findChildren(QWidget):
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def cycle_theme(self) -> None:
        """Step to the next theme."""
        keys = theme_keys()
        current = str(self.config.get("theme"))
        index = keys.index(current) if current in keys else 0
        next_key = keys[(index + 1) % len(keys)]
        self.config.set("theme", next_key)
        self.apply_theme()
        self.editor.show_toast(f"Theme: {get_theme(next_key).name}")

    # =====================================================================
    # saving
    # =====================================================================
    def _on_text_changed(self, text: str) -> None:
        self._dirty_since_save = bool(text.strip())

    def _blocked_by_hardcore(self) -> bool:
        """Refuse to release the text while a hardcore goal is unmet."""
        if not self.editor.goal.locked:
            return False

        reply = QMessageBox.question(
            self,
            "Hardcore session",
            f"You set a goal of {self.editor.goal.target} {self.editor.goal.unit()} "
            f"and you are at {self.editor.goal.label()}.\n\n"
            "Abandon the goal to unlock saving?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply is QMessageBox.StandardButton.Yes:
            self.editor.goal.abandon()
            self.editor._refresh_goal_display()
            return False
        return True

    def panic_save(self) -> None:
        """Save immediately, without a modal confirmation.

        The 0.x version popped a ``QMessageBox`` on every save. In an app
        that eats text while you are not typing, a modal that steals focus
        mid-sentence is the worst possible acknowledgement - so this
        confirms with a toast instead.
        """
        text = self.editor.get_text()
        if not text.strip():
            self.editor.show_toast("Nothing to save yet.", "warning")
            return

        if self._blocked_by_hardcore():
            return

        try:
            path = self.file_handler.save_text(
                text, extension=str(self.config.get("export_format"))
            )
        except OSError as error:
            log.error("Save failed: %s", error)
            QMessageBox.critical(self, "Could not save", f"Saving failed:\n{error}")
            return

        self._last_saved_path = path
        self._dirty_since_save = False
        self.file_handler.clear_recovery()
        self.editor.show_toast(f"Saved to {path.name}", "success")
        self.editor._set_status(f"Saved to {path}", tone="success")

    def save_as(self) -> None:
        """Save to a location chosen by the writer."""
        text = self.editor.get_text()
        if not text.strip():
            self.editor.show_toast("Nothing to save yet.", "warning")
            return
        if self._blocked_by_hardcore():
            return

        self.editor.pause_decay()
        try:
            suggested = self.file_handler.default_directory / self.file_handler.generate_filename(
                extension=str(self.config.get("export_format")), text=text
            )
            path, _ = QFileDialog.getSaveFileName(
                self,
                "Save your writing",
                str(suggested),
                "Markdown (*.md);;Plain text (*.txt);;All files (*)",
            )
        finally:
            self.editor.resume_decay()

        if not path:
            return

        try:
            saved = self.file_handler.export(text, path)
        except OSError as error:
            QMessageBox.critical(self, "Could not save", f"Saving failed:\n{error}")
            return

        self._last_saved_path = saved
        self._dirty_since_save = False
        self.editor.show_toast(f"Saved to {saved.name}", "success")

    def export_file(self) -> None:
        """Alias for :meth:`save_as`, bound to Ctrl+E."""
        self.save_as()

    def open_file(self) -> None:
        """Load an existing document into the editor."""
        if not self._confirm_discard("Open a different file?"):
            return

        self.editor.pause_decay()
        try:
            path, _ = QFileDialog.getOpenFileName(
                self,
                "Open writing",
                str(self.file_handler.default_directory),
                "Text files (*.md *.txt);;All files (*)",
            )
        finally:
            self.editor.resume_decay()

        if not path:
            return

        try:
            text = self.file_handler.load_text(path)
        except OSError as error:
            QMessageBox.critical(self, "Could not open", f"Opening failed:\n{error}")
            return

        self.editor.set_text(text)
        self._last_saved_path = Path(path)
        self._dirty_since_save = False
        self.editor.show_toast(f"Opened {Path(path).name}")

    def autosave(self) -> None:
        """Write the rolling recovery snapshot."""
        text = self.editor.get_text()
        if not text.strip():
            return
        try:
            self.file_handler.save_recovery(text)
            log.debug("Autosaved %d characters", len(text))
        except OSError as error:
            log.warning("Autosave failed: %s", error)

    # =====================================================================
    # recovery
    # =====================================================================
    def offer_recovery(self) -> None:
        """Offer to restore unsaved work found from a previous run."""
        text = self.file_handler.read_recovery()
        if not text:
            return

        when = self.file_handler.recovery_timestamp()
        stamp = when.strftime("%d %b at %H:%M") if when else "an earlier session"
        words = len(text.split())

        box = QMessageBox(self)
        box.setWindowTitle("Unsaved work found")
        box.setText(f"GhostWrite has {words} unsaved words from {stamp}.")
        box.setInformativeText("Restore them into the editor?")
        restore = box.addButton("Restore", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Discard", QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(restore)
        box.exec()

        if box.clickedButton() is restore:
            self.editor.set_text(text)
            self.editor.show_toast(f"Restored {words} words", "success")
        else:
            self.file_handler.clear_recovery()

    # =====================================================================
    # dialogs
    # =====================================================================
    def show_settings(self) -> None:
        """Open preferences, pausing decay while it is open."""
        self.editor.pause_decay()
        dialog = SettingsPanel(self.config, self)
        try:
            if dialog.exec():
                self.apply_theme()
                self.editor.apply_settings()
                self.editor.show_toast("Preferences saved", "success")
        finally:
            self.editor.resume_decay()

    def show_stats(self) -> None:
        """Open the statistics dashboard."""
        self.editor.pause_decay()
        try:
            StatsDialog(self.history, get_theme(self.config.get("theme")), self).exec()
        finally:
            self.editor.resume_decay()

    def show_session_dialog(self) -> None:
        """Open the session goal picker."""
        self.editor.pause_decay()
        dialog = SessionDialog(self.config, self)
        try:
            if dialog.exec():
                kind, target, hardcore = dialog.result_goal()
                self.editor.start_goal(kind, target, hardcore)
                if kind is GoalKind.NONE:
                    self.editor.show_toast("Free writing - no target")
                else:
                    label = "words" if kind is GoalKind.WORDS else "minutes"
                    suffix = " · hardcore" if hardcore else ""
                    self.editor.show_toast(f"Goal: {target} {label}{suffix}", "success")
        finally:
            self.editor.resume_decay()

    def _on_goal_chip_clicked(self, event) -> None:
        """Make the header's goal chip clickable."""
        if event.button() is Qt.MouseButton.LeftButton:
            self.show_session_dialog()

    # =====================================================================
    # window modes
    # =====================================================================
    def toggle_fullscreen(self) -> None:
        """Enter or leave distraction-free mode."""
        if self.isFullScreen():
            self.showNormal()
            self.editor.toggle_fullscreen(False)
        else:
            self.showFullScreen()
            self.editor.toggle_fullscreen(True)

    def exit_fullscreen(self) -> None:
        """Leave distraction-free mode, if active."""
        if self.isFullScreen():
            self.showNormal()
            self.editor.toggle_fullscreen(False)

    def new_session(self) -> None:
        """Clear the page and start a fresh session."""
        if not self._confirm_discard("Start a new session?"):
            return

        self.editor.cleanup()
        self.editor.set_text("")
        self.editor.session_manager.start_session()
        self.editor.goal.reset()
        self.editor._refresh_goal_display()
        self._last_saved_path = None
        self._dirty_since_save = False
        self.editor.show_toast("New session")

    def centre_on_screen(self) -> None:
        """Place the window in the middle of the active screen."""
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geometry = self.frameGeometry()
        geometry.moveCenter(screen.availableGeometry().center())
        self.move(geometry.topLeft())

    # =====================================================================
    # lifecycle
    # =====================================================================
    def _confirm_discard(self, question: str) -> bool:
        """Ask before throwing away unsaved work. Returns whether to proceed."""
        if not self._dirty_since_save or not self.editor.get_text().strip():
            return True

        self.editor.pause_decay()
        try:
            reply = QMessageBox.question(
                self,
                "Unsaved work",
                f"{question}\nYour current text has not been saved.",
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save,
            )
        finally:
            self.editor.resume_decay()

        if reply is QMessageBox.StandardButton.Cancel:
            return False
        if reply is QMessageBox.StandardButton.Save:
            self.panic_save()
            return not self._dirty_since_save
        return True

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt naming
        """Save a recovery snapshot and close the session record."""
        self.editor.pause_decay()
        text = self.editor.get_text()

        if text.strip() and self._dirty_since_save and self.config.get("confirm_on_exit"):
            reply = QMessageBox.question(
                self,
                "Before you go",
                "Save your work before closing?",
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save,
            )
            if reply is QMessageBox.StandardButton.Cancel:
                event.ignore()
                self.editor.resume_decay()
                return
            if reply is QMessageBox.StandardButton.Save:
                self.panic_save()

        # Always leave a snapshot behind, whatever was chosen above.
        if text.strip() and self._dirty_since_save:
            try:
                self.file_handler.save_recovery(text)
            except OSError as error:
                log.warning("Could not write recovery snapshot: %s", error)

        self.editor.cleanup()
        event.accept()
