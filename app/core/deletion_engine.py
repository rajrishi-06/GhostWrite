"""The part that actually eats your words.

Design notes
------------
The pre-1.0 engine called ``QTextEdit.setPlainText()`` once per deletion
step. That had three fatal consequences:

1. It rewrote the whole document every 50 ms - O(n) per keystroke-sized
   edit, and it wiped the undo stack, scroll position and selection.
2. ``setPlainText`` emits ``textChanged``, which the editor treated as
   *the user typing*. Deletion therefore cancelled itself after a single
   step and awarded a bogus "deletion avoided" point.
3. Fade mode replaced the widget's entire stylesheet, permanently
   destroying the theme's padding, font size and selection colours.

This engine edits through a :class:`QTextCursor` (so only the removed span
is touched), announces programmatic edits via :attr:`is_applying` so the
editor can tell them apart from real typing, and renders fades with
character formats that leave the stylesheet alone.
"""

from __future__ import annotations

import re
from enum import Enum

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import QTextEdit

#: The trailing word plus the whitespace on either side of it. Matching the
#: *leading* whitespace too is what makes word mode feel like holding down
#: Ctrl+Backspace; without it every step left a dangling space behind and
#: the caret sat one column adrift of the text.
_WORD_TAIL = re.compile(r"\s*\S+\s*$", re.UNICODE)

#: How many trailing characters glow as decay approaches.
EMBER_WINDOW = 28

#: Deletion steps before the speed multiplier reaches its maximum.
_ACCEL_STEPS = 40
_ACCEL_MAX = 3.0

#: QTextCursor.selectedText() encodes line breaks as U+2029, not "\n".
_PARAGRAPH_SEPARATOR = " "


class DeletionMode(Enum):
    """How text is removed once decay begins."""

    CHARACTER = "character"
    WORD = "word"
    LINE = "line"
    FADE = "fade"

    @property
    def label(self) -> str:
        """Human-readable name for menus."""
        return {
            DeletionMode.CHARACTER: "Character",
            DeletionMode.WORD: "Word",
            DeletionMode.LINE: "Line",
            DeletionMode.FADE: "Fade",
        }[self]

    @property
    def description(self) -> str:
        """One-line explanation shown in settings."""
        return {
            DeletionMode.CHARACTER: "Letters vanish one at a time - a slow, tense unravelling.",
            DeletionMode.WORD: "Whole words go at once. Fast to lose, slow enough to chase.",
            DeletionMode.LINE: "Entire lines go at once. Brutal.",
            DeletionMode.FADE: "Text dims to nothing before it is removed. The gentlest mode.",
        }[self]

    @classmethod
    def from_string(cls, value: str) -> DeletionMode:
        """Parse a config string, falling back to word mode."""
        try:
            return cls(str(value).lower())
        except ValueError:
            return cls.WORD


