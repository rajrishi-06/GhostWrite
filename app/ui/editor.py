"""The writing surface and its surrounding chrome.

Layout, top to bottom::

    ┌──────────────────────────────────────────────┐
    │ Header: brand · goal · controls              │
    ├──────────────────────────────────────────────┤  <- DecayBar (3px)
    │                                              │
    │           centred writing measure            │
    │                                              │
    ├──────────────────────────────────────────────┤
    │ Status: message            words · wpm · run │
    └──────────────────────────────────────────────┘

The header used to be a ``QToolBar`` packed with a slider, a combo box and
four buttons; at the default window size it overflowed into a ``»`` chevron
and the save button was unreachable. It is now a plain frame with a spacer,
so it degrades by eliding rather than hiding controls.
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (QColor, QFont, QFontMetricsF, QKeyEvent, QTextCursor,
                         QTextOption)
from PyQt6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel,
                             QPushButton, QTextEdit, QVBoxLayout, QWidget)

from app.core.deletion_engine import DeletionEngine, DeletionMode
from app.core.goals import GoalKind, SessionGoal
from app.core.session_manager import GoalSummary, SessionManager
from app.core.sound import Cue, SoundPlayer
from app.core.timer import DecayController, DecayState
from app.ui.theme import Theme, get_theme
from app.ui.widgets import DecayBar, GoalRing, Toast, blend
from app.utils.config import Config
from app.utils.history import HistoryStore

#: Shown once the writer survives a decay run.
RESCUE_MESSAGES = (
    "Saved it.",
    "Back from the edge.",
    "Nothing lost. Keep going.",
    "Caught it in time.",
    "That was close.",
)

#: Shown when a run empties the document.
LOSS_MESSAGES = (
    "Gone. Start again.",
    "The page is empty. So begin.",
    "That draft is dust. The next one is better.",
)


class EditorWidget(QWidget):
    """The writing surface, its chrome, and the decay machinery behind it.

    Signals:
        text_changed: Emitted with the full text after any change.
        save_requested: Emitted when the writer asks to save.
        settings_requested: Emitted when settings should open.
        stats_requested: Emitted when the stats dashboard should open.
        goal_requested: Emitted when the session/goal dialog should open.
        notify: ``(message, tone)`` for the window to surface as a toast.
    """

    text_changed = pyqtSignal(str)
    save_requested = pyqtSignal()
    settings_requested = pyqtSignal()
    stats_requested = pyqtSignal()
    goal_requested = pyqtSignal()
    notify = pyqtSignal(str, str)

    def __init__(self, config: Config, history: Optional[HistoryStore] = None):
        """
        Args:
            config: Application configuration.
            history: Shared history store; created if omitted.
        """
        super().__init__()

        self.config = config
        self.history = history if history is not None else HistoryStore()
        self.theme: Theme = get_theme(config.get("theme"))
        self.is_fullscreen = False
        self._rescue_index = 0
        self._loss_index = 0

        self._build_ui()
        self._build_components()
        self._connect_signals()
        self.apply_theme()
        self._sync_controls()

    # =====================================================================
    # construction
    # =====================================================================
    def _build_ui(self) -> None:
        """Assemble the widget tree."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.header = self._build_header()
        layout.addWidget(self.header)

        self.decay_bar = DecayBar(self)
        layout.addWidget(self.decay_bar)

        self.text_edit = self._build_surface()
        layout.addWidget(self.text_edit, stretch=1)

        self.status_bar = self._build_status_bar()
        layout.addWidget(self.status_bar)

        self.toast = Toast(self)

    def _build_header(self) -> QFrame:
        """Build the top chrome."""
        header = QFrame(self)
        header.setObjectName("Header")
        header.setFixedHeight(52)

        row = QHBoxLayout(header)
        row.setContentsMargins(18, 0, 14, 0)
        row.setSpacing(10)

        brand = QLabel("GhostWrite", header)
        brand.setObjectName("BrandMark")
        row.addWidget(brand)

        self.goal_ring = GoalRing(header)
        self.goal_ring.setToolTip("Session goal progress")
        row.addWidget(self.goal_ring)

        self.goal_chip = QLabel("Free write", header)
        self.goal_chip.setObjectName("GoalChip")
        self.goal_chip.setCursor(Qt.CursorShape.PointingHandCursor)
        self.goal_chip.setToolTip("Set a session goal  (Ctrl+G)")
        row.addWidget(self.goal_chip)

        row.addStretch(1)

        self.timeout_label = QLabel("Timeout", header)
        self.timeout_label.setObjectName("StatChip")
        row.addWidget(self.timeout_label)

        self.timeout_combo = QComboBox(header)
        self.timeout_combo.setToolTip("Seconds of stillness before your words start vanishing")
        for seconds in (3, 5, 7, 10, 15, 20, 30, 45, 60):
            self.timeout_combo.addItem(f"{seconds}s", seconds)
        self.timeout_combo.setFixedWidth(74)
        row.addWidget(self.timeout_combo)

        self.mode_combo = QComboBox(header)
        self.mode_combo.setToolTip("What decay eats first")
        for mode in DeletionMode:
            self.mode_combo.addItem(mode.label, mode.value)
        self.mode_combo.setFixedWidth(104)
        row.addWidget(self.mode_combo)

        self.stats_button = self._chrome_button("Stats", "Session history  (Ctrl+H)", header)
        row.addWidget(self.stats_button)

        self.settings_button = self._chrome_button("Settings", "Preferences  (Ctrl+,)", header)
        row.addWidget(self.settings_button)

        self.save_button = QPushButton("Save", header)
        self.save_button.setProperty("variant", "primary")
        self.save_button.setToolTip("Save your work right now  (Ctrl+S)")
        self.save_button.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(self.save_button)

        return header

    @staticmethod
    def _chrome_button(text: str, tooltip: str, parent: QWidget) -> QPushButton:
        """Create a quiet header button."""
        button = QPushButton(text, parent)
        button.setProperty("variant", "quiet")
        button.setToolTip(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def _build_surface(self) -> QTextEdit:
        """Build the text area."""
        surface = QTextEdit(self)
        surface.setObjectName("WritingSurface")
        surface.setFrameShape(QFrame.Shape.NoFrame)
        surface.setPlaceholderText("Begin. Stop typing and it starts to go.")
        surface.setAcceptRichText(False)
        surface.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        surface.setUndoRedoEnabled(bool(self.config.get("undo_enabled")))
        surface.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        surface.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        surface.setTabChangesFocus(False)
        return surface

    def _build_status_bar(self) -> QFrame:
        """Build the bottom chrome."""
        bar = QFrame(self)
        bar.setObjectName("StatusBar")
        bar.setFixedHeight(30)

        row = QHBoxLayout(bar)
        row.setContentsMargins(18, 0, 18, 0)
        row.setSpacing(0)

        self.status_label = QLabel("Ready when you are.", bar)
        self.status_label.setObjectName("StatusMessage")
        row.addWidget(self.status_label, stretch=1)

        self.words_label = QLabel("0 words", bar)
        self.words_label.setObjectName("StatChipStrong")
        row.addWidget(self.words_label)

        self.wpm_label = QLabel("0 wpm", bar)
        self.wpm_label.setObjectName("StatChip")
        row.addWidget(self.wpm_label)

        self.streak_label = QLabel("0s run", bar)
        self.streak_label.setObjectName("StatChip")
        self.streak_label.setToolTip("Your current unbroken typing run")
        row.addWidget(self.streak_label)

        return bar

    def _build_components(self) -> None:
        """Create the timing, deletion, statistics and audio components."""
        self.decay = DecayController(
            timeout_seconds=float(self.config.get("inactivity_timeout")),
            warning_threshold=float(self.config.get("grace_period")),
        )

        self.deletion_engine = DeletionEngine(
            self.text_edit,
            mode=DeletionMode.from_string(self.config.get("deletion_mode")),
            deletion_speed=float(self.config.get("deletion_speed")),
            accelerate=bool(self.config.get("decay_acceleration")),
        )

        self.session_manager = SessionManager(
            auto_save_interval=int(self.config.get("auto_save_interval")),
            history=self.history,
        )

        self.goal = SessionGoal(
            kind=GoalKind.from_string(self.config.get("goal_kind")),
            target=self._configured_goal_target(),
            hardcore=bool(self.config.get("hardcore_mode")),
        )

        self.sound = SoundPlayer(
            enabled=bool(self.config.get("sound_enabled")),
            volume=float(self.config.get("sound_volume")),
        )

        self.session_manager.start_session()

        # Debounces settings writes from the header's fast-changing controls.
        self._config_flush = QTimer(self)
        self._config_flush.setSingleShot(True)
        self._config_flush.setInterval(400)
        self._config_flush.timeout.connect(self.config.flush)

    #: Backwards-compatible alias used by pre-1.0 callers and tests.
    @property
    def inactivity_timer(self) -> DecayController:
        """The decay countdown (legacy name)."""
        return self.decay

    def _configured_goal_target(self) -> int:
        """Read the goal target matching the configured goal kind."""
        kind = GoalKind.from_string(self.config.get("goal_kind"))
        if kind is GoalKind.WORDS:
            return int(self.config.get("goal_words"))
        if kind is GoalKind.MINUTES:
            return int(self.config.get("goal_minutes"))
        return 0

    def _connect_signals(self) -> None:
        """Wire everything together."""
        self.text_edit.textChanged.connect(self._on_text_changed)
        self.text_edit.cursorPositionChanged.connect(self._on_cursor_moved)

        self.decay.tick.connect(self._on_decay_tick)
        self.decay.state_changed.connect(self._on_decay_state)
        self.decay.warning.connect(self._on_warning)
        self.decay.expired.connect(self._on_expired)

        self.deletion_engine.deletion_started.connect(self._on_deletion_started)
        self.deletion_engine.deletion_stopped.connect(self._on_deletion_stopped)
        self.deletion_engine.text_deleted.connect(self._on_text_deleted)
        self.deletion_engine.exhausted.connect(self._on_exhausted)

        self.session_manager.stats_updated.connect(self._on_stats_updated)
        self.session_manager.streak_updated.connect(self._on_streak_updated)

        self.goal.progress_changed.connect(self._on_goal_progress)
        self.goal.reached.connect(self._on_goal_reached)

        self.timeout_combo.currentIndexChanged.connect(self._on_timeout_changed)
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        self.stats_button.clicked.connect(self.stats_requested.emit)
        self.settings_button.clicked.connect(self.settings_requested.emit)
        self.save_button.clicked.connect(self.save_requested.emit)

    def _sync_controls(self) -> None:
        """Push current configuration into the header controls.

        Signals stay blocked for the whole body, including ``insertItem``:
        adding an entry shifts the current index and makes Qt emit
        ``currentIndexChanged``, which would write the shifted neighbour's
        value straight back into the config. That is how a hand-edited
        timeout of 1s used to silently become 3s on the next launch.
        """
        self.timeout_combo.blockSignals(True)
        self.mode_combo.blockSignals(True)
        try:
            timeout = int(round(float(self.config.get("inactivity_timeout"))))
            index = self.timeout_combo.findData(timeout)
            if index < 0:
                self.timeout_combo.insertItem(0, f"{timeout}s", timeout)
                index = 0
            self.timeout_combo.setCurrentIndex(index)

            mode = DeletionMode.from_string(self.config.get("deletion_mode"))
            self.mode_combo.setCurrentIndex(max(0, self.mode_combo.findData(mode.value)))
        finally:
            self.timeout_combo.blockSignals(False)
            self.mode_combo.blockSignals(False)

        self._refresh_goal_display()

    # =====================================================================
    # typing and decay
    # =====================================================================
    def _on_text_changed(self) -> None:
        """Handle any document change, from the writer or from decay."""
        if self.deletion_engine.is_applying:
            return  # decay bookkeeping happens in _on_text_deleted

        text = self.text_edit.toPlainText()
        rescued = self.deletion_engine.is_deleting

        if rescued:
            self.deletion_engine.stop_deletion()
            self.session_manager.on_run_survived()
            self.sound.play(Cue.RESCUE)

        # Restart the countdown before reporting the rescue: the SAFE
        # transition writes its own status text and would otherwise
        # overwrite the acknowledgement the writer just earned.
        if text:
            if self.decay.is_running():
                self.decay.reset()
            else:
                self.decay.start()
        else:
            self.decay.stop()
            self.decay_bar.set_progress(0.0)
            self._set_status("Ready when you are.")

        if rescued and self.config.get("motivation_mode"):
            self._show_rescue_message()

        self.session_manager.on_typed(text)
        self._update_goal()
        self._refresh_paragraph_focus()
        self.text_changed.emit(text)

    def _on_decay_tick(self, remaining: float, progress: float) -> None:
        """Render the countdown."""
        self.decay_bar.set_progress(progress)

        if self.config.get("ember_preview") and not self.deletion_engine.is_deleting:
            # Only glow once past the safe zone, so the page stays calm
            # while the writer is actually writing.
            intensity = max(0.0, (progress - 0.55) / 0.45)
            self.deletion_engine.show_ember(intensity)

        if self.decay.state is DecayState.WARNING:
            self._set_status(f"{remaining:.1f}s", tone="warn")

    def _on_decay_state(self, state: DecayState) -> None:
        """React to a countdown state transition."""
        if state is DecayState.SAFE:
            self._set_status("Writing.")
            self.deletion_engine.clear_ember()
        elif state is DecayState.IDLE:
            self.decay_bar.set_decaying(False)
            self.deletion_engine.clear_ember()

    def _on_warning(self) -> None:
        """The countdown has entered its final seconds."""
        if self.config.get("visual_warning"):
            self._set_status("Keep going...", tone="warn")
        self.sound.play(Cue.WARNING)

    def _on_expired(self) -> None:
        """Inactivity ran out - begin decay."""
        self.deletion_engine.start_deletion()

    def _on_deletion_started(self) -> None:
        """Decay has begun."""
        self.decay_bar.set_decaying(True)
        self._set_status("Vanishing - type to stop it", tone="danger")
        self.sound.play(Cue.DECAY)

    def _on_deletion_stopped(self) -> None:
        """Decay has ended, by rescue or exhaustion."""
        self.decay_bar.set_decaying(False)

    def _on_text_deleted(self, removed: str) -> None:
        """Account for text destroyed by decay."""
        self.session_manager.on_decayed(self.text_edit.toPlainText(), removed)
        self._update_goal()

    def _on_exhausted(self) -> None:
        """Decay emptied the document."""
        self.session_manager.on_run_lost()
        self.decay.stop()
        self.decay_bar.set_progress(0.0)
        message = LOSS_MESSAGES[self._loss_index % len(LOSS_MESSAGES)]
        self._loss_index += 1
        self._set_status(message, tone="danger")
        self.notify.emit(message, "danger")

    def _show_rescue_message(self) -> None:
        """Acknowledge a survived decay run."""
        message = RESCUE_MESSAGES[self._rescue_index % len(RESCUE_MESSAGES)]
        self._rescue_index += 1
        self._set_status(message, tone="success")

    # =====================================================================
    # statistics, goals
    # =====================================================================
    def _on_stats_updated(self, stats: dict) -> None:
        """Refresh the status bar figures."""
        if not self.config.get("show_statistics"):
            return

        words = stats.get("words", 0)
        lost = stats.get("words_lost", 0)

        self.words_label.setText(f"{words} word{'' if words == 1 else 's'}")
        self.words_label.setToolTip(
            f"{words} on the page · {lost} lost to decay · "
            f"{stats.get('characters_typed', 0)} characters typed"
        )
        self.wpm_label.setText(f"{stats.get('wpm', 0):.0f} wpm")
        self._update_goal()

    def _on_streak_updated(self, streak: float) -> None:
        """Refresh the current typing run."""
        if self.config.get("show_statistics"):
            self.streak_label.setText(f"{int(streak)}s run")

    def _update_goal(self) -> None:
        """Recompute goal progress from the current statistics."""
        if not self.goal.active:
            return
        stats = self.session_manager.stats
        self.goal.update(stats.words, stats.active_time)

    def _on_goal_progress(self, fraction: float, label: str) -> None:
        """Render goal progress."""
        self.goal_ring.set_progress(fraction, self.goal.met)
        self.goal_chip.setText(label)

    def _on_goal_reached(self) -> None:
        """Celebrate a met goal."""
        self.sound.play(Cue.GOAL)
        message = f"Goal reached - {self.goal.target} {self.goal.unit()}."
        self._set_status(message, tone="success")
        self.notify.emit(message + " Your work is unlocked.", "success")

    def _refresh_goal_display(self) -> None:
        """Sync the goal chip and ring with the current goal."""
        self.goal_ring.set_progress(self.goal.fraction, self.goal.met)
        self.goal_chip.setText(self.goal.label())
        self.goal_ring.setVisible(self.goal.active)

    def start_goal(self, kind: GoalKind, target: int, hardcore: bool) -> None:
        """Begin a new goal for this session."""
        self.goal.reset(kind=kind, target=target, hardcore=hardcore)
        self.config.update(
            {
                "goal_kind": kind.value,
                "hardcore_mode": hardcore,
                **({"goal_words": target} if kind is GoalKind.WORDS else {}),
                **({"goal_minutes": target} if kind is GoalKind.MINUTES else {}),
            }
        )
        self._refresh_goal_display()

    # =====================================================================
    # header controls
    # =====================================================================
    def _on_timeout_changed(self, index: int) -> None:
        """Apply a new inactivity timeout."""
        seconds = float(self.timeout_combo.itemData(index) or 5)
        self.decay.set_timeout(seconds)
        self.decay.set_warning_threshold(min(float(self.config.get("grace_period")), seconds / 2))
        with self.config.batch():
            self.config.set("inactivity_timeout", seconds)
        self._config_flush.start()

    def _on_mode_changed(self, index: int) -> None:
        """Apply a new deletion mode."""
        mode = DeletionMode.from_string(self.mode_combo.itemData(index) or "word")
        self.deletion_engine.set_mode(mode)
        self.config.set("deletion_mode", mode.value)
        self._set_status(mode.description)

    # =====================================================================
    # appearance
    # =====================================================================
    def apply_theme(self) -> None:
        """Adopt the configured theme across the editor and its widgets."""
        self.theme = get_theme(self.config.get("theme"))

        self.decay_bar.apply_theme(self.theme)
        self.goal_ring.apply_theme(self.theme)
        self.toast.apply_theme(self.theme)
        self.deletion_engine.set_palette(
            self.theme.text, self.theme.editor_background, self.theme.danger
        )
        self.deletion_engine.clear_formatting()

        self.apply_typography()

    def apply_typography(self) -> None:
        """Apply font, line height and measure to the writing surface."""
        font = QFont(str(self.config.get("font_family")), int(self.config.get("font_size")))
        font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        self.text_edit.setFont(font)
        self.text_edit.document().setDefaultFont(font)

        cursor = QTextCursor(self.text_edit.document())
        cursor.select(QTextCursor.SelectionType.Document)
        block_format = cursor.blockFormat()
        block_format.setLineHeight(
            float(self.config.get("line_height")) * 100.0,
            1,  # QTextBlockFormat.LineHeightTypes.ProportionalHeight
        )
        block_format.setBottomMargin(float(self.config.get("font_size")) * 0.55)

        self.deletion_engine.is_applying = True
        try:
            cursor.mergeBlockFormat(block_format)
        finally:
            self.deletion_engine.is_applying = False

        self.text_edit.document().setDefaultTextOption(self._text_option())
        self._update_measure()

    def _text_option(self) -> QTextOption:
        """Build the document's text option with the configured wrapping."""
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        return option

    def _update_measure(self) -> None:
        """Centre the text column and cap its width for readability.

        A full-width line of text at 18pt is exhausting to read. Capping the
        measure at ~72 characters is the single biggest legibility win
        available, and it costs one call to ``setViewportMargins``.
        """
        metrics = QFontMetricsF(self.text_edit.font())
        # An average lowercase advance tracks real prose better than a
        # digit does, since digits are tabular and wider in most faces.
        average = metrics.horizontalAdvance("abcdefghijklmnopqrstuvwxyz") / 26.0
        target = average * float(self.config.get("measure"))
        available = max(320, self.text_edit.viewport().width() + self._current_side_margin() * 2)

        side = int(max(40, (available - target) / 2))
        top = 64 if self.is_fullscreen else 32
        self.text_edit.setViewportMargins(side, top, side, 40)

    def _current_side_margin(self) -> int:
        """Current left viewport margin, for measure recalculation."""
        return self.text_edit.viewportMargins().left()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        """Recompute the measure and reposition the toast."""
        super().resizeEvent(event)
        self._update_measure()
        self.toast.reposition()

    # =====================================================================
    # focus aids
    # =====================================================================
    def _on_cursor_moved(self) -> None:
        """Handle caret movement for typewriter scrolling and focus mode."""
        if self.config.get("typewriter_scroll"):
            self._centre_cursor()
        self._refresh_paragraph_focus()

    def _centre_cursor(self) -> None:
        """Keep the caret line vertically centred, like a typewriter."""
        rect = self.text_edit.cursorRect()
        viewport_height = self.text_edit.viewport().height()
        bar = self.text_edit.verticalScrollBar()
        delta = rect.center().y() - viewport_height // 2
        if abs(delta) > 4:
            bar.setValue(bar.value() + delta)

    def _refresh_paragraph_focus(self) -> None:
        """Dim every paragraph except the one being written.

        Uses extra selections, which are a render-time overlay: unlike
        character formats they never touch the document, so they cannot
        collide with the fade and ember effects. The overlay is suspended
        while decay is imminent - when text is burning you need to see it.
        """
        if not self.config.get("paragraph_focus") or self.decay.state is not DecayState.SAFE:
            if self.text_edit.extraSelections():
                self.text_edit.setExtraSelections([])
            return

        document = self.text_edit.document()
        current = self.text_edit.textCursor().block()
        selections = []

        block = document.begin()
        while block.isValid():
            if block.blockNumber() != current.blockNumber() and block.length() > 1:
                selection = QTextEdit.ExtraSelection()
                cursor = QTextCursor(block)
                cursor.movePosition(
                    QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor
                )
                selection.cursor = cursor
                selection.format.setForeground(
                    self._dimmed_text()
                )
                selections.append(selection)
            block = block.next()

        self.text_edit.setExtraSelections(selections)

    def _dimmed_text(self) -> QColor:
        """Colour used for out-of-focus paragraphs."""
        return blend(QColor(self.theme.text), QColor(self.theme.canvas), 0.62)

    # =====================================================================
    # window modes and lifecycle
    # =====================================================================
    def toggle_fullscreen(self, is_fullscreen: Optional[bool] = None) -> None:
        """Show or hide the chrome for distraction-free writing.

        Args:
            is_fullscreen: Explicit state; toggles when omitted.
        """
        self.is_fullscreen = (not self.is_fullscreen) if is_fullscreen is None else is_fullscreen
        self.header.setVisible(not self.is_fullscreen)
        self.status_bar.setVisible(not self.is_fullscreen)
        self._update_measure()

    def apply_settings(self) -> None:
        """Re-read every setting after the settings dialog closes."""
        self.decay.set_timeout(float(self.config.get("inactivity_timeout")))
        self.decay.set_warning_threshold(float(self.config.get("grace_period")))

        self.deletion_engine.set_mode(DeletionMode.from_string(self.config.get("deletion_mode")))
        self.deletion_engine.set_speed(float(self.config.get("deletion_speed")))
        self.deletion_engine.set_acceleration(bool(self.config.get("decay_acceleration")))

        self.session_manager.set_auto_save_interval(int(self.config.get("auto_save_interval")))
        self.text_edit.setUndoRedoEnabled(bool(self.config.get("undo_enabled")))

        self.sound.set_enabled(bool(self.config.get("sound_enabled")))
        self.sound.set_volume(float(self.config.get("sound_volume")))

        self.goal.hardcore = bool(self.config.get("hardcore_mode"))

        self.apply_theme()
        self._sync_controls()
        self._refresh_paragraph_focus()

    def get_text(self) -> str:
        """Return the current document text."""
        return self.text_edit.toPlainText()

    def set_text(self, text: str) -> None:
        """Replace the document text without counting it as typing."""
        self.deletion_engine.is_applying = True
        try:
            self.text_edit.setPlainText(text)
        finally:
            self.deletion_engine.is_applying = False

        self.apply_typography()
        self.session_manager.on_text_replaced(text)
        cursor = self.text_edit.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.text_edit.setTextCursor(cursor)

    def pause_decay(self) -> None:
        """Suspend the countdown, e.g. while a modal dialog is open."""
        self.deletion_engine.stop_deletion()
        self.decay.pause()
        self.decay_bar.set_progress(0.0)
        self.deletion_engine.clear_ember()

    def resume_decay(self) -> None:
        """Resume the countdown after :meth:`pause_decay`."""
        if self.get_text().strip():
            self.decay.resume()

    def _set_status(self, message: str, tone: str = "muted") -> None:
        """Write a message into the status bar."""
        colour = {
            "success": self.theme.success,
            "warn": self.theme.warn,
            "danger": self.theme.danger,
            "muted": self.theme.text_muted,
        }.get(tone, self.theme.text_muted)
        self.status_label.setStyleSheet(f"color: {colour};")
        self.status_label.setText(message)

    def show_toast(self, message: str, tone: str = "info") -> None:
        """Show a transient message near the bottom of the editor."""
        self.toast.show_message(message, tone)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt naming
        """Forward unhandled keys to the parent."""
        super().keyPressEvent(event)

    def cleanup(self):
        """Stop all timers, flush settings, and close the session record.

        Returns:
            The persisted :class:`~app.utils.history.SessionRecord`, or
            ``None`` if the session was empty.
        """
        self.decay.stop()
        self.deletion_engine.stop_deletion()
        self._config_flush.stop()
        self.config.flush()
        return self.session_manager.end_session(
            goal=GoalSummary(
                kind=self.goal.kind.value,
                target=self.goal.target,
                met=self.goal.met,
            )
            if self.goal.active or self.goal.met
            else None
        )
