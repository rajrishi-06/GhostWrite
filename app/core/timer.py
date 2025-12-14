"""Thread-safe inactivity timer for monitoring user typing activity."""
from PyQt6.QtCore import QTimer, QObject, pyqtSignal


class InactivityTimer(QObject):
    """
    Thread-safe timer that tracks user inactivity and triggers events.
    
    Signals:
        timeout: Emitted when inactivity threshold is reached
        tick: Emitted every second with time remaining
        warning: Emitted when visual warning should be shown
    """
    
    timeout = pyqtSignal()
    tick = pyqtSignal(float)  # Remaining time in seconds
    warning = pyqtSignal()
    
    def __init__(self, timeout_seconds: float = 5.0, warning_threshold: float = 2.0):
        """
        Initialize the inactivity timer.
        
        Args:
            timeout_seconds: Seconds of inactivity before timeout
            warning_threshold: Seconds before timeout to emit warning
        """
        super().__init__()
        
        self.timeout_seconds = timeout_seconds
        self.warning_threshold = warning_threshold
        self.elapsed_time = 0.0
        self.warning_shown = False
        
        # Create Qt timer (thread-safe)
        self.timer = QTimer()
        self.timer.setInterval(100)  # Check every 100ms for smooth countdown
        self.timer.timeout.connect(self._on_timer_tick)
        
    def start(self) -> None:
        """Start or restart the timer."""
        self.elapsed_time = 0.0
        self.warning_shown = False
        self.timer.start()
    
    def stop(self) -> None:
        """Stop the timer."""
        self.timer.stop()
        self.elapsed_time = 0.0
        self.warning_shown = False
    
    def reset(self) -> None:
        """Reset the timer to zero (keeps running if already running)."""
        self.elapsed_time = 0.0
        self.warning_shown = False
    
    def set_timeout(self, seconds: float) -> None:
        """
        Change the timeout duration.
        
        Args:
            seconds: New timeout in seconds
        """
        self.timeout_seconds = seconds
        self.reset()
    
    def get_remaining_time(self) -> float:
        """
        Get remaining time until timeout.
        
        Returns:
            Remaining seconds (0 if already timed out)
        """
        remaining = self.timeout_seconds - self.elapsed_time
        return max(0.0, remaining)
    
    def is_running(self) -> bool:
        """
        Check if timer is currently running.
        
        Returns:
            True if running, False otherwise
        """
        return self.timer.isActive()
    
    def _on_timer_tick(self) -> None:
        """Internal handler for timer tick events."""
        self.elapsed_time += 0.1  # 100ms increment
        
        remaining = self.get_remaining_time()
        
        # Emit tick signal with remaining time
        self.tick.emit(remaining)
        
        # Check for warning threshold
        if not self.warning_shown and remaining <= self.warning_threshold and remaining > 0:
            self.warning_shown = True
            self.warning.emit()
        
        # Check for timeout
        if self.elapsed_time >= self.timeout_seconds:
            self.timeout.emit()
            # Timer keeps running for continuous deletion
