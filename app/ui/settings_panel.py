"""The preferences dialog.

Four tabs instead of one long column, every control bound to a schema key,
and - critically - the values are applied when you press Save rather than
requiring a restart. The 0.x dialog exposed a "Warning Time" spin box that
was hard-coded to 2 and never persisted anywhere; every control here round
-trips through :class:`~app.utils.config.Config`.
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                             QDoubleSpinBox, QFontComboBox, QFormLayout,
                             QGroupBox, QHBoxLayout, QLabel, QMessageBox,
                             QPushButton, QSlider, QSpinBox, QTabWidget,
                             QVBoxLayout, QWidget)

from app.core.deletion_engine import DeletionMode
from app.ui.theme import THEMES
from app.utils.config import Config


class SettingsPanel(QDialog):
    """Preferences, grouped by what the writer is trying to change."""

    def __init__(self, config: Config, parent: Optional[QWidget] = None):
        """
        Args:
            config: Application configuration to read and write.
            parent: Parent widget.
        """
        super().__init__(parent)

        self.config = config
        self.setWindowTitle("GhostWrite Preferences")
        self.setMinimumSize(540, 560)
        self.setModal(True)

        self._build_ui()
        self._load_settings()

    # ------------------------------------------------------------------ ui
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(14)

        tabs = QTabWidget(self)
        tabs.addTab(self._decay_tab(), "Decay")
        tabs.addTab(self._appearance_tab(), "Appearance")
        tabs.addTab(self._behaviour_tab(), "Behaviour")
        tabs.addTab(self._data_tab(), "Data")
        layout.addWidget(tabs, stretch=1)

        buttons = QDialogButtonBox(self)
        self.reset_button = QPushButton("Reset to defaults", self)
        self.reset_button.setProperty("variant", "quiet")
        self.reset_button.clicked.connect(self._reset_to_defaults)
        buttons.addButton(self.reset_button, QDialogButtonBox.ButtonRole.ResetRole)

        self.cancel_button = QPushButton("Cancel", self)
        self.cancel_button.clicked.connect(self.reject)
        buttons.addButton(self.cancel_button, QDialogButtonBox.ButtonRole.RejectRole)

        self.save_button = QPushButton("Save", self)
        self.save_button.setProperty("variant", "primary")
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self._save_settings)
        buttons.addButton(self.save_button, QDialogButtonBox.ButtonRole.AcceptRole)

        layout.addWidget(buttons)

    @staticmethod
    def _page() -> tuple[QWidget, QVBoxLayout]:
        """Create a tab page with consistent padding."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(6, 14, 6, 6)
        layout.setSpacing(14)
        return page, layout

    @staticmethod
    def _hint(text: str) -> QLabel:
        """Create a small explanatory label."""
        label = QLabel(text)
        label.setObjectName("FieldHint")
        label.setWordWrap(True)
        return label

    def _decay_tab(self) -> QWidget:
        page, layout = self._page()

        group = QGroupBox("The countdown")
        form = QFormLayout(group)
        form.setSpacing(10)

        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(1, 60)
        self.timeout_spin.setSuffix(" seconds")
        form.addRow("Stillness allowed", self.timeout_spin)

        self.grace_spin = QDoubleSpinBox()
        self.grace_spin.setRange(0.0, 15.0)
        self.grace_spin.setSingleStep(0.5)
        self.grace_spin.setSuffix(" seconds")
        form.addRow("Warn before decay", self.grace_spin)
        form.addRow("", self._hint("How early the bar turns amber and the warning sounds."))

        layout.addWidget(group)

        group = QGroupBox("The decay")
        form = QFormLayout(group)
        form.setSpacing(10)

        self.mode_combo = QComboBox()
        for mode in DeletionMode:
            self.mode_combo.addItem(mode.label, mode.value)
        self.mode_combo.currentIndexChanged.connect(self._update_mode_hint)
        form.addRow("Eats", self.mode_combo)

        self.mode_hint = self._hint("")
        form.addRow("", self.mode_hint)

        speed_row = QHBoxLayout()
        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setRange(1, 40)
        self.speed_slider.valueChanged.connect(
            lambda value: self.speed_label.setText(f"{value / 100:.2f}s")
        )
        self.speed_label = QLabel("0.06s")
        self.speed_label.setMinimumWidth(48)
        speed_row.addWidget(self.speed_slider)
        speed_row.addWidget(self.speed_label)
        form.addRow("Interval between bites", speed_row)

        self.accelerate_check = QCheckBox("Decay speeds up the longer you stall")
        form.addRow("", self.accelerate_check)

        self.ember_check = QCheckBox("Glow the words that are about to go")
        form.addRow("", self.ember_check)

        layout.addWidget(group)
        layout.addStretch(1)
        return page

    def _appearance_tab(self) -> QWidget:
        page, layout = self._page()

        group = QGroupBox("Theme")
        form = QFormLayout(group)
        form.setSpacing(10)

        self.theme_combo = QComboBox()
        for key, theme in THEMES.items():
            self.theme_combo.addItem(theme.name, key)
        self.theme_combo.currentIndexChanged.connect(self._update_theme_hint)
        form.addRow("Palette", self.theme_combo)

        self.theme_hint = self._hint("")
        form.addRow("", self.theme_hint)
        layout.addWidget(group)

        group = QGroupBox("Type")
        form = QFormLayout(group)
        form.setSpacing(10)

        self.font_combo = QFontComboBox()
        form.addRow("Family", self.font_combo)

        self.size_spin = QSpinBox()
        self.size_spin.setRange(10, 48)
        self.size_spin.setSuffix(" pt")
        form.addRow("Size", self.size_spin)

        self.line_height_spin = QDoubleSpinBox()
        self.line_height_spin.setRange(1.0, 2.5)
        self.line_height_spin.setSingleStep(0.1)
        form.addRow("Line height", self.line_height_spin)

        self.measure_spin = QSpinBox()
        self.measure_spin.setRange(40, 140)
        self.measure_spin.setSuffix(" characters")
        form.addRow("Line length", self.measure_spin)
        form.addRow("", self._hint("Caps how wide the text column grows. 60-75 reads best."))

        layout.addWidget(group)

        group = QGroupBox("Focus aids")
        box = QVBoxLayout(group)
        self.paragraph_focus_check = QCheckBox("Dim every paragraph but the one I am writing")
        self.typewriter_check = QCheckBox("Keep the current line vertically centred")
        self.stats_check = QCheckBox("Show live word count and speed")
        box.addWidget(self.paragraph_focus_check)
        box.addWidget(self.typewriter_check)
        box.addWidget(self.stats_check)
        layout.addWidget(group)

        layout.addStretch(1)
        return page

    def _behaviour_tab(self) -> QWidget:
        page, layout = self._page()

        group = QGroupBox("Feedback")
        box = QVBoxLayout(group)
        self.warning_check = QCheckBox("Warn me in the status bar before decay starts")
        self.motivation_check = QCheckBox("Acknowledge it when I survive a decay run")
        box.addWidget(self.warning_check)
        box.addWidget(self.motivation_check)

        self.sound_check = QCheckBox("Play audio cues")
        box.addWidget(self.sound_check)

        volume_row = QHBoxLayout()
        volume_row.addWidget(QLabel("Volume"))
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        volume_row.addWidget(self.volume_slider)
        box.addLayout(volume_row)
        self.sound_check.toggled.connect(self.volume_slider.setEnabled)

        layout.addWidget(group)

        group = QGroupBox("Rules")
        box = QVBoxLayout(group)
        self.undo_check = QCheckBox("Allow undo and redo")
        box.addWidget(self.undo_check)
        box.addWidget(self._hint("Off by default. Undo is how the inner editor sneaks back in."))

        self.hardcore_check = QCheckBox("Hardcore: no saving until the session goal is met")
        box.addWidget(self.hardcore_check)
        box.addWidget(self._hint("You can always abandon the goal to unlock your work."))

        self.confirm_exit_check = QCheckBox("Ask before closing with unsaved work")
        box.addWidget(self.confirm_exit_check)

        layout.addWidget(group)
        layout.addStretch(1)
        return page

    def _data_tab(self) -> QWidget:
        page, layout = self._page()

        group = QGroupBox("Safety net")
        form = QFormLayout(group)
        form.setSpacing(10)

        self.autosave_spin = QSpinBox()
        self.autosave_spin.setRange(5, 600)
        self.autosave_spin.setSuffix(" seconds")
        form.addRow("Snapshot every", self.autosave_spin)
        form.addRow(
            "",
            self._hint(
                "A rolling recovery snapshot, offered back to you if the app is closed "
                "or crashes with unsaved work."
            ),
        )
        layout.addWidget(group)

        group = QGroupBox("Saving")
        form = QFormLayout(group)
        form.setSpacing(10)

        self.format_combo = QComboBox()
        self.format_combo.addItem("Markdown (.md)", "md")
        self.format_combo.addItem("Plain text (.txt)", "txt")
        form.addRow("Default format", self.format_combo)
        layout.addWidget(group)

        group = QGroupBox("Where things live")
        box = QVBoxLayout(group)
        from app.utils import paths

        for label, path in (
            ("Settings", paths.config_file()),
            ("Snapshots", paths.sessions_dir()),
            ("History", paths.history_file()),
            ("Saved work", paths.default_output_dir()),
        ):
            row = QLabel(f"{label}:  {path}")
            row.setObjectName("FieldHint")
            row.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            row.setWordWrap(True)
            box.addWidget(row)
        layout.addWidget(group)

        layout.addStretch(1)
        return page

    # -------------------------------------------------------------- hints
    def _update_mode_hint(self) -> None:
        mode = DeletionMode.from_string(self.mode_combo.currentData())
        self.mode_hint.setText(mode.description)

    def _update_theme_hint(self) -> None:
        theme = THEMES.get(self.theme_combo.currentData())
        self.theme_hint.setText(theme.description if theme else "")

    # ------------------------------------------------------------- values
    def _load_settings(self) -> None:
        """Populate every control from the current configuration."""
        get = self.config.get

        self.timeout_spin.setValue(int(round(float(get("inactivity_timeout")))))
        self.grace_spin.setValue(float(get("grace_period")))

        self.mode_combo.setCurrentIndex(max(0, self.mode_combo.findData(get("deletion_mode"))))
        self._update_mode_hint()

        speed = int(round(float(get("deletion_speed")) * 100))
        self.speed_slider.setValue(max(1, speed))
        self.speed_label.setText(f"{float(get('deletion_speed')):.2f}s")
        self.accelerate_check.setChecked(bool(get("decay_acceleration")))
        self.ember_check.setChecked(bool(get("ember_preview")))

        self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(get("theme"))))
        self._update_theme_hint()
        self.font_combo.setCurrentFont(QFont(str(get("font_family"))))
        self.size_spin.setValue(int(get("font_size")))
        self.line_height_spin.setValue(float(get("line_height")))
        self.measure_spin.setValue(int(get("measure")))
        self.paragraph_focus_check.setChecked(bool(get("paragraph_focus")))
        self.typewriter_check.setChecked(bool(get("typewriter_scroll")))
        self.stats_check.setChecked(bool(get("show_statistics")))

        self.warning_check.setChecked(bool(get("visual_warning")))
        self.motivation_check.setChecked(bool(get("motivation_mode")))
        self.sound_check.setChecked(bool(get("sound_enabled")))
        self.volume_slider.setValue(int(float(get("sound_volume")) * 100))
        self.volume_slider.setEnabled(bool(get("sound_enabled")))
        self.undo_check.setChecked(bool(get("undo_enabled")))
        self.hardcore_check.setChecked(bool(get("hardcore_mode")))
        self.confirm_exit_check.setChecked(bool(get("confirm_on_exit")))

        self.autosave_spin.setValue(int(get("auto_save_interval")))
        self.format_combo.setCurrentIndex(max(0, self.format_combo.findData(get("export_format"))))

    def collect(self) -> dict:
        """Return the dialog's current values as a settings dictionary."""
        return {
            "inactivity_timeout": float(self.timeout_spin.value()),
            "grace_period": float(self.grace_spin.value()),
            "deletion_mode": self.mode_combo.currentData(),
            "deletion_speed": self.speed_slider.value() / 100.0,
            "decay_acceleration": self.accelerate_check.isChecked(),
            "ember_preview": self.ember_check.isChecked(),
            "theme": self.theme_combo.currentData(),
            "font_family": self.font_combo.currentFont().family(),
            "font_size": self.size_spin.value(),
            "line_height": self.line_height_spin.value(),
            "measure": self.measure_spin.value(),
            "paragraph_focus": self.paragraph_focus_check.isChecked(),
            "typewriter_scroll": self.typewriter_check.isChecked(),
            "show_statistics": self.stats_check.isChecked(),
            "visual_warning": self.warning_check.isChecked(),
            "motivation_mode": self.motivation_check.isChecked(),
            "sound_enabled": self.sound_check.isChecked(),
            "sound_volume": self.volume_slider.value() / 100.0,
            "undo_enabled": self.undo_check.isChecked(),
            "hardcore_mode": self.hardcore_check.isChecked(),
            "confirm_on_exit": self.confirm_exit_check.isChecked(),
            "auto_save_interval": self.autosave_spin.value(),
            "export_format": self.format_combo.currentData(),
        }

    def _save_settings(self) -> None:
        """Write every control's value and close."""
        self.config.update(self.collect())
        self.accept()

    def _reset_to_defaults(self) -> None:
        """Restore shipped defaults after confirmation."""
        reply = QMessageBox.question(
            self,
            "Reset preferences",
            "Restore every setting to its default?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply is QMessageBox.StandardButton.Yes:
            self.config.reset_to_defaults()
            self._load_settings()