class DeletionEngine(QObject):
    """Removes text from a :class:`QTextEdit` while the writer is idle.

    Signals:
        deletion_started: Emitted when a decay run begins.
        deletion_stopped: Emitted when a run ends (rescued or exhausted).
        text_deleted: Emitted with each removed fragment.
        exhausted: Emitted when the document has been emptied.
    """

    deletion_started = pyqtSignal()
    deletion_stopped = pyqtSignal()
    text_deleted = pyqtSignal(str)
    exhausted = pyqtSignal()

    def __init__(
        self,
        text_edit: QTextEdit,
        mode: DeletionMode = DeletionMode.WORD,
        deletion_speed: float = 0.06,
        accelerate: bool = True,
    ):
        """
        Args:
            text_edit: Widget whose document is managed.
            mode: Initial deletion mode.
            deletion_speed: Seconds between deletion steps.
            accelerate: Whether decay speeds up the longer it runs.
        """
        super().__init__()

        self.text_edit = text_edit
        self.mode = mode
        self.deletion_speed = max(0.01, float(deletion_speed))
        self.accelerate = accelerate

        self.is_deleting = False
        #: True while the engine is editing the document itself. The editor
        #: checks this to avoid mistaking decay for typing.
        self.is_applying = False

        self._steps = 0
        self._fade_step = 0
        self._fade_span = 0
        self._ember_span = 0
        self._background = QColor("#1a1a1f")
        self._foreground = QColor("#e8e6e3")
        self._danger = QColor("#e5484d")

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._perform_deletion)

    # -------------------------------------------------------------- theming
    def set_palette(self, foreground: str, background: str, danger: str) -> None:
        """Tell the engine which colours to fade between.

        Args:
            foreground: Normal text colour.
            background: Editor background, the fade destination.
            danger: Colour used for the ember preview.
        """
        self._foreground = QColor(foreground)
        self._background = QColor(background)
        self._danger = QColor(danger)

    # -------------------------------------------------------------- control
    def start_deletion(self) -> None:
        """Begin eating text, if there is any."""
        if self.is_deleting or not self.text_edit.toPlainText():
            return

        self.is_deleting = True
        self._steps = 0
        self._fade_step = 0
        self._fade_span = 0
        self.clear_ember()
        self.deletion_started.emit()

        self._timer.setInterval(self._interval_ms())
        self._timer.start()

    def stop_deletion(self) -> None:
        """Stop eating text and undo any in-progress fade."""
        if not self.is_deleting:
            return

        self.is_deleting = False
        self._timer.stop()
        self._fade_step = 0
        self._fade_span = 0
        self.clear_formatting()
        self.deletion_stopped.emit()

    def set_mode(self, mode: DeletionMode) -> None:
        """Switch deletion mode, restarting a run in progress."""
        if mode is self.mode:
            return
        self.mode = mode
        if self.is_deleting:
            self.clear_formatting()
            self._fade_step = 0
            self._fade_span = 0

    def set_speed(self, speed: float) -> None:
        """Change seconds between deletion steps."""
        self.deletion_speed = max(0.01, float(speed))
        if self.is_deleting:
            self._timer.setInterval(self._interval_ms())

    def set_acceleration(self, enabled: bool) -> None:
        """Enable or disable decay speeding up over time."""
        self.accelerate = bool(enabled)

    def _interval_ms(self) -> int:
        """Current step interval, including any acceleration."""
        if not self.accelerate:
            return max(10, int(self.deletion_speed * 1000))
        ramp = min(1.0, self._steps / _ACCEL_STEPS)
        multiplier = 1.0 + ramp * (_ACCEL_MAX - 1.0)
        return max(10, int(self.deletion_speed * 1000 / multiplier))

    # ------------------------------------------------------------ ember hint
    def show_ember(self, intensity: float) -> None:
        """Tint the trailing text toward the danger colour.

        This is the app's most useful piece of feedback: it shows *which*
        words are about to be eaten, not just that something bad is coming.

        Args:
            intensity: 0.0 (no tint) to 1.0 (full danger colour).
        """
        if self.is_deleting:
            return

        intensity = max(0.0, min(1.0, intensity))
        if intensity <= 0.01:
            self.clear_ember()
            return

        document = self.text_edit.document()
        length = document.characterCount() - 1
        if length <= 0:
            return

        span = min(EMBER_WINDOW, length)
        colour = _blend(self._foreground, self._danger, intensity)

        fmt = QTextCharFormat()
        fmt.setForeground(colour)
        self._apply_format(length - span, span, fmt)
        self._ember_span = span

    def clear_ember(self) -> None:
        """Remove the ember tint."""
        if self._ember_span:
            self.clear_formatting()
            self._ember_span = 0

    def clear_formatting(self) -> None:
        """Reset character colours across the whole document."""
        document = self.text_edit.document()
        length = document.characterCount() - 1
        if length <= 0:
            self._ember_span = 0
            return

        fmt = QTextCharFormat()
        fmt.setForeground(self._foreground)
        self._apply_format(0, length, fmt)
        self._ember_span = 0

    def _apply_format(self, position: int, length: int, fmt: QTextCharFormat) -> None:
        """Apply ``fmt`` to a span without disturbing the user's cursor."""
        if length <= 0:
            return

        self.is_applying = True
        try:
            cursor = QTextCursor(self.text_edit.document())
            cursor.setPosition(max(0, position))
            cursor.setPosition(
                min(position + length, self.text_edit.document().characterCount() - 1),
                QTextCursor.MoveMode.KeepAnchor,
            )
            cursor.mergeCharFormat(fmt)
        finally:
            self.is_applying = False

    # ------------------------------------------------------------- deleting
    def _perform_deletion(self) -> None:
        """Run one deletion step."""
        if not self.text_edit.toPlainText():
            self._finish_exhausted()
            return

        self.is_applying = True
        try:
            if self.mode is DeletionMode.FADE:
                deleted = self._step_fade()
            else:
                deleted = self._delete_tail(self._tail_length())
        finally:
            self.is_applying = False

        self._steps += 1
        if self.accelerate:
            self._timer.setInterval(self._interval_ms())

        if deleted:
            self.text_deleted.emit(deleted)

        if not self.text_edit.toPlainText():
            self._finish_exhausted()

    def _finish_exhausted(self) -> None:
        """End a run because nothing is left to delete."""
        was_deleting = self.is_deleting
        self.is_deleting = False
        self._timer.stop()
        self._fade_step = 0
        self._fade_span = 0
        if was_deleting:
            self.exhausted.emit()
            self.deletion_stopped.emit()

    def _tail_length(self) -> int:
        """How many characters this step should remove."""
        text = self.text_edit.toPlainText()
        if not text:
            return 0

        if self.mode is DeletionMode.CHARACTER:
            return 1

        if self.mode is DeletionMode.WORD:
            match = _WORD_TAIL.search(text)
            if match:
                return len(match.group(0))
            return len(text) - len(text.rstrip()) or len(text)

        if self.mode is DeletionMode.LINE:
            index = text.rstrip("\n").rfind("\n")
            return len(text) if index == -1 else len(text) - index

        return 1

    def _delete_tail(self, count: int) -> str:
        """Remove ``count`` characters from the end of the document.

        Returns:
            The removed text.
        """
        if count <= 0:
            return ""

        document = self.text_edit.document()
        end = document.characterCount() - 1
        start = max(0, end - count)

        cursor = QTextCursor(document)
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        removed = cursor.selectedText().replace(_PARAGRAPH_SEPARATOR, "\n")

        cursor.beginEditBlock()
        cursor.removeSelectedText()
        cursor.endEditBlock()

        self._follow_cursor()
        return removed

    def _step_fade(self) -> str:
        """Dim the tail one shade; remove it once it reaches the background."""
        text = self.text_edit.toPlainText()
        if not text:
            return ""

        if self._fade_span == 0:
            self._fade_span = min(max(1, len(text)), max(EMBER_WINDOW, self._word_span(text)))
            self._fade_step = 0

        self._fade_step += 1
        ratio = min(1.0, self._fade_step / 8.0)

        if ratio >= 1.0:
            span, self._fade_span, self._fade_step = self._fade_span, 0, 0
            return self._delete_tail(span)

        length = self.text_edit.document().characterCount() - 1
        span = min(self._fade_span, length)
        fmt = QTextCharFormat()
        fmt.setForeground(_blend(self._foreground, self._background, ratio))
        self._apply_format(length - span, span, fmt)
        return ""

    @staticmethod
    def _word_span(text: str) -> int:
        """Length of the trailing word, used to size the fade window."""
        match = _WORD_TAIL.search(text)
        return len(match.group(0)) if match else 1

    def _follow_cursor(self) -> None:
        """Keep the caret and viewport pinned to the end of the text."""
        cursor = self.text_edit.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.text_edit.setTextCursor(cursor)
        self.text_edit.ensureCursorVisible()


def _blend(start: QColor, end: QColor, ratio: float) -> QColor:
    """Linearly interpolate between two colours."""
    ratio = max(0.0, min(1.0, ratio))
    return QColor(
        int(start.red() + (end.red() - start.red()) * ratio),
        int(start.green() + (end.green() - start.green()) * ratio),
        int(start.blue() + (end.blue() - start.blue()) * ratio),
    )
