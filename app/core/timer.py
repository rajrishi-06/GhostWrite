"""The countdown that decides when your words start disappearing.

:class:`DecayController` is a small state machine driven by a monotonic
clock. It exists as a separate object from the deletion engine so that the
question *"how close am I to losing my work?"* has exactly one answer, and
so that the UI can render a smooth progress bar without reimplementing the
timing rules.

States::

    IDLE ──type──> SAFE ──timeout-grace──> WARNING ──grace──> DECAYING
      ^              ^                        │                  │
      └──── stop ────┴────────── type ────────┴──────────────────┘

The pre-1.0 timer accumulated ``elapsed += 0.1`` on every tick, which drifts
badly when the event loop is busy (exactly when someone is typing fast) and
re-emitted ``timeout`` ten times a second forever. This one measures real
elapsed time and emits each transition once.
"""

from __future__ import annotations

from enum import Enum

from PyQt6.QtCore import QElapsedTimer, QObject, Qt, QTimer, pyqtSignal

#: UI refresh rate for the countdown, in milliseconds (~33 fps).
TICK_MS = 30


class DecayState(Enum):
    """Where the writer currently stands."""

    IDLE = "idle"
    SAFE = "safe"
    WARNING = "warning"
    DECAYING = "decaying"


class DecayController(QObject):
    """Tracks typing inactivity and reports how close decay is.

    Signals:
        tick: ``(remaining_seconds, progress)`` on every frame while armed.
            ``progress`` runs 0.0 (just typed) to 1.0 (decay begins).
        state_changed: Emitted once per state transition.
        warning: Emitted once when the countdown enters its final seconds.
        expired: Emitted once when inactivity has run out and decay starts.
    """

    tick = pyqtSignal(float, float)
    state_changed = pyqtSignal(object)
    warning = pyqtSignal()
    expired = pyqtSignal()

    def __init__(self, timeout_seconds: float = 5.0, warning_threshold: float = 2.0):
        """
        Args:
            timeout_seconds: Inactivity allowed before decay begins.
            warning_threshold: Seconds before expiry to raise the warning.
        """
        super().__init__()

        self.timeout_seconds = max(0.1, float(timeout_seconds))
        self.warning_threshold = max(0.0, float(warning_threshold))
        self._state = DecayState.IDLE

        self._clock = QElapsedTimer()
        self._ticker = QTimer(self)
        self._ticker.setInterval(TICK_MS)
        self._ticker.setTimerType(Qt.TimerType.PreciseTimer)
        self._ticker.timeout.connect(self._on_tick)

    # ------------------------------------------------------------- state
    @property
    def state(self) -> DecayState:
        """Current state of the countdown."""
        return self._state

    def _set_state(self, state: DecayState) -> None:
        if state is self._state:
            return
        self._state = state
        self.state_changed.emit(state)

    # ------------------------------------------------------------ control
    def start(self) -> None:
        """Arm the countdown from zero."""
        self._clock.restart()
        self._set_state(DecayState.SAFE)
        if not self._ticker.isActive():
            self._ticker.start()
        self.tick.emit(self.timeout_seconds, 0.0)

    def reset(self) -> None:
        """Restart the countdown because the writer typed something."""
        self._clock.restart()
        if self._state is not DecayState.IDLE:
            self._set_state(DecayState.SAFE)
        if not self._ticker.isActive():
            self._ticker.start()

    def stop(self) -> None:
        """Disarm entirely (no text, or the app is closing)."""
        self._ticker.stop()
        self._set_state(DecayState.IDLE)

    def pause(self) -> None:
        """Suspend the countdown without changing state.

        Used while a modal dialog is open: nobody should lose a paragraph
        because they opened Settings.
        """
        self._ticker.stop()

    def resume(self) -> None:
        """Resume after :meth:`pause`, giving a fresh full countdown."""
        if self._state is not DecayState.IDLE:
            self.reset()

    def set_timeout(self, seconds: float) -> None:
        """Change how much inactivity is allowed.

        Args:
            seconds: New timeout; the countdown restarts from zero.
        """
        self.timeout_seconds = max(0.1, float(seconds))
        if self._state is not DecayState.IDLE:
            self.reset()

    def set_warning_threshold(self, seconds: float) -> None:
        """Change how early the warning fires, clamped below the timeout."""
        self.warning_threshold = max(0.0, min(float(seconds), self.timeout_seconds))

    # ------------------------------------------------------------ readings
    def elapsed(self) -> float:
        """Seconds since the last keystroke."""
        if not self._clock.isValid():
            return 0.0
        return self._clock.elapsed() / 1000.0

    def get_remaining_time(self) -> float:
        """Seconds left before decay begins (0.0 once decaying)."""
        return max(0.0, self.timeout_seconds - self.elapsed())

    def progress(self) -> float:
        """Countdown position from 0.0 (safe) to 1.0 (decaying)."""
        if self._state is DecayState.IDLE:
            return 0.0
        return min(1.0, self.elapsed() / self.timeout_seconds)

    def is_running(self) -> bool:
        """Whether the countdown is currently armed."""
        return self._ticker.isActive()

    def is_decaying(self) -> bool:
        """Whether text is actively being eaten."""
        return self._state is DecayState.DECAYING

    # ---------------------------------------------------------------- tick
    def _on_tick(self) -> None:
        """Advance the state machine and report progress to the UI."""
        remaining = self.get_remaining_time()
        self.tick.emit(remaining, self.progress())

        if self._state is DecayState.DECAYING:
            return

        if remaining <= 0.0:
            self._set_state(DecayState.DECAYING)
            self.expired.emit()
        elif remaining <= self.warning_threshold and self._state is DecayState.SAFE:
            self._set_state(DecayState.WARNING)
            self.warning.emit()


#: Backwards-compatible alias for the pre-1.0 class name.
InactivityTimer = DecayController
