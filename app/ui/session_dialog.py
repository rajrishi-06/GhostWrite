"""Choosing what a writing session is for.

A timeout alone is a threat; a goal is a reason to keep going. This dialog
opens on demand (Ctrl+G) and sets the finish line for the current session.
"""
from __future__ import annotations

from typing import Optional, Tuple

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QDialogButtonBox,
                             QHBoxLayout, QLabel, QPushButton, QRadioButton,
                             QSpinBox, QVBoxLayout, QWidget)

from app.core.goals import GoalKind
from app.utils.config import Config


class SessionDialog(QDialog):
    """Pick a goal for this session."""

    def __init__(self, config: Config, parent: Optional[QWidget] = None):
        """
        Args:
            config: Configuration supplying the remembered defaults.
            parent: Parent widget.
        """
        super().__init__(parent)

        self.config = config
        self.setWindowTitle("Start a session")
        self.setMinimumWidth(420)
        self.setModal(True)

        self._build_ui()
        self._load()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(8)

        title = QLabel("What are you writing toward?")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        hint = QLabel("A finish line makes the timeout feel like a game instead of a threat.")
        hint.setObjectName("SectionHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addSpacing(10)

        self.group = QButtonGroup(self)

        self.free_radio = QRadioButton("Free write - no target")
        self.group.addButton(self.free_radio)
        layout.addWidget(self.free_radio)

        words_row = QHBoxLayout()
        self.words_radio = QRadioButton("Reach")
        self.group.addButton(self.words_radio)
        words_row.addWidget(self.words_radio)
        self.words_spin = QSpinBox()
        self.words_spin.setRange(25, 20000)
        self.words_spin.setSingleStep(50)
        self.words_spin.setSuffix(" words")
        words_row.addWidget(self.words_spin)
        words_row.addStretch(1)
        layout.addLayout(words_row)

        minutes_row = QHBoxLayout()
        self.minutes_radio = QRadioButton("Survive")
        self.group.addButton(self.minutes_radio)
        minutes_row.addWidget(self.minutes_radio)
        self.minutes_spin = QSpinBox()
        self.minutes_spin.setRange(1, 480)
        self.minutes_spin.setSuffix(" minutes")
        minutes_row.addWidget(self.minutes_spin)
        minutes_row.addStretch(1)
        layout.addLayout(minutes_row)

        layout.addSpacing(12)

        self.hardcore_check = QCheckBox("Hardcore - I cannot save until I get there")
        layout.addWidget(self.hardcore_check)
        hardcore_hint = QLabel("You can abandon the goal at any time to unlock your work.")
        hardcore_hint.setObjectName("FieldHint")
        hardcore_hint.setWordWrap(True)
        layout.addWidget(hardcore_hint)

        layout.addSpacing(14)

        buttons = QDialogButtonBox(self)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addButton(cancel, QDialogButtonBox.ButtonRole.RejectRole)

        start = QPushButton("Start writing")
        start.setProperty("variant", "primary")
        start.setDefault(True)
        start.clicked.connect(self.accept)
        buttons.addButton(start, QDialogButtonBox.ButtonRole.AcceptRole)
        layout.addWidget(buttons)

        for radio in (self.free_radio, self.words_radio, self.minutes_radio):
            radio.toggled.connect(self._sync_enabled)

    def _load(self) -> None:
        """Preselect the remembered goal."""
        kind = GoalKind.from_string(self.config.get("goal_kind"))
        self.words_spin.setValue(int(self.config.get("goal_words")))
        self.minutes_spin.setValue(int(self.config.get("goal_minutes")))
        self.hardcore_check.setChecked(bool(self.config.get("hardcore_mode")))

        {
            GoalKind.WORDS: self.words_radio,
            GoalKind.MINUTES: self.minutes_radio,
        }.get(kind, self.free_radio).setChecked(True)
        self._sync_enabled()

    def _sync_enabled(self) -> None:
        """Grey out the inputs that do not apply to the chosen goal."""
        self.words_spin.setEnabled(self.words_radio.isChecked())
        self.minutes_spin.setEnabled(self.minutes_radio.isChecked())
        self.hardcore_check.setEnabled(not self.free_radio.isChecked())
        if self.free_radio.isChecked():
            self.hardcore_check.setChecked(False)

    def result_goal(self) -> Tuple[GoalKind, int, bool]:
        """Return the chosen ``(kind, target, hardcore)``."""
        if self.words_radio.isChecked():
            return GoalKind.WORDS, self.words_spin.value(), self.hardcore_check.isChecked()
        if self.minutes_radio.isChecked():
            return GoalKind.MINUTES, self.minutes_spin.value(), self.hardcore_check.isChecked()
        return GoalKind.NONE, 0, False
