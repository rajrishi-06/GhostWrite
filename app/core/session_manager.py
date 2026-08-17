"""Session statistics and autosave scheduling.

What "accurate" means here
--------------------------
The pre-1.0 stats were derived from the current buffer contents, which made
them lie in ways that mattered:

* ``words_written`` was ``len(buffer.split())``, so it went *down* when
  decay ate a paragraph. You could write 400 words, lose 300, and be told
  you had written 100.
* ``characters_typed`` was ``len(buffer)`` - same problem.
* "Deletions avoided" was incremented by the engine's own edits, so it
  climbed while the writer sat perfectly still.

This version separates what the writer *did* (monotonic: characters typed,
words produced, runs survived) from what is *left* (current word count), and
counts the difference as loss - which is the number this app exists to make
you feel.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional

from PyQt6.QtCore import QElapsedTimer, QObject, QTimer, pyqtSignal

from app.utils.history import HistoryStore, SessionRecord

#: A pause longer than this stops counting toward active time and streaks.
IDLE_CUTOFF = 4.0

#: How often active-time bookkeeping runs, in milliseconds.
_HEARTBEAT_MS = 500


@dataclass(frozen=True)
class GoalSummary:
    """How a session's goal ended, recorded alongside its statistics."""

    kind: str = "none"
    target: int = 0
    met: bool = False


@dataclass
class SessionStats:
    """A snapshot of one writing session."""

    words: int = 0
    peak_words: int = 0
    words_lost: int = 0
    characters_typed: int = 0
    characters_lost: int = 0
    active_time: float = 0.0
    session_duration: float = 0.0
    current_streak: float = 0.0
    longest_streak: float = 0.0
    best_streak: float = 0.0
    runs_survived: int = 0
    runs_lost: int = 0
    wpm: float = 0.0

    def as_dict(self) -> Dict[str, Any]:
        """Return the stats as a plain dictionary for signals and tests."""
        return {
            "words": self.words,
            "words_written": self.words,  # legacy key
            "peak_words": self.peak_words,
            "words_lost": self.words_lost,
            "characters_typed": self.characters_typed,
            "characters_lost": self.characters_lost,
            "active_time": self.active_time,
            "session_duration": self.session_duration,
            "current_streak": self.current_streak,
            "longest_streak": self.longest_streak,
            "best_streak": self.best_streak,
            "runs_survived": self.runs_survived,
            "deletions_avoided": self.runs_survived,  # legacy key
            "runs_lost": self.runs_lost,
            "words_per_minute": self.wpm,
            "wpm": self.wpm,
        }


