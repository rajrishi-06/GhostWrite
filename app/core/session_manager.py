"""Session management for tracking statistics and auto-saving."""
from PyQt6.QtCore import QTimer, QObject, pyqtSignal
from datetime import datetime, timedelta
from typing import Dict, Any
import json
import os


class SessionManager(QObject):
    """
    Manages writing sessions, statistics, and auto-saving.
    
    Signals:
        stats_updated: Emitted when statistics change
        auto_saved: Emitted after successful auto-save
        streak_updated: Emitted when streak changes
    """
    
    stats_updated = pyqtSignal(dict)
    auto_saved = pyqtSignal(str)  # Filepath
    streak_updated = pyqtSignal(float)  # Current streak in seconds
    
    def __init__(self, auto_save_interval: int = 30):
        """
        Initialize session manager.
        
        Args:
            auto_save_interval: Seconds between auto-saves
        """
        super().__init__()
        
        # Session statistics
        self.words_written = 0
        self.characters_typed = 0
        self.session_start_time = datetime.now()
        self.total_active_time = 0.0  # Seconds
        self.deletions_avoided = 0
        self.current_streak = 0.0  # Current continuous typing streak
        self.best_streak = 0.0  # Best streak ever
        self.last_keystroke_time = datetime.now()
        
        # Auto-save setup
        self.auto_save_interval = auto_save_interval
        self.auto_save_timer = QTimer()
        self.auto_save_timer.setInterval(auto_save_interval * 1000)
        self.auto_save_timer.timeout.connect(self._on_auto_save)
        
        # Active time tracker
        self.active_timer = QTimer()
        self.active_timer.setInterval(1000)  # Update every second
        self.active_timer.timeout.connect(self._update_active_time)
        
        # Load best streak from history
        self._load_history()
    
    def start_session(self) -> None:
        """Start a new writing session."""
        self.session_start_time = datetime.now()
        self.last_keystroke_time = datetime.now()
        self.words_written = 0
        self.characters_typed = 0
        self.total_active_time = 0.0
        self.deletions_avoided = 0
        self.current_streak = 0.0
        
        # Start timers
        self.auto_save_timer.start()
        self.active_timer.start()
        
        self._emit_stats()
    
    def end_session(self) -> None:
        """End the current session and save history."""
        self.auto_save_timer.stop()
        self.active_timer.stop()
        
        # Update best streak if needed
        if self.current_streak > self.best_streak:
            self.best_streak = self.current_streak
        
        self._save_history()
    
    def on_keystroke(self, text_content: str) -> None:
        """
        Handle keystroke event to update statistics.
        
        Args:
            text_content: Current full text content
        """
        now = datetime.now()
        time_since_last = (now - self.last_keystroke_time).total_seconds()
        
        # Update streak
        if time_since_last < 5.0:  # Within 5 seconds = continuous
            self.current_streak += time_since_last
        else:
            # Streak broken, check if it's a new best
            if self.current_streak > self.best_streak:
                self.best_streak = self.current_streak
            self.current_streak = 0.0
        
        self.last_keystroke_time = now
        
        # Update word count
        words = len(text_content.split()) if text_content else 0
        self.words_written = words
        
        # Update character count
        self.characters_typed = len(text_content)
        
        self._emit_stats()
        self.streak_updated.emit(self.current_streak)
    
    def on_deletion_avoided(self) -> None:
        """Called when user resumes typing before deletion completes."""
        self.deletions_avoided += 1
        self._emit_stats()
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        Get current session statistics.
        
        Returns:
            Dictionary of statistics
        """
        elapsed = (datetime.now() - self.session_start_time).total_seconds()
        
        return {
            "words_written": self.words_written,
            "characters_typed": self.characters_typed,
            "session_duration": elapsed,
            "active_time": self.total_active_time,
            "deletions_avoided": self.deletions_avoided,
            "current_streak": self.current_streak,
            "best_streak": self.best_streak,
            "words_per_minute": self._calculate_wpm()
        }
    
    def _calculate_wpm(self) -> float:
        """Calculate words per minute based on active time."""
        if self.total_active_time > 0:
            minutes = self.total_active_time / 60.0
            return round(self.words_written / minutes, 1) if minutes > 0 else 0.0
        return 0.0
    
    def _update_active_time(self) -> None:
        """Update total active writing time."""
        now = datetime.now()
        time_since_last = (now - self.last_keystroke_time).total_seconds()
        
        # Only count as active if keystroke within last 5 seconds
        if time_since_last < 5.0:
            self.total_active_time += 1.0
    
    def _emit_stats(self) -> None:
        """Emit updated statistics signal."""
        self.stats_updated.emit(self.get_statistics())
    
    def _on_auto_save(self) -> None:
        """
        Called by auto-save timer.
        Note: Actual saving is done by the main application which has access to text.
        This just emits a signal.
        """
        # The main window will connect to this and perform the save
        pass
    
    def _load_history(self) -> None:
        """Load session history from file."""
        history_path = "app/assets/sessions/history.json"
        
        if os.path.exists(history_path):
            try:
                with open(history_path, 'r') as f:
                    history = json.load(f)
                    self.best_streak = history.get("best_streak", 0.0)
            except (json.JSONDecodeError, IOError):
                self.best_streak = 0.0
        else:
            self.best_streak = 0.0
    
    def _save_history(self) -> None:
        """Save session history to file."""
        history_path = "app/assets/sessions/history.json"
        
        # Ensure directory exists
        os.makedirs(os.path.dirname(history_path), exist_ok=True)
        
        history = {
            "best_streak": self.best_streak,
            "last_session": self.session_start_time.isoformat(),
            "total_sessions": self._get_session_count() + 1
        }
        
        try:
            with open(history_path, 'w') as f:
                json.dump(history, f, indent=2)
        except IOError as e:
            print(f"Error saving history: {e}")
    
    def _get_session_count(self) -> int:
        """Get total number of sessions from history."""
        history_path = "app/assets/sessions/history.json"
        
        if os.path.exists(history_path):
            try:
                with open(history_path, 'r') as f:
                    history = json.load(f)
                    return history.get("total_sessions", 0)
            except (json.JSONDecodeError, IOError):
                return 0
        return 0
    
    def set_auto_save_interval(self, seconds: int) -> None:
        """
        Change auto-save interval.
        
        Args:
            seconds: New interval in seconds
        """
        self.auto_save_interval = seconds
        self.auto_save_timer.setInterval(seconds * 1000)
