"""Small custom-painted widgets.

Qt's stock widgets cover forms well but say nothing useful about *time
running out*, which is the one thing this app must communicate
continuously. These four fill that gap.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from PyQt6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.ui.theme import Theme


def blend(start: QColor, end: QColor, ratio: float) -> QColor:
    """Linearly interpolate between two colours."""
    ratio = max(0.0, min(1.0, ratio))
    return QColor(
        int(start.red() + (end.red() - start.red()) * ratio),
        int(start.green() + (end.green() - start.green()) * ratio),
        int(start.blue() + (end.blue() - start.blue()) * ratio),
    )


class DecayBar(QWidget):
    """A hairline bar that drains as the inactivity countdown runs out.

    Replaces the old ``"Time until deletion: 3.2s"`` status text. A number
    that changes ten times a second is noise; a bar that fills and shifts
    from green through amber to red is read without looking away from the
    sentence being written.
    """

    HEIGHT = 3

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(self.HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self._progress = 0.0
        self._decaying = False
        self._safe = QColor("#4fbf8b")
        self._warn = QColor("#e8a33d")
        self._danger = QColor("#f0616a")
        self._track = QColor("#26262d")

        self._pulse = 0.0
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(40)
        self._pulse_timer.timeout.connect(self._advance_pulse)

    def apply_theme(self, theme: Theme) -> None:
        """Adopt the current theme's status colours."""
        self._safe = QColor(theme.safe)
        self._warn = QColor(theme.warn)
        self._danger = QColor(theme.danger)
        self._track = QColor(theme.surface_raised)
        self.update()

    def set_progress(self, progress: float) -> None:
        """Set countdown position: 0.0 just typed, 1.0 decay imminent."""
        progress = max(0.0, min(1.0, progress))
        if abs(progress - self._progress) < 0.004 and not self._decaying:
            return
        self._progress = progress
        self.update()

    def set_decaying(self, decaying: bool) -> None:
        """Switch between countdown and the pulsing decay state."""
        if decaying == self._decaying:
            return
        self._decaying = decaying
        if decaying:
            self._pulse = 0.0
            self._pulse_timer.start()
        else:
            self._pulse_timer.stop()
            self._progress = 0.0
        self.update()

    def _advance_pulse(self) -> None:
        self._pulse = (self._pulse + 0.06) % 1.0
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), self._track)

        width = self.width()
        if self._decaying:
            # A wave sweeping left to right: the text is actively burning.
            import math

            alpha = 0.55 + 0.45 * math.sin(self._pulse * 2 * math.pi)
            colour = QColor(self._danger)
            colour.setAlphaF(alpha)
            painter.fillRect(0, 0, width, self.height(), colour)
        elif self._progress > 0.0:
            if self._progress < 0.6:
                colour = blend(self._safe, self._warn, self._progress / 0.6)
            else:
                colour = blend(self._warn, self._danger, (self._progress - 0.6) / 0.4)
            painter.fillRect(0, 0, int(width * self._progress), self.height(), colour)

        painter.end()