class SessionManager(QObject):
    """Tracks a writing session's statistics and drives autosave.

    Signals:
        stats_updated: Emitted with a stats dictionary whenever they change.
        streak_updated: Emitted with the current streak in seconds.
        autosave_due: Emitted when it is time to write a recovery snapshot.
    """

    stats_updated = pyqtSignal(dict)
    streak_updated = pyqtSignal(float)
    autosave_due = pyqtSignal()

    def __init__(self, auto_save_interval: int = 30, history: Optional[HistoryStore] = None):
        """
        Args:
            auto_save_interval: Seconds between recovery snapshots.
            history: Store used for lifetime records; created if omitted.
        """
        super().__init__()

        self.history = history if history is not None else HistoryStore()
        self.stats = SessionStats(best_streak=self.history.best_streak)

        self._started_at = datetime.now()
        self._session_clock = QElapsedTimer()
        self._since_keystroke = QElapsedTimer()
        self._streak_clock = QElapsedTimer()
        self._previous_length = 0
        self._active = False

        self.auto_save_interval = max(5, int(auto_save_interval))
        self.auto_save_timer = QTimer(self)
        self.auto_save_timer.setInterval(self.auto_save_interval * 1000)
        self.auto_save_timer.timeout.connect(self.autosave_due.emit)

        self._heartbeat = QTimer(self)
        self._heartbeat.setInterval(_HEARTBEAT_MS)
        self._heartbeat.timeout.connect(self._on_heartbeat)

    # ------------------------------------------------------------ lifecycle
    def start_session(self, initial_text: str = "") -> None:
        """Begin a new session, resetting all per-session counters.

        Args:
            initial_text: Text already in the editor (e.g. restored work),
                which counts toward the word total but not toward typing.
        """
        self.stats = SessionStats(best_streak=self.history.best_streak)
        self._started_at = datetime.now()
        self._session_clock.restart()
        self._since_keystroke.restart()
        self._streak_clock.invalidate()
        self._previous_length = len(initial_text)
        self._active = True

        self.stats.words = _count_words(initial_text)
        self.stats.peak_words = self.stats.words

        self.auto_save_timer.start()
        self._heartbeat.start()
        self._emit()

    def end_session(self, goal: Optional["GoalSummary"] = None) -> Optional[SessionRecord]:
        """Finish the session, persist it, and return the stored record.

        Args:
            goal: Optional goal details to store alongside the session.

        Returns:
            The record written to history, or ``None`` if nothing was typed
            (an app that is opened and closed should not pad the streak).
        """
        if not self._active:
            return None

        self._active = False
        self._close_streak()
        self.auto_save_timer.stop()
        self._heartbeat.stop()
        self._refresh_derived()

        if self.stats.characters_typed == 0:
            return None

        record = SessionRecord(
            started_at=self._started_at.isoformat(timespec="seconds"),
            ended_at=datetime.now().isoformat(timespec="seconds"),
            duration=round(self.stats.session_duration, 1),
            active_time=round(self.stats.active_time, 1),
            words=self.stats.words,
            words_lost=self.stats.words_lost,
            characters_typed=self.stats.characters_typed,
            wpm=self.stats.wpm,
            longest_streak=round(self.stats.longest_streak, 1),
            runs_survived=self.stats.runs_survived,
        )

        if goal is not None:
            record.goal_kind = goal.kind
            record.goal_target = goal.target
            record.goal_met = goal.met

        self.history.add(record)
        return record

    # ------------------------------------------------------------- tracking
    def on_typed(self, text: str) -> None:
        """Record real typing by the writer.

        Args:
            text: Full editor contents after the edit.
        """
        length = len(text)
        added = max(0, length - self._previous_length)
        self._previous_length = length

        gap = self._since_keystroke.elapsed() / 1000.0 if self._since_keystroke.isValid() else 0.0
        self._since_keystroke.restart()

        if gap > IDLE_CUTOFF:
            self._close_streak()

        if not self._streak_clock.isValid():
            self._streak_clock.restart()

        self.stats.characters_typed += added
        self.stats.words = _count_words(text)
        self.stats.peak_words = max(self.stats.peak_words, self.stats.words)

        self._refresh_derived()
        self._emit()
        self.streak_updated.emit(self.stats.current_streak)

    def on_decayed(self, text: str, removed: str) -> None:
        """Record text destroyed by decay.

        Args:
            text: Full editor contents after the removal.
            removed: The fragment that was eaten.
        """
        self._previous_length = len(text)
        self.stats.characters_lost += len(removed)
        self.stats.words = _count_words(text)
        self.stats.words_lost = max(0, self.stats.peak_words - self.stats.words)
        self._refresh_derived()
        self._emit()

    def on_run_survived(self) -> None:
        """Record that the writer typed their way out of an active decay run."""
        self.stats.runs_survived += 1
        self._emit()

    def on_run_lost(self) -> None:
        """Record that a decay run emptied the document."""
        self.stats.runs_lost += 1
        self._emit()

    def on_text_replaced(self, text: str) -> None:
        """Resync counters after a programmatic replacement (load/restore)."""
        self._previous_length = len(text)
        self.stats.words = _count_words(text)
        self.stats.peak_words = max(self.stats.peak_words, self.stats.words)
        self._refresh_derived()
        self._emit()

    # ------------------------------------------------------------- readings
    def get_statistics(self) -> Dict[str, Any]:
        """Return the current statistics as a dictionary."""
        self._refresh_derived()
        return self.stats.as_dict()

    def _refresh_derived(self) -> None:
        """Recompute values that depend on the clock."""
        if self._session_clock.isValid():
            self.stats.session_duration = self._session_clock.elapsed() / 1000.0

        if self._streak_clock.isValid():
            self.stats.current_streak = self._streak_clock.elapsed() / 1000.0
        else:
            self.stats.current_streak = 0.0

        self.stats.longest_streak = max(self.stats.longest_streak, self.stats.current_streak)
        self.stats.best_streak = max(self.stats.best_streak, self.stats.longest_streak)

        minutes = self.stats.active_time / 60.0
        self.stats.wpm = round(self.stats.words / minutes, 1) if minutes >= 0.05 else 0.0

    def _close_streak(self) -> None:
        """End the current streak, keeping it if it is a personal best."""
        if self._streak_clock.isValid():
            streak = self._streak_clock.elapsed() / 1000.0
            self.stats.longest_streak = max(self.stats.longest_streak, streak)
            self.stats.best_streak = max(self.stats.best_streak, self.stats.longest_streak)
        self._streak_clock.invalidate()
        self.stats.current_streak = 0.0

    def _on_heartbeat(self) -> None:
        """Accrue active time and expire stale streaks."""
        gap = self._since_keystroke.elapsed() / 1000.0 if self._since_keystroke.isValid() else 999.0

        if gap <= IDLE_CUTOFF:
            self.stats.active_time += _HEARTBEAT_MS / 1000.0
        elif self._streak_clock.isValid():
            self._close_streak()
            self.streak_updated.emit(0.0)

        self._refresh_derived()
        self._emit()

    def _emit(self) -> None:
        self.stats_updated.emit(self.stats.as_dict())

    # -------------------------------------------------------------- config
    def set_auto_save_interval(self, seconds: int) -> None:
        """Change the interval between recovery snapshots."""
        self.auto_save_interval = max(5, int(seconds))
        self.auto_save_timer.setInterval(self.auto_save_interval * 1000)


def _count_words(text: str) -> int:
    """Count whitespace-separated words."""
    return len(text.split()) if text and text.strip() else 0
