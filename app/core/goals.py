"""Session goals - the reason to keep typing.

A timeout alone gives you a threat. A goal gives you a finish line, which
is what actually gets a draft out of someone. Two kinds are supported:

* **Words** - reach a target word count.
* **Minutes** - survive for a target duration.

With ``hardcore`` enabled the piece cannot be saved or copied until the
goal is met, which is the constraint that made this genre of app famous.
There is always an explicit escape hatch (:meth:`abandon`) so the mode is a
commitment device, not a trap.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional

from PyQt6.QtCore import QObject, pyqtSignal


class GoalKind(Enum):
    """What a session is aiming at."""

    NONE = "none"
    WORDS = "words"
    MINUTES = "minutes"

    @classmethod
    def from_string(cls, value: str) -> "GoalKind":
        """Parse a config string, falling back to no goal."""
        try:
            return cls(str(value).lower())
        except ValueError:
            return cls.NONE


class SessionGoal(QObject):
    """Tracks progress toward a session goal.

    Signals:
        progress_changed: ``(fraction, label)`` whenever progress moves.
        reached: Emitted once, the moment the goal is met.
        abandoned: Emitted when the writer gives up on the goal.
    """

    progress_changed = pyqtSignal(float, str)
    reached = pyqtSignal()
    abandoned = pyqtSignal()

    def __init__(self, kind: GoalKind = GoalKind.NONE, target: int = 0, hardcore: bool = False):
        """
        Args:
            kind: Type of goal.
            target: Words or minutes to reach.
            hardcore: Whether saving is locked until the goal is met.
        """
        super().__init__()

        self.kind = kind
        self.target = max(0, int(target))
        self.hardcore = bool(hardcore)
        self._met = False
        self._abandoned = False
        self._fraction = 0.0

    # ------------------------------------------------------------- queries
    @property
    def active(self) -> bool:
        """Whether a goal is set and still being pursued."""
        return self.kind is not GoalKind.NONE and self.target > 0 and not self._abandoned

    @property
    def met(self) -> bool:
        """Whether the goal has been reached."""
        return self._met

    @property
    def fraction(self) -> float:
        """Progress from 0.0 to 1.0."""
        return self._fraction

    @property
    def locked(self) -> bool:
        """Whether hardcore mode is currently withholding the text."""
        return self.active and self.hardcore and not self._met

    def unit(self) -> str:
        """The goal's unit, for display."""
        return {GoalKind.WORDS: "words", GoalKind.MINUTES: "min"}.get(self.kind, "")

    def label(self) -> str:
        """A short progress label such as ``"142 / 500 words"``."""
        if not self.active:
            return "Free write"
        if self._met:
            return f"Goal met - {self.target} {self.unit()}"
        current = int(self._fraction * self.target)
        return f"{current} / {self.target} {self.unit()}"

    # ------------------------------------------------------------- updates
    def update(self, words: int, elapsed_seconds: float) -> None:
        """Recompute progress from the session's current numbers.

        Args:
            words: Words currently in the document.
            elapsed_seconds: Active writing time so far.
        """
        if not self.active:
            return

        if self.kind is GoalKind.WORDS:
            current = float(words)
            total = float(self.target)
        else:
            current = elapsed_seconds / 60.0
            total = float(self.target)

        fraction = min(1.0, current / total) if total > 0 else 0.0
        changed = abs(fraction - self._fraction) > 0.0005
        self._fraction = fraction

        if changed:
            self.progress_changed.emit(fraction, self.label())

        if fraction >= 1.0 and not self._met:
            self._met = True
            self.progress_changed.emit(1.0, self.label())
            self.reached.emit()

    def abandon(self) -> None:
        """Give up on the goal, unlocking the text in hardcore mode."""
        if self._abandoned:
            return
        self._abandoned = True
        self.abandoned.emit()

    def reset(self, kind: Optional[GoalKind] = None, target: Optional[int] = None,
              hardcore: Optional[bool] = None) -> None:
        """Start a fresh goal, optionally changing its terms."""
        if kind is not None:
            self.kind = kind
        if target is not None:
            self.target = max(0, int(target))
        if hardcore is not None:
            self.hardcore = bool(hardcore)

        self._met = False
        self._abandoned = False
        self._fraction = 0.0
        self.progress_changed.emit(0.0, self.label())