class GoalRing(QWidget):
    """A compact ring showing progress toward the session goal."""

    SIZE = 22

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(self.SIZE, self.SIZE)
        self._fraction = 0.0
        self._met = False
        self._accent = QColor("#7c8cf8")
        self._success = QColor("#4fbf8b")
        self._track = QColor("#33333c")

    def apply_theme(self, theme: Theme) -> None:
        """Adopt the current theme's colours."""
        self._accent = QColor(theme.accent)
        self._success = QColor(theme.success)
        self._track = QColor(theme.border)
        self.update()

    def set_progress(self, fraction: float, met: bool = False) -> None:
        """Set completion from 0.0 to 1.0."""
        self._fraction = max(0.0, min(1.0, fraction))
        self._met = met
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        inset = 3.0
        box = QRectF(inset, inset, self.width() - 2 * inset, self.height() - 2 * inset)

        painter.setPen(QPen(self._track, 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawEllipse(box)

        if self._fraction > 0:
            colour = self._success if self._met else self._accent
            painter.setPen(QPen(colour, 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            # Qt angles are in 1/16th degrees, measured counter-clockwise
            # from 3 o'clock; start at 12 and sweep clockwise.
            painter.drawArc(box, 90 * 16, int(-self._fraction * 360 * 16))

        painter.end()


class Sparkline(QWidget):
    """A tiny bar chart of daily word counts for the stats dashboard."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumHeight(64)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._data: list[tuple[date, int]] = []
        self._accent = QColor("#7c8cf8")
        self._track = QColor("#26262d")
        self._text = QColor("#9b9aa5")

    def apply_theme(self, theme: Theme) -> None:
        """Adopt the current theme's colours."""
        self._accent = QColor(theme.accent)
        self._track = QColor(theme.surface_raised)
        self._text = QColor(theme.text_faint)
        self.update()

    def set_data(self, data: Sequence[tuple[date, int]]) -> None:
        """Set ``(day, word_count)`` pairs, oldest first."""
        self._data = list(data)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        font = QFont(painter.font())
        font.setPointSize(8)
        painter.setFont(font)

        if not self._data or not any(value for _, value in self._data):
            painter.setPen(self._text)
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "No words logged in the last two weeks.",
            )
            painter.end()
            return

        label_height = 15
        chart_height = max(1, self.height() - label_height)
        peak = max(value for _, value in self._data) or 1
        slot = self.width() / len(self._data)
        bar_width = max(3.0, slot - 5)

        for index, (day, value) in enumerate(self._data):
            x = index * slot + (slot - bar_width) / 2
            # Empty days keep a 2px stub so the week's shape stays readable.
            height = max(2.0, (value / peak) * (chart_height - 6)) if value else 2.0
            y = chart_height - height

            path = QPainterPath()
            path.addRoundedRect(QRectF(x, y, bar_width, height), 2, 2)
            painter.fillPath(path, self._accent if value else self._track)

            painter.setPen(self._text)
            painter.drawText(
                QRectF(index * slot, chart_height + 1, slot, label_height),
                Qt.AlignmentFlag.AlignCenter,
                "MTWTFSS"[day.weekday()],
            )

        painter.end()


class Toast(QWidget):
    """A brief, non-blocking confirmation that fades in and out.

    The 0.x app used a modal ``QMessageBox`` for every save, which stole
    focus mid-sentence - in an app that deletes text when you stop typing,
    a modal dialog is actively dangerous. Toasts never take focus.
    """

    DURATION_MS = 2600

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.SubWindow)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(0)

        self._label = QLabel("", self)
        self._label.setObjectName("ToastText")
        layout.addWidget(self._label)

        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)

        self._animation = QPropertyAnimation(self._effect, b"opacity", self)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutQuad)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._fade_out)

        self._fading_out = False
        self._animation.finished.connect(self._on_animation_finished)

        self._theme: Theme | None = None
        self.hide()

    def apply_theme(self, theme: Theme) -> None:
        """Adopt the current theme's colours."""
        self._theme = theme
        self._restyle(theme.text)

    def _restyle(self, accent: str) -> None:
        theme = self._theme
        if theme is None:
            return
        self.setStyleSheet(
            f"""
            Toast {{
                background-color: {theme.surface_raised};
                border: 1px solid {theme.border};
                border-radius: 10px;
            }}
            QLabel#ToastText {{
                color: {accent};
                background: transparent;
                font-size: 12px;
                font-weight: 500;
            }}
            """
        )

    def show_message(self, message: str, tone: str = "info") -> None:
        """Display a message.

        Args:
            message: Text to show.
            tone: ``"info"``, ``"success"``, ``"warning"`` or ``"danger"``.
        """
        if self._theme is not None:
            self._restyle(
                {
                    "success": self._theme.success,
                    "warning": self._theme.warn,
                    "danger": self._theme.danger,
                }.get(tone, self._theme.text)
            )

        self._label.setText(message)
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()

        # A new message cancels any dismissal already under way.
        self._fading_out = False
        self._hide_timer.stop()

        self._animation.stop()
        self._animation.setDuration(160)
        self._animation.setStartValue(self._effect.opacity())
        self._animation.setEndValue(1.0)
        self._animation.start()

        self._hide_timer.start(self.DURATION_MS)

    def reposition(self) -> None:
        """Centre the toast near the bottom of its parent."""
        parent = self.parentWidget()
        if parent is None:
            return
        x = (parent.width() - self.width()) // 2
        y = parent.height() - self.height() - 56
        self.move(QPoint(max(8, x), max(8, y)))

    def _fade_out(self) -> None:
        """Start the dismissal fade."""
        self._fading_out = True
        self._animation.stop()
        self._animation.setDuration(320)
        self._animation.setStartValue(self._effect.opacity())
        self._animation.setEndValue(0.0)
        self._animation.start()

    def _on_animation_finished(self) -> None:
        """Hide the widget once a dismissal fade has actually completed.

        The connection is made once, in the constructor. Connecting inside
        ``_fade_out`` meant a toast interrupted mid-fade left its
        connection behind - ``QAbstractAnimation.stop()`` does not emit
        ``finished`` - so the next animation to complete could invoke this
        more than once.
        """
        if self._fading_out and self._effect.opacity() <= 0.01:
            self.hide()
            self._fading_out = False


class MetricTile(QWidget):
    """A large number with a caption, used across the stats dashboard."""

    def __init__(self, label: str, value: str = "0", parent: QWidget | None = None):
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self.value_label = QLabel(value, self)
        self.value_label.setObjectName("MetricValue")

        self.caption_label = QLabel(label.upper(), self)
        self.caption_label.setObjectName("MetricLabel")

        layout.addWidget(self.value_label)
        layout.addWidget(self.caption_label)

    def set_value(self, value: str) -> None:
        """Update the displayed number."""
        self.value_label.setText(value)


class ClickableLabel(QLabel):
    """A label that behaves like a button.

    Used for the header's goal chip. The alternative - reassigning
    ``mousePressEvent`` on a plain QLabel from another module - works, but it
    silently breaks the moment anything else needs that handler.

    Signals:
        clicked: Emitted on a left-button release inside the label.
    """

    clicked = pyqtSignal()

    def __init__(self, text: str = "", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() is Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self.clicked.emit()
        super().mouseReleaseEvent(event)
