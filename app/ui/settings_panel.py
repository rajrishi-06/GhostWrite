"""Settings panel for customizing application behavior."""
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, 
                            QSlider, QComboBox, QCheckBox, QPushButton,
                            QGroupBox, QSpinBox, QFontComboBox, QMessageBox)
from PyQt6.QtCore import Qt
from app.utils.config import Config


class SettingsPanel(QDialog):
    """Settings dialog for application customization."""
    
    def __init__(self, config: Config, parent=None):
        """
        Initialize settings panel.
        
        Args:
            config: Application configuration
            parent: Parent widget
        """
        super().__init__(parent)
        
        self.config = config
        self.setWindowTitle("Settings")
        self.setMinimumWidth(500)
        self.setMinimumHeight(600)
        
        self._setup_ui()
        self._load_settings()
    
    def _setup_ui(self) -> None:
        """Set up the user interface."""
        layout = QVBoxLayout()
        
        # Timer Settings
        timer_group = self._create_timer_settings()
        layout.addWidget(timer_group)
        
        # Appearance Settings
        appearance_group = self._create_appearance_settings()
        layout.addWidget(appearance_group)
        
        # Behavior Settings
        behavior_group = self._create_behavior_settings()
        layout.addWidget(behavior_group)
        
        # Auto-save Settings
        autosave_group = self._create_autosave_settings()
        layout.addWidget(autosave_group)
        
        # Buttons
        button_layout = QHBoxLayout()
        
        self.reset_button = QPushButton("Reset to Defaults")
        self.reset_button.clicked.connect(self._reset_to_defaults)
        button_layout.addWidget(self.reset_button)
        
        button_layout.addStretch()
        
        self.save_button = QPushButton("Save")
        self.save_button.clicked.connect(self._save_settings)
        button_layout.addWidget(self.save_button)
        
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        button_layout.addWidget(self.cancel_button)
        
        layout.addLayout(button_layout)
        
        self.setLayout(layout)
    
    def _create_timer_settings(self) -> QGroupBox:
        """Create timer settings group."""
        group = QGroupBox("Timer Settings")
        layout = QVBoxLayout()
        
        # Inactivity timeout
        timeout_layout = QHBoxLayout()
        timeout_layout.addWidget(QLabel("Inactivity Timeout:"))
        
        self.timeout_spin = QSpinBox()
        self.timeout_spin.setMinimum(1)
        self.timeout_spin.setMaximum(60)
        self.timeout_spin.setSuffix(" seconds")
        timeout_layout.addWidget(self.timeout_spin)
        
        layout.addLayout(timeout_layout)
        
        # Deletion speed
        speed_layout = QHBoxLayout()
        speed_layout.addWidget(QLabel("Deletion Speed:"))
        
        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setMinimum(1)
        self.speed_slider.setMaximum(20)
        self.speed_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.speed_slider.setTickInterval(5)
        speed_layout.addWidget(self.speed_slider)
        
        self.speed_label = QLabel("0.05s")
        speed_layout.addWidget(self.speed_label)
        
        self.speed_slider.valueChanged.connect(
            lambda v: self.speed_label.setText(f"{v * 0.01:.2f}s")
        )
        
        layout.addLayout(speed_layout)
        
        # Warning threshold
        warning_layout = QHBoxLayout()
        warning_layout.addWidget(QLabel("Warning Time:"))
        
        self.warning_spin = QSpinBox()
        self.warning_spin.setMinimum(1)
        self.warning_spin.setMaximum(10)
        self.warning_spin.setSuffix(" seconds")
        warning_layout.addWidget(self.warning_spin)
        
        layout.addLayout(warning_layout)
        
        group.setLayout(layout)
        return group
    
    def _create_appearance_settings(self) -> QGroupBox:
        """Create appearance settings group."""
        group = QGroupBox("Appearance")
        layout = QVBoxLayout()
        
        # Font family
        font_layout = QHBoxLayout()
        font_layout.addWidget(QLabel("Font Family:"))
        
        self.font_combo = QFontComboBox()
        font_layout.addWidget(self.font_combo)
        
        layout.addLayout(font_layout)
        
        # Font size
        size_layout = QHBoxLayout()
        size_layout.addWidget(QLabel("Font Size:"))
        
        self.size_spin = QSpinBox()
        self.size_spin.setMinimum(8)
        self.size_spin.setMaximum(32)
        self.size_spin.setSuffix(" pt")
        size_layout.addWidget(self.size_spin)
        
        layout.addLayout(size_layout)
        
        # Theme
        theme_layout = QHBoxLayout()
        theme_layout.addWidget(QLabel("Theme:"))
        
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["Dark", "Light", "Focus"])
        theme_layout.addWidget(self.theme_combo)
        
        layout.addLayout(theme_layout)
        
        group.setLayout(layout)
        return group
    
    def _create_behavior_settings(self) -> QGroupBox:
        """Create behavior settings group."""
        group = QGroupBox("Behavior")
        layout = QVBoxLayout()
        
        # Sound effects
        self.sound_check = QCheckBox("Enable sound effects on deletion")
        layout.addWidget(self.sound_check)
        
        # Visual warning
        self.warning_check = QCheckBox("Show visual warning before deletion")
        layout.addWidget(self.warning_check)
        
        # Undo enabled
        self.undo_check = QCheckBox("Enable undo/redo (not recommended)")
        layout.addWidget(self.undo_check)
        
        # Motivation mode
        self.motivation_check = QCheckBox("Show motivational messages")
        layout.addWidget(self.motivation_check)
        
        # Statistics
        self.stats_check = QCheckBox("Show session statistics")
        layout.addWidget(self.stats_check)
        
        group.setLayout(layout)
        return group
    
    def _create_autosave_settings(self) -> QGroupBox:
        """Create auto-save settings group."""
        group = QGroupBox("Auto-Save")
        layout = QVBoxLayout()
        
        # Auto-save interval
        interval_layout = QHBoxLayout()
        interval_layout.addWidget(QLabel("Auto-save Interval:"))
        
        self.autosave_spin = QSpinBox()
        self.autosave_spin.setMinimum(10)
        self.autosave_spin.setMaximum(300)
        self.autosave_spin.setSuffix(" seconds")
        interval_layout.addWidget(self.autosave_spin)
        
        layout.addLayout(interval_layout)
        
        # Info label
        info_label = QLabel("Auto-saves create backup files in app/assets/sessions/")
        info_label.setStyleSheet("QLabel { color: gray; font-size: 10pt; }")
        layout.addWidget(info_label)
        
        group.setLayout(layout)
        return group
    
    def _load_settings(self) -> None:
        """Load current settings into the UI."""
        # Timer settings
        self.timeout_spin.setValue(int(self.config.get("inactivity_timeout", 5)))
        
        speed = self.config.get("deletion_speed", 0.05)
        self.speed_slider.setValue(int(speed * 100))
        self.speed_label.setText(f"{speed:.2f}s")
        
        self.warning_spin.setValue(2)  # Default warning time
        
        # Appearance
        self.font_combo.setCurrentFont(self.config.get("font_family", "Courier New"))
        self.size_spin.setValue(self.config.get("font_size", 16))
        
        theme = self.config.get("theme", "dark")
        theme_index = {"dark": 0, "light": 1, "focus": 2}.get(theme, 0)
        self.theme_combo.setCurrentIndex(theme_index)
        
        # Behavior
        self.sound_check.setChecked(self.config.get("sound_enabled", True))
        self.warning_check.setChecked(self.config.get("visual_warning", True))
        self.undo_check.setChecked(self.config.get("undo_enabled", False))
        self.motivation_check.setChecked(self.config.get("motivation_mode", True))
        self.stats_check.setChecked(self.config.get("show_statistics", True))
        
        # Auto-save
        self.autosave_spin.setValue(self.config.get("auto_save_interval", 30))
    
    def _save_settings(self) -> None:
        """Save settings and close dialog."""
        # Timer settings
        self.config.set("inactivity_timeout", float(self.timeout_spin.value()))
        self.config.set("deletion_speed", self.speed_slider.value() * 0.01)
        
        # Appearance
        self.config.set("font_family", self.font_combo.currentFont().family())
        self.config.set("font_size", self.size_spin.value())
        
        theme_map = {0: "dark", 1: "light", 2: "focus"}
        self.config.set("theme", theme_map[self.theme_combo.currentIndex()])
        
        # Behavior
        self.config.set("sound_enabled", self.sound_check.isChecked())
        self.config.set("visual_warning", self.warning_check.isChecked())
        self.config.set("undo_enabled", self.undo_check.isChecked())
        self.config.set("motivation_mode", self.motivation_check.isChecked())
        self.config.set("show_statistics", self.stats_check.isChecked())
        
        # Auto-save
        self.config.set("auto_save_interval", self.autosave_spin.value())
        
        # Show confirmation
        QMessageBox.information(
            self,
            "Settings Saved",
            "Settings saved successfully!\nSome changes may require restart to take full effect."
        )
        
        self.accept()
    
    def _reset_to_defaults(self) -> None:
        """Reset all settings to default values."""
        reply = QMessageBox.question(
            self,
            "Reset Settings",
            "Are you sure you want to reset all settings to defaults?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            self.config.reset_to_defaults()
            self._load_settings()
            
            QMessageBox.information(
                self,
                "Settings Reset",
                "All settings have been reset to defaults."
            )
