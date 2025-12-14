"""Deletion engine with multiple modes for removing text."""
from PyQt6.QtCore import QTimer, QObject, pyqtSignal
from PyQt6.QtWidgets import QTextEdit
from PyQt6.QtGui import QTextCursor
from enum import Enum


class DeletionMode(Enum):
    """Available deletion modes."""
    CHARACTER = "character"
    WORD = "word"
    LINE = "line"
    FADE = "fade"


class DeletionEngine(QObject):
    """
    Manages text deletion with multiple modes and visual effects.
    
    Signals:
        deletion_started: Emitted when deletion begins
        deletion_stopped: Emitted when deletion stops
        text_deleted: Emitted after each deletion with amount deleted
    """
    
    deletion_started = pyqtSignal()
    deletion_stopped = pyqtSignal()
    text_deleted = pyqtSignal(str)  # Deleted text
    
    def __init__(self, text_edit: QTextEdit, mode: DeletionMode = DeletionMode.CHARACTER,
                 deletion_speed: float = 0.05):
        """
        Initialize the deletion engine.
        
        Args:
            text_edit: QTextEdit widget to manage
            mode: Deletion mode to use
            deletion_speed: Seconds between deletions
        """
        super().__init__()
        
        self.text_edit = text_edit
        self.mode = mode
        self.deletion_speed = deletion_speed
        self.is_deleting = False
        self.fade_opacity = 1.0
        
        # Deletion timer (separate from inactivity timer)
        self.deletion_timer = QTimer()
        self.deletion_timer.timeout.connect(self._perform_deletion)
    
    def start_deletion(self) -> None:
        """Start the deletion process."""
        if not self.is_deleting and self.text_edit.toPlainText():
            self.is_deleting = True
            self.fade_opacity = 1.0
            self.deletion_started.emit()
            
            # Start deletion timer
            interval_ms = int(self.deletion_speed * 1000)
            self.deletion_timer.setInterval(interval_ms)
            self.deletion_timer.start()
    
    def stop_deletion(self) -> None:
        """Stop the deletion process."""
        if self.is_deleting:
            self.is_deleting = False
            self.deletion_timer.stop()
            self.fade_opacity = 1.0
            
            # Reset any visual effects
            self._reset_visual_effects()
            self.deletion_stopped.emit()
    
    def set_mode(self, mode: DeletionMode) -> None:
        """
        Change deletion mode.
        
        Args:
            mode: New deletion mode
        """
        self.mode = mode
        if self.is_deleting:
            # Restart with new mode
            self.stop_deletion()
            self.start_deletion()
    
    def set_speed(self, speed: float) -> None:
        """
        Change deletion speed.
        
        Args:
            speed: Seconds between deletions
        """
        self.deletion_speed = speed
        if self.is_deleting:
            interval_ms = int(self.deletion_speed * 1000)
            self.deletion_timer.setInterval(interval_ms)
    
    def _perform_deletion(self) -> None:
        """Internal method to perform one deletion step."""
        text = self.text_edit.toPlainText()
        
        if not text:
            self.stop_deletion()
            return
        
        # Preserve cursor position for undo functionality
        cursor = self.text_edit.textCursor()
        
        deleted_text = ""
        
        if self.mode == DeletionMode.CHARACTER:
            deleted_text = self._delete_character()
        elif self.mode == DeletionMode.WORD:
            deleted_text = self._delete_word()
        elif self.mode == DeletionMode.LINE:
            deleted_text = self._delete_line()
        elif self.mode == DeletionMode.FADE:
            deleted_text = self._delete_with_fade()
        
        if deleted_text:
            self.text_deleted.emit(deleted_text)
    
    def _delete_character(self) -> str:
        """Delete one character from the end."""
        text = self.text_edit.toPlainText()
        
        if text:
            deleted_char = text[-1]
            self.text_edit.setPlainText(text[:-1])
            
            # Move cursor to end
            cursor = self.text_edit.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            self.text_edit.setTextCursor(cursor)
            
            return deleted_char
        return ""
    
    def _delete_word(self) -> str:
        """Delete one word from the end."""
        text = self.text_edit.toPlainText()
        
        if text:
            # Find last word boundary
            text_stripped = text.rstrip()
            
            if not text_stripped:
                # Only whitespace, delete it all
                self.text_edit.setPlainText("")
                return text
            
            # Find last space before last word
            last_space = text_stripped.rfind(' ')
            
            if last_space == -1:
                # Only one word, delete everything
                deleted = text
                self.text_edit.setPlainText("")
                return deleted
            else:
                # Delete from last space to end
                deleted = text[last_space:]
                self.text_edit.setPlainText(text[:last_space])
                
                # Move cursor to end
                cursor = self.text_edit.textCursor()
                cursor.movePosition(QTextCursor.MoveOperation.End)
                self.text_edit.setTextCursor(cursor)
                
                return deleted
        return ""
    
    def _delete_line(self) -> str:
        """Delete one line from the end."""
        text = self.text_edit.toPlainText()
        
        if text:
            lines = text.split('\n')
            
            if lines:
                deleted_line = lines[-1]
                
                if len(lines) > 1:
                    # Keep all but last line
                    new_text = '\n'.join(lines[:-1])
                    self.text_edit.setPlainText(new_text)
                else:
                    # Only one line, delete it
                    self.text_edit.setPlainText("")
                
                # Move cursor to end
                cursor = self.text_edit.textCursor()
                cursor.movePosition(QTextCursor.MoveOperation.End)
                self.text_edit.setTextCursor(cursor)
                
                return deleted_line
        return ""
    
    def _delete_with_fade(self) -> str:
        """Delete with fade effect (visual fade then actual deletion)."""
        # Fade opacity gradually
        self.fade_opacity -= 0.1
        
        if self.fade_opacity <= 0:
            # Opacity reached zero, now delete character
            self.fade_opacity = 1.0
            deleted = self._delete_character()
            self._reset_visual_effects()
            return deleted
        else:
            # Apply fade effect
            self._apply_fade_effect(self.fade_opacity)
            return ""
    
    def _apply_fade_effect(self, opacity: float) -> None:
        """
        Apply visual fade effect to text.
        
        Args:
            opacity: Opacity level (0.0 to 1.0)
        """
        # Use stylesheet to fade text color
        current_style = self.text_edit.styleSheet()
        
        # Calculate color based on opacity (assuming dark theme)
        color_value = int(200 * opacity)  # 200 = light gray, fades to black
        
        # Apply semi-transparent effect via color
        style = f"color: rgb({color_value}, {color_value}, {color_value});"
        
        # Preserve other styles but update color
        if "background-color" in current_style:
            # Extract background color
            bg_start = current_style.find("background-color")
            bg_end = current_style.find(";", bg_start)
            bg_style = current_style[bg_start:bg_end+1]
            style = bg_style + " " + style
        
        self.text_edit.setStyleSheet(style)
    
    def _reset_visual_effects(self) -> None:
        """Reset any visual effects applied during fade mode."""
        # This will be overridden by the theme manager
        # For now, just reset to default
        pass
