"""Main application window and entry point."""
import sys
import os
from PyQt6.QtWidgets import QApplication, QMainWindow, QMessageBox
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QShortcut, QCloseEvent, QIcon, QPixmap, QFont
from app.ui.editor import EditorWidget
from app.ui.settings_panel import SettingsPanel
from app.utils.config import Config
from app.utils.file_handler import FileHandler


class MainWindow(QMainWindow):
    """Main application window."""
    
    def __init__(self):
        """Initialize the main window."""
        super().__init__()
        
        self.config = Config()
        self.file_handler = FileHandler()
        
        self.setWindowTitle("GhostWrite - Write or Vanish")
        self.setMinimumSize(900, 650)
        
        # Set window icon
        icon_path = os.path.join(os.path.dirname(__file__), "logo.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        
        # Create editor widget
        self.editor = EditorWidget(self.config)
        self.setCentralWidget(self.editor)
        
        # Connect signals
        self._connect_signals()
        
        # Set up keyboard shortcuts
        self._setup_shortcuts()
        
        # Apply initial theme
        self._apply_window_theme()
        
        # Show welcome message
        self._show_welcome()
    
    def _connect_signals(self) -> None:
        """Connect signals from editor widget."""
        self.editor.save_requested.connect(self._panic_save)
        self.editor.settings_requested.connect(self._show_settings)
        self.editor.session_manager.auto_save_timer.timeout.connect(self._auto_save)
    
    def _setup_shortcuts(self) -> None:
        """Set up keyboard shortcuts."""
        # Panic save (Ctrl+S)
        save_shortcut = QShortcut(QKeySequence("Ctrl+S"), self)
        save_shortcut.activated.connect(self._panic_save)
        
        # Fullscreen (Ctrl+F)
        fullscreen_shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        fullscreen_shortcut.activated.connect(self._toggle_fullscreen)
        
        # Exit fullscreen (Esc)
        escape_shortcut = QShortcut(QKeySequence("Esc"), self)
        escape_shortcut.activated.connect(self._exit_fullscreen)
        
        # Settings (Ctrl+,)
        settings_shortcut = QShortcut(QKeySequence("Ctrl+,"), self)
        settings_shortcut.activated.connect(self._show_settings)
        
        # Quit (Ctrl+Q)
        quit_shortcut = QShortcut(QKeySequence("Ctrl+Q"), self)
        quit_shortcut.activated.connect(self.close)
    
    def _apply_window_theme(self) -> None:
        """Apply theme to main window."""
        theme = self.config.get("theme", "dark")
        
        if theme == "dark":
            self.setStyleSheet("""
                QMainWindow {
                    background-color: #1e1e1e;
                }
            """)
        elif theme == "light":
            self.setStyleSheet("""
                QMainWindow {
                    background-color: #ffffff;
                }
            """)
        elif theme == "focus":
            self.setStyleSheet("""
                QMainWindow {
                    background-color: #2b2b2b;
                }
            """)
    
    def _show_welcome(self) -> None:
        """Show welcome message on first launch."""
        # Could check if this is first launch
        pass
    
    def _panic_save(self) -> None:
        """Perform immediate panic save."""
        text = self.editor.get_text()
        
        if not text.strip():
            QMessageBox.warning(
                self,
                "Nothing to Save",
                "There is no text to save."
            )
            return
        
        try:
            filepath = self.file_handler.save_text(text)
            
            QMessageBox.information(
                self,
                "Saved!",
                f"Text saved to:\n{filepath}"
            )
            
            # Update status
            self.editor.status_label.setText(f"💾 Saved to {filepath}")
            
        except IOError as e:
            QMessageBox.critical(
                self,
                "Save Error",
                f"Failed to save file:\n{str(e)}"
            )
    
    def _auto_save(self) -> None:
        """Perform automatic background save."""
        text = self.editor.get_text()
        
        if text.strip():
            try:
                filepath = self.file_handler.save_recovery(text)
                # Silent save - no popup
                print(f"Auto-saved to {filepath}")
            except IOError as e:
                print(f"Auto-save failed: {e}")
    
    def _toggle_fullscreen(self) -> None:
        """Toggle fullscreen mode."""
        if self.isFullScreen():
            self.showNormal()
            self.editor.toggle_fullscreen()
        else:
            self.showFullScreen()
            self.editor.toggle_fullscreen()
    
    def _exit_fullscreen(self) -> None:
        """Exit fullscreen mode."""
        if self.isFullScreen():
            self.showNormal()
            self.editor.toggle_fullscreen()
    
    def _show_settings(self) -> None:
        """Show settings dialog."""
        dialog = SettingsPanel(self.config, self)
        
        if dialog.exec():
            # Settings saved, reload editor configuration
            self.editor._apply_theme()
            self._apply_window_theme()
            
            # Update font
            from PyQt6.QtGui import QFont
            self.editor.text_edit.setFont(QFont(
                self.config.get("font_family", "Courier New"),
                self.config.get("font_size", 16)
            ))
            
            # Update timers
            self.editor.inactivity_timer.set_timeout(
                self.config.get("inactivity_timeout", 5.0)
            )
            self.editor.deletion_engine.set_speed(
                self.config.get("deletion_speed", 0.05)
            )
            self.editor.session_manager.set_auto_save_interval(
                self.config.get("auto_save_interval", 30)
            )
    
    def closeEvent(self, event: QCloseEvent) -> None:
        """Handle window close event."""
        # Check if there's unsaved text
        text = self.editor.get_text()
        
        if text.strip():
            reply = QMessageBox.question(
                self,
                "Save Before Closing?",
                "Do you want to save your work before closing?",
                QMessageBox.StandardButton.Save | 
                QMessageBox.StandardButton.Discard | 
                QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save
            )
            
            if reply == QMessageBox.StandardButton.Save:
                try:
                    filepath = self.file_handler.save_text(text)
                    print(f"Saved to {filepath}")
                except IOError as e:
                    QMessageBox.critical(
                        self,
                        "Save Error",
                        f"Failed to save: {str(e)}"
                    )
                    event.ignore()
                    return
            elif reply == QMessageBox.StandardButton.Cancel:
                event.ignore()
                return
        
        # Also save a recovery file
        if text.strip():
            try:
                self.file_handler.save_recovery(text)
            except IOError:
                pass
        
        # Clean up
        self.editor.cleanup()
        
        event.accept()


def main():
    """Main entry point."""
    app = QApplication(sys.argv)
    
    # Set application metadata
    app.setApplicationName("GhostWrite")
    app.setOrganizationName("GhostWrite")
    app.setApplicationVersion("1.0.0")
    
    # Set custom font for the application
    font = QFont("Helvetica Neue", 10)
    app.setFont(font)
    
    # Create and show main window
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
