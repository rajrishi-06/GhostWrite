"""Main text editor widget with toolbar and status bar."""
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTextEdit, 
                            QLabel, QSlider, QComboBox, QPushButton, QToolBar,
                            QStatusBar, QMessageBox)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QSize
from PyQt6.QtGui import QFont, QKeyEvent, QTextCursor
from app.core.timer import InactivityTimer
from app.core.deletion_engine import DeletionEngine, DeletionMode
from app.core.session_manager import SessionManager
from app.utils.config import Config
from typing import Optional


class EditorWidget(QWidget):
    """
    Main editor widget with disappearing text functionality.
    
    Signals:
        text_changed: Emitted when text content changes
        save_requested: Emitted when panic save is triggered
        settings_requested: Emitted when settings should be shown
    """
    
    text_changed = pyqtSignal(str)
    save_requested = pyqtSignal()
    settings_requested = pyqtSignal()
    
    def __init__(self, config: Config):
        """
        Initialize the editor widget.
        
        Args:
            config: Application configuration
        """
        super().__init__()
        
        self.config = config
        self.is_fullscreen = False
        self.motivation_messages = [
            "� Keep going!",
            "� You're on a roll!",
            "✨ Great progress!",
            "🚀 Fantastic!",
            "⭐ Amazing streak!"
        ]
        self.last_motivation_index = 0
        
        self._setup_ui()
        self._setup_components()
        self._connect_signals()
        self._apply_theme()
    
    def _setup_ui(self) -> None:
        """Set up the user interface."""
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Toolbar
        self.toolbar = self._create_toolbar()
        layout.addWidget(self.toolbar)
        
        # Text editor
        self.text_edit = QTextEdit()
        self.text_edit.setPlaceholderText("Start typing... Text will disappear if you stop.")
        self.text_edit.setFont(QFont(
            self.config.get("font_family", "Courier New"),
            self.config.get("font_size", 16)
        ))
        
        # Disable undo if configured
        if not self.config.get("undo_enabled", False):
            self.text_edit.setUndoRedoEnabled(False)
        
        layout.addWidget(self.text_edit, stretch=1)
        
        # Status bar
        self.status_bar = QStatusBar()
        self.status_bar.setStyleSheet("""
            QStatusBar {
                background: #2d2d30;
                color: #cccccc;
                border-top: 1px solid #555;
                padding: 4px 8px;
                font-size: 12px;
            }
            QLabel {
                color: #cccccc;
                padding: 2px 8px;
                font-size: 12px;
            }
        """)
        
        self.status_label = QLabel("✨ Ready to write")
        self.stats_label = QLabel("📊 Words: 0 | Time: 0s | WPM: 0")
        self.streak_label = QLabel("🔥 Streak: 0s")
        
        self.status_bar.addWidget(self.status_label, stretch=1)
        self.status_bar.addPermanentWidget(self.stats_label)
        self.status_bar.addPermanentWidget(self.streak_label)
        
        layout.addWidget(self.status_bar)
        
        self.setLayout(layout)
    
    def _create_toolbar(self) -> QToolBar:
        """Create the toolbar with controls."""
        toolbar = QToolBar()
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(16, 16))
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        toolbar.setStyleSheet("""
            QToolBar {
                background: #2d2d30;
                border: none;
                padding: 8px;
                spacing: 12px;
            }
            QToolBar::separator {
                background: #555;
                width: 1px;
                margin: 4px 8px;
            }
            QLabel {
                color: #cccccc;
                font-size: 12px;
                font-weight: 500;
                padding: 0 4px;
            }
            QPushButton {
                background-color: #3c3c3c;
                color: #ffffff;
                border: 1px solid #555;
                border-radius: 4px;
                padding: 6px 12px;
                font-size: 12px;
                font-weight: 500;
                min-width: 80px;
            }
            QPushButton:hover {
                background-color: #4a4a4a;
                border: 1px solid #666;
            }
            QPushButton:pressed {
                background-color: #2d2d30;
            }
            QComboBox {
                background-color: #3c3c3c;
                color: #ffffff;
                border: 1px solid #555;
                border-radius: 4px;
                padding: 6px 12px;
                font-size: 12px;
                min-width: 100px;
            }
            QComboBox:hover {
                border: 1px solid #666;
            }
            QComboBox::drop-down {
                border: none;
                width: 20px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 4px solid transparent;
                border-right: 4px solid transparent;
                border-top: 5px solid #cccccc;
                margin-right: 8px;
            }
            QSlider::groove:horizontal {
                background: #555;
                height: 4px;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #007acc;
                border: 1px solid #005a9e;
                width: 14px;
                height: 14px;
                margin: -5px 0;
                border-radius: 7px;
            }
            QSlider::handle:horizontal:hover {
                background: #1e8ad6;
            }
        """)
        
        # Add spacing at the start
        toolbar.addWidget(QLabel(""))
        
        # Timeout slider section
        timeout_label = QLabel("⏱️ Timeout:")
        timeout_label.setStyleSheet("font-weight: 600;")
        toolbar.addWidget(timeout_label)
        
        self.timeout_slider = QSlider(Qt.Orientation.Horizontal)
        self.timeout_slider.setMinimum(1)
        self.timeout_slider.setMaximum(30)
        self.timeout_slider.setValue(int(self.config.get("inactivity_timeout", 5)))
        self.timeout_slider.setFixedWidth(120)
        self.timeout_slider.setTickPosition(QSlider.TickPosition.NoTicks)
        toolbar.addWidget(self.timeout_slider)
        
        self.timeout_label = QLabel(f"{self.timeout_slider.value()}s")
        self.timeout_label.setStyleSheet("min-width: 30px; font-weight: 600; color: #007acc;")
        toolbar.addWidget(self.timeout_label)
        
        toolbar.addSeparator()
        
        # Deletion mode selector
        mode_label = QLabel("🗑️ Mode:")
        mode_label.setStyleSheet("font-weight: 600;")
        toolbar.addWidget(mode_label)
        
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Character", "Word", "Line", "Fade"])
        
        # Set current mode
        current_mode = self.config.get("deletion_mode", "character")
        mode_index = {"character": 0, "word": 1, "line": 2, "fade": 3}.get(current_mode, 0)
        self.mode_combo.setCurrentIndex(mode_index)
        
        toolbar.addWidget(self.mode_combo)
        
        toolbar.addSeparator()
        
        # Theme toggle
        self.theme_button = QPushButton("🌙 Theme")
        self.theme_button.setStyleSheet("""
            QPushButton {
                background-color: #3c3c3c;
                color: #ffffff;
                border: 1px solid #555;
                border-radius: 4px;
                padding: 6px 12px;
                font-size: 12px;
                font-weight: 500;
                min-width: 80px;
            }
            QPushButton:hover {
                background-color: #4a4a4a;
                border: 1px solid #666;
            }
        """)
        toolbar.addWidget(self.theme_button)
        
        toolbar.addSeparator()
        
        # Panic save button (highlighted)
        self.save_button = QPushButton("💾 Save")
        self.save_button.setStyleSheet("""
            QPushButton {
                background-color: #d32f2f;
                color: white;
                border: 1px solid #b71c1c;
                border-radius: 4px;
                padding: 6px 16px;
                font-size: 12px;
                font-weight: bold;
                min-width: 90px;
            }
            QPushButton:hover {
                background-color: #e53935;
                border: 1px solid #c62828;
            }
            QPushButton:pressed {
                background-color: #b71c1c;
            }
        """)
        toolbar.addWidget(self.save_button)
        
        toolbar.addSeparator()
        
        # Settings button
        self.settings_button = QPushButton("⚙️ Settings")
        self.settings_button.setStyleSheet("""
            QPushButton {
                background-color: #3c3c3c;
                color: #ffffff;
                border: 1px solid #555;
                border-radius: 4px;
                padding: 6px 12px;
                font-size: 12px;
                font-weight: 500;
                min-width: 90px;
            }
            QPushButton:hover {
                background-color: #4a4a4a;
                border: 1px solid #666;
            }
        """)
        toolbar.addWidget(self.settings_button)
        
        # Add stretch to push everything to the left
        toolbar.addWidget(QLabel(""))
        
        return toolbar
    
    def _setup_components(self) -> None:
        """Set up core components (timers, engines, etc.)."""
        # Inactivity timer
        timeout = self.config.get("inactivity_timeout", 5.0)
        self.inactivity_timer = InactivityTimer(timeout_seconds=timeout)
        
        # Deletion engine
        deletion_mode = self._get_deletion_mode()
        deletion_speed = self.config.get("deletion_speed", 0.05)
        self.deletion_engine = DeletionEngine(
            self.text_edit,
            mode=deletion_mode,
            deletion_speed=deletion_speed
        )
        
        # Session manager
        auto_save_interval = self.config.get("auto_save_interval", 30)
        self.session_manager = SessionManager(auto_save_interval=auto_save_interval)
        self.session_manager.start_session()
    
    def _connect_signals(self) -> None:
        """Connect all signals and slots."""
        # Text editing
        self.text_edit.textChanged.connect(self._on_text_changed)
        
        # Inactivity timer
        self.inactivity_timer.timeout.connect(self._on_inactivity_timeout)
        self.inactivity_timer.tick.connect(self._on_timer_tick)
        self.inactivity_timer.warning.connect(self._on_warning)
        
        # Deletion engine
        self.deletion_engine.deletion_started.connect(self._on_deletion_started)
        self.deletion_engine.deletion_stopped.connect(self._on_deletion_stopped)
        
        # Session manager
        self.session_manager.stats_updated.connect(self._on_stats_updated)
        self.session_manager.streak_updated.connect(self._on_streak_updated)
        self.session_manager.auto_save_timer.timeout.connect(self._on_auto_save_trigger)
        
        # Toolbar controls
        self.timeout_slider.valueChanged.connect(self._on_timeout_changed)
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        self.theme_button.clicked.connect(self._cycle_theme)
        self.save_button.clicked.connect(self.save_requested.emit)
        self.settings_button.clicked.connect(self.settings_requested.emit)
    
    def _on_text_changed(self) -> None:
        """Handle text change event."""
        # Reset inactivity timer
        self.inactivity_timer.reset()
        
        # If deletion was in progress, stop it and count as "deletion avoided"
        if self.deletion_engine.is_deleting:
            self.deletion_engine.stop_deletion()
            self.session_manager.on_deletion_avoided()
            
            # Show motivation if enabled
            if self.config.get("motivation_mode", True):
                self._show_motivation()
        
        # Start timer if not already running
        if not self.inactivity_timer.is_running():
            self.inactivity_timer.start()
        
        # Update session statistics
        text = self.text_edit.toPlainText()
        self.session_manager.on_keystroke(text)
        
        # Emit signal
        self.text_changed.emit(text)
    
    def _on_inactivity_timeout(self) -> None:
        """Handle inactivity timeout - start deletion."""
        if not self.deletion_engine.is_deleting:
            self.deletion_engine.start_deletion()
    
    def _on_timer_tick(self, remaining: float) -> None:
        """Update status bar with remaining time."""
        if remaining > 0:
            self.status_label.setText(f"⏱️ Time until deletion: {remaining:.1f}s")
        else:
            self.status_label.setText("🔥 Deleting...")
    
    def _on_warning(self) -> None:
        """Show visual warning before deletion starts."""
        if self.config.get("visual_warning", True):
            # Flash the status bar or change color
            self.status_label.setStyleSheet("QLabel { color: #ff6b6b; font-weight: bold; }")
            
            # Reset style after 1 second
            QTimer.singleShot(1000, lambda: self.status_label.setStyleSheet(""))
    
    def _on_deletion_started(self) -> None:
        """Handle deletion started event."""
        self.status_label.setText("🔥 Deleting... Type to stop!")
        
        # Play sound if enabled
        if self.config.get("sound_enabled", True):
            # Could add QSound here for audio feedback
            pass
    
    def _on_deletion_stopped(self) -> None:
        """Handle deletion stopped event."""
        self.status_label.setText("✅ Deletion stopped - keep typing!")
    
    def _on_stats_updated(self, stats: dict) -> None:
        """Update statistics display."""
        words = stats.get("words_written", 0)
        time_active = int(stats.get("active_time", 0))
        wpm = stats.get("words_per_minute", 0)
        
        self.stats_label.setText(f"Words: {words} | Time: {time_active}s | WPM: {wpm}")
    
    def _on_streak_updated(self, streak: float) -> None:
        """Update streak display."""
        self.streak_label.setText(f"Streak: {int(streak)}s")
    
    def _on_timeout_changed(self, value: int) -> None:
        """Handle timeout slider change."""
        self.timeout_label.setText(f"{value}s ")
        self.inactivity_timer.set_timeout(float(value))
        self.config.set("inactivity_timeout", float(value))
    
    def _on_mode_changed(self, index: int) -> None:
        """Handle deletion mode change."""
        modes = [DeletionMode.CHARACTER, DeletionMode.WORD, DeletionMode.LINE, DeletionMode.FADE]
        mode = modes[index]
        self.deletion_engine.set_mode(mode)
        
        mode_names = ["character", "word", "line", "fade"]
        self.config.set("deletion_mode", mode_names[index])
    
    def _get_deletion_mode(self) -> DeletionMode:
        """Get DeletionMode enum from config string."""
        mode_str = self.config.get("deletion_mode", "character")
        mode_map = {
            "character": DeletionMode.CHARACTER,
            "word": DeletionMode.WORD,
            "line": DeletionMode.LINE,
            "fade": DeletionMode.FADE
        }
        return mode_map.get(mode_str, DeletionMode.CHARACTER)
    
    def _cycle_theme(self) -> None:
        """Cycle through available themes."""
        themes = ["dark", "light", "focus"]
        current = self.config.get("theme", "dark")
        
        current_index = themes.index(current) if current in themes else 0
        next_index = (current_index + 1) % len(themes)
        next_theme = themes[next_index]
        
        self.config.set("theme", next_theme)
        self._apply_theme()
    
    def _apply_theme(self) -> None:
        """Apply the selected theme."""
        theme = self.config.get("theme", "dark")
        
        if theme == "dark":
            self._apply_dark_theme()
        elif theme == "light":
            self._apply_light_theme()
        elif theme == "focus":
            self._apply_focus_theme()
    
    def _apply_dark_theme(self) -> None:
        """Apply dark theme."""
        self.text_edit.setStyleSheet("""
            QTextEdit {
                background-color: #1e1e1e;
                color: #d4d4d4;
                border: none;
                padding: 20px;
                font-size: 16pt;
                selection-background-color: #264f78;
            }
        """)
        self.setStyleSheet("background-color: #1e1e1e; color: #d4d4d4;")
        self.theme_button.setText("🌙 Dark")
        self._update_toolbar_theme("#2d2d30", "#3c3c3c", "#555", "#cccccc")
    
    def _apply_light_theme(self) -> None:
        """Apply light theme."""
        self.text_edit.setStyleSheet("""
            QTextEdit {
                background-color: #ffffff;
                color: #000000;
                border: none;
                padding: 20px;
                font-size: 16pt;
                selection-background-color: #add6ff;
            }
        """)
        self.setStyleSheet("background-color: #f5f5f5; color: #000000;")
        self.theme_button.setText("☀️ Light")
        self._update_toolbar_theme("#f3f3f3", "#e0e0e0", "#c0c0c0", "#333333")
    
    def _apply_focus_theme(self) -> None:
        """Apply focus theme (minimal distractions)."""
        self.text_edit.setStyleSheet("""
            QTextEdit {
                background-color: #2b2b2b;
                color: #a9b7c6;
                border: none;
                padding: 40px;
                font-size: 18pt;
                selection-background-color: #214283;
            }
        """)
        self.setStyleSheet("background-color: #2b2b2b; color: #a9b7c6;")
        self.theme_button.setText("🎯 Focus")
        self._update_toolbar_theme("#1e1e1e", "#2d2d30", "#444", "#a9b7c6")
    
    def _update_toolbar_theme(self, toolbar_bg: str, button_bg: str, 
                              border_color: str, text_color: str) -> None:
        """Update toolbar styling based on theme."""
        self.toolbar.setStyleSheet(f"""
            QToolBar {{
                background: {toolbar_bg};
                border: none;
                padding: 8px;
                spacing: 12px;
            }}
            QToolBar::separator {{
                background: {border_color};
                width: 1px;
                margin: 4px 8px;
            }}
            QLabel {{
                color: {text_color};
                font-size: 12px;
                font-weight: 500;
                padding: 0 4px;
            }}
            QPushButton {{
                background-color: {button_bg};
                color: {text_color};
                border: 1px solid {border_color};
                border-radius: 4px;
                padding: 6px 12px;
                font-size: 12px;
                font-weight: 500;
                min-width: 80px;
            }}
            QPushButton:hover {{
                background-color: {border_color};
                border: 1px solid {text_color};
            }}
            QPushButton:pressed {{
                background-color: {toolbar_bg};
            }}
            QComboBox {{
                background-color: {button_bg};
                color: {text_color};
                border: 1px solid {border_color};
                border-radius: 4px;
                padding: 6px 12px;
                font-size: 12px;
                min-width: 100px;
            }}
            QComboBox:hover {{
                border: 1px solid {text_color};
            }}
            QComboBox::drop-down {{
                border: none;
                width: 20px;
            }}
            QComboBox::down-arrow {{
                image: none;
                border-left: 4px solid transparent;
                border-right: 4px solid transparent;
                border-top: 5px solid {text_color};
                margin-right: 8px;
            }}
            QSlider::groove:horizontal {{
                background: {border_color};
                height: 4px;
                border-radius: 2px;
            }}
            QSlider::handle:horizontal {{
                background: #007acc;
                border: 1px solid #005a9e;
                width: 14px;
                height: 14px;
                margin: -5px 0;
                border-radius: 7px;
            }}
            QSlider::handle:horizontal:hover {{
                background: #1e8ad6;
            }}
        """)
        
        # Update status bar
        self.status_bar.setStyleSheet(f"""
            QStatusBar {{
                background: {toolbar_bg};
                color: {text_color};
                border-top: 1px solid {border_color};
                padding: 4px 8px;
                font-size: 12px;
            }}
            QLabel {{
                color: {text_color};
                padding: 2px 8px;
                font-size: 12px;
            }}
        """)
        
        # Keep panic save button red
        self.save_button.setStyleSheet("""
            QPushButton {
                background-color: #d32f2f;
                color: white;
                border: 1px solid #b71c1c;
                border-radius: 4px;
                padding: 6px 16px;
                font-size: 12px;
                font-weight: bold;
                min-width: 90px;
            }
            QPushButton:hover {
                background-color: #e53935;
                border: 1px solid #c62828;
            }
            QPushButton:pressed {
                background-color: #b71c1c;
            }
        """)
    
    def _show_motivation(self) -> None:
        """Show a motivational message."""
        message = self.motivation_messages[self.last_motivation_index]
        self.last_motivation_index = (self.last_motivation_index + 1) % len(self.motivation_messages)
        
        self.status_label.setText(f"{message}")
        self.status_label.setStyleSheet("QLabel { color: #4caf50; font-weight: bold; }")
        
        # Reset after 2 seconds
        QTimer.singleShot(2000, lambda: self.status_label.setStyleSheet(""))
    
    def _on_auto_save_trigger(self) -> None:
        """Trigger auto-save (signal will be handled by main window)."""
        # The main window will connect to session_manager.auto_save_timer.timeout
        pass
    
    def get_text(self) -> str:
        """Get current text content."""
        return self.text_edit.toPlainText()
    
    def set_text(self, text: str) -> None:
        """Set text content."""
        self.text_edit.setPlainText(text)
    
    def toggle_fullscreen(self) -> None:
        """Toggle fullscreen/focus mode."""
        self.is_fullscreen = not self.is_fullscreen
        
        if self.is_fullscreen:
            self.toolbar.hide()
            self.status_bar.hide()
        else:
            self.toolbar.show()
            self.status_bar.show()
    
    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Handle keyboard shortcuts."""
        # Let the text edit handle the event first
        super().keyPressEvent(event)
    
    def cleanup(self) -> None:
        """Clean up resources before closing."""
        self.inactivity_timer.stop()
        self.deletion_engine.stop_deletion()
        self.session_manager.end_session()
