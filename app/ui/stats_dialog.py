"""Lifetime writing statistics.

The 0.x app tracked six numbers and showed none of them anywhere except a
cramped status bar, discarding them at exit. Since sessions are now stored
(see :mod:`app.utils.history`), they can be shown back: this dialog is the
payoff for keeping the log.
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QGridLayout,
                             QGroupBox, QHBoxLayout, QLabel, QListWidget,
                             QListWidgetItem, QMessageBox, QPushButton,
                             QVBoxLayout, QWidget)

from app.ui.theme import Theme
from app.ui.widgets import MetricTile, Sparkline
from app.utils.history import HistoryStore


def format_duration(seconds: float) -> str:
    """Render a duration as ``45s``, ``12m`` or ``3h 04m``."""
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds}s"
    minutes, secs = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m"
    hours, mins = divmod(minutes, 60)
    return f"{hours}h {mins:02d}m"


class StatsDialog(QDialog):
    """A dashboard of lifetime and recent writing statistics."""

    def __init__(self, history: HistoryStore, theme: Theme, parent: Optional[QWidget] = None):
        """
        Args:
            history: Store to read sessions from.
            theme: Active theme, for the custom-painted chart.
            parent: Parent widget.
        """
        super().__init__(parent)

        self.history = history
        self.theme = theme
        self.setWindowTitle("Your writing")
        self.setMinimumSize(560, 580)
        self.setModal(True)

        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(16)

        title = QLabel("Your writing")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        self.subtitle = QLabel("")
        self.subtitle.setObjectName("SectionHint")
        layout.addWidget(self.subtitle)

        grid_box = QWidget()
        grid = QGridLayout(grid_box)
        grid.setContentsMargins(0, 4, 0, 4)
        grid.setHorizontalSpacing(28)
        grid.setVerticalSpacing(16)

        self.tiles = {
            "words": MetricTile("Words written"),
            "time": MetricTile("Time writing"),
            "sessions": MetricTile("Sessions"),
            "day_streak": MetricTile("Day streak"),
            "best_run": MetricTile("Longest run"),
            "lost": MetricTile("Words lost"),
        }
        for index, key in enumerate(
            ("words", "time", "sessions", "day_streak", "best_run", "lost")
        ):
            grid.addWidget(self.tiles[key], index // 3, index % 3)
        layout.addWidget(grid_box)

        chart_group = QGroupBox("Last 14 days")
        chart_layout = QVBoxLayout(chart_group)
        self.sparkline = Sparkline()
        self.sparkline.apply_theme(self.theme)
        chart_layout.addWidget(self.sparkline)
        layout.addWidget(chart_group)

        sessions_group = QGroupBox("Recent sessions")
        sessions_layout = QVBoxLayout(sessions_group)
        self.session_list = QListWidget()
        self.session_list.setAlternatingRowColors(False)
        sessions_layout.addWidget(self.session_list)
        layout.addWidget(sessions_group, stretch=1)

        buttons = QDialogButtonBox(self)
        clear = QPushButton("Clear history")
        clear.setProperty("variant", "danger")
        clear.clicked.connect(self._clear_history)
        buttons.addButton(clear, QDialogButtonBox.ButtonRole.DestructiveRole)

        close = QPushButton("Close")
        close.setProperty("variant", "primary")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        buttons.addButton(close, QDialogButtonBox.ButtonRole.AcceptRole)
        layout.addWidget(buttons)

    # ---------------------------------------------------------------- data
    def refresh(self) -> None:
        """Reload every figure from the history store."""
        summary = self.history.summary()

        self.tiles["words"].set_value(f"{summary.total_words:,}")
        self.tiles["time"].set_value(format_duration(summary.total_time))
        self.tiles["sessions"].set_value(str(summary.total_sessions))
        self.tiles["day_streak"].set_value(
            f"{summary.current_day_streak} day{'' if summary.current_day_streak == 1 else 's'}"
        )
        self.tiles["best_run"].set_value(format_duration(summary.best_streak))
        self.tiles["lost"].set_value(f"{summary.total_words_lost:,}")

        if summary.total_sessions:
            self.subtitle.setText(
                f"{summary.days_written} day{'' if summary.days_written == 1 else 's'} written on"
                f"  ·  best session {summary.best_session_words:,} words"
                f"  ·  best pace {summary.best_wpm:.0f} wpm"
            )
        else:
            self.subtitle.setText("No sessions recorded yet. Write something and it will show up here.")

        self.sparkline.set_data(self.history.daily_words(14))

        self.session_list.clear()
        if not summary.recent:
            item = QListWidgetItem("Nothing yet.")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.session_list.addItem(item)
            return

        for record in summary.recent:
            when = record.started.strftime("%a %d %b, %H:%M")
            detail = (
                f"{record.words:,} words  ·  {format_duration(record.active_time)}"
                f"  ·  {record.wpm:.0f} wpm"
            )
            if record.words_lost:
                detail += f"  ·  {record.words_lost} lost"
            if record.goal_met:
                detail += "  ·  goal met"
            self.session_list.addItem(QListWidgetItem(f"{when}      {detail}"))

    def _clear_history(self) -> None:
        """Erase all stored sessions after confirmation."""
        reply = QMessageBox.question(
            self,
            "Clear history",
            "Delete every recorded session? Your saved writing is not affected.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply is QMessageBox.StandardButton.Yes:
            self.history.clear()
            self.refresh()
