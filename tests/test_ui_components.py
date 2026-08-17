"""Tests for the theme system, custom widgets and the dialogs."""

from __future__ import annotations

from dataclasses import fields

import pytest
from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QColor, QMouseEvent

from app.core.goals import GoalKind
from app.ui.session_dialog import SessionDialog
from app.ui.settings_panel import SettingsPanel
from app.ui.stats_dialog import StatsDialog, format_duration
from app.ui.theme import DEFAULT_THEME, THEMES, Theme, build_stylesheet, get_theme
from app.ui.widgets import ClickableLabel, DecayBar, GoalRing, Sparkline, Toast, blend
from app.utils.history import HistoryStore


# =================================================================== theme
@pytest.mark.parametrize("key", list(THEMES))
def test_every_theme_defines_every_token(key):
    theme = THEMES[key]
    for item in fields(Theme):
        assert getattr(theme, item.name) not in (None, ""), f"{key}.{item.name}"


@pytest.mark.parametrize("key", list(THEMES))
def test_every_colour_token_parses(key):
    theme = THEMES[key]
    colours = [
        item.name
        for item in fields(Theme)
        if item.name not in {"key", "name", "description", "dark"}
    ]
    for name in colours:
        assert QColor(getattr(theme, name)).isValid(), f"{key}.{name}"


@pytest.mark.parametrize("key", list(THEMES))
def test_stylesheet_renders_without_stray_placeholders(key):
    css = build_stylesheet(THEMES[key])
    assert "{theme." not in css
    assert css.count("{{") == 0
    assert len(css) > 1000


def test_unknown_theme_falls_back():
    assert get_theme("chartreuse").key == DEFAULT_THEME
    assert get_theme("MIDNIGHT").key == "midnight"


@pytest.mark.parametrize("key", list(THEMES))
def test_text_is_readable_against_the_canvas(key):
    """Guard the palettes against a contrast regression."""
    theme = THEMES[key]
    text, canvas = QColor(theme.text), QColor(theme.canvas)

    def luminance(colour: QColor) -> float:
        channels = []
        for value in (colour.redF(), colour.greenF(), colour.blueF()):
            channels.append(value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4)
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]

    lighter, darker = sorted((luminance(text), luminance(canvas)), reverse=True)
    ratio = (lighter + 0.05) / (darker + 0.05)
    assert ratio >= 7.0, f"{key}: body text contrast {ratio:.1f}:1 is below AAA"


def test_a_dark_theme_is_actually_dark():
    for theme in THEMES.values():
        canvas = QColor(theme.canvas)
        brightness = (canvas.red() + canvas.green() + canvas.blue()) / 3
        assert (brightness < 128) == theme.dark, theme.key


# ================================================================= widgets
def test_blend_interpolates():
    start, end = QColor("#000000"), QColor("#ffffff")
    assert blend(start, end, 0.0).name() == "#000000"
    assert blend(start, end, 1.0).name() == "#ffffff"
    assert blend(start, end, 0.5).red() == 127


def test_blend_clamps_out_of_range_ratios():
    start, end = QColor("#000000"), QColor("#ffffff")
    assert blend(start, end, -5.0).name() == "#000000"
    assert blend(start, end, 9.0).name() == "#ffffff"


def test_decay_bar_clamps_progress(qapp):
    bar = DecayBar()
    bar.set_progress(5.0)
    assert bar._progress == 1.0
    bar.set_progress(-1.0)
    assert bar._progress == 0.0


def test_decay_bar_pulses_only_while_decaying(qapp):
    bar = DecayBar()
    assert not bar._pulse_timer.isActive()

    bar.set_decaying(True)
    assert bar._pulse_timer.isActive()

    bar.set_decaying(False)
    assert not bar._pulse_timer.isActive()


@pytest.mark.parametrize("key", list(THEMES))
def test_widgets_accept_every_theme(qapp, key):
    theme = THEMES[key]
    for widget in (DecayBar(), GoalRing(), Sparkline()):
        widget.apply_theme(theme)


def test_goal_ring_clamps(qapp):
    ring = GoalRing()
    ring.set_progress(3.0)
    assert ring._fraction == 1.0


def test_sparkline_survives_an_empty_dataset(qapp):
    sparkline = Sparkline()
    sparkline.set_data([])
    sparkline.resize(200, 64)
    sparkline.grab()  # must not raise


def test_sparkline_renders_real_data(qapp):
    from datetime import date, timedelta

    sparkline = Sparkline()
    today = date.today()
    sparkline.set_data([(today - timedelta(days=n), n * 10) for n in range(13, -1, -1)])
    sparkline.resize(300, 64)
    sparkline.grab()


def test_clickable_label_emits(qapp):
    label = ClickableLabel("click me")
    label.resize(80, 24)
    fired = []
    label.clicked.connect(lambda: fired.append(1))

    centre = QPointF(label.rect().center())
    label.mouseReleaseEvent(
        QMouseEvent(
            QEvent.Type.MouseButtonRelease,
            centre,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
    )
    assert fired == [1]


def test_clickable_label_ignores_the_right_button(qapp):
    label = ClickableLabel("click me")
    label.resize(80, 24)
    fired = []
    label.clicked.connect(lambda: fired.append(1))

    centre = QPointF(label.rect().center())
    label.mouseReleaseEvent(
        QMouseEvent(
            QEvent.Type.MouseButtonRelease,
            centre,
            Qt.MouseButton.RightButton,
            Qt.MouseButton.RightButton,
            Qt.KeyboardModifier.NoModifier,
        )
    )
    assert fired == []


def test_toast_shows_and_schedules_its_own_dismissal(qapp, editor):
    toast = Toast(editor)
    toast.apply_theme(editor.theme)
    toast.show_message("Saved", "success")

    # isVisible() is False while the parent is unshown; isVisibleTo asks the
    # question the test actually means.
    assert toast.isVisibleTo(editor)
    assert toast._label.text() == "Saved"
    assert toast._hide_timer.isActive()


# ================================================================= dialogs
def test_settings_round_trip(qapp, config):
    """Every control must map to a real schema key and survive a save."""
    dialog = SettingsPanel(config, None)
    collected = dialog.collect()
    config.update(collected)

    reloaded = SettingsPanel(config, None).collect()
    assert reloaded == collected


def test_settings_covers_the_controls_it_claims(qapp, config):
    from app.utils.config import SCHEMA

    collected = SettingsPanel(config, None).collect()
    assert set(collected).issubset(set(SCHEMA))
    assert len(collected) >= 20


def test_settings_reflects_stored_values(qapp, config):
    config.update({"font_size": 27, "theme": "sepia", "hardcore_mode": True})
    dialog = SettingsPanel(config, None)

    assert dialog.size_spin.value() == 27
    assert dialog.theme_combo.currentData() == "sepia"
    assert dialog.hardcore_check.isChecked()


def test_session_dialog_reports_a_word_goal(qapp, config):
    config.update({"goal_kind": "words", "goal_words": 750, "hardcore_mode": True})
    dialog = SessionDialog(config, None)

    kind, target, hardcore = dialog.result_goal()
    assert (kind, target, hardcore) == (GoalKind.WORDS, 750, True)


def test_session_dialog_reports_a_time_goal(qapp, config):
    config.update({"goal_kind": "minutes", "goal_minutes": 25})
    kind, target, _ = SessionDialog(config, None).result_goal()
    assert (kind, target) == (GoalKind.MINUTES, 25)


def test_free_write_never_locks(qapp, config):
    config.set("goal_kind", "none")
    dialog = SessionDialog(config, None)

    kind, target, hardcore = dialog.result_goal()
    assert kind is GoalKind.NONE
    assert target == 0
    assert hardcore is False


def test_free_write_disables_hardcore(qapp, config):
    dialog = SessionDialog(config, None)
    dialog.free_radio.setChecked(True)
    assert not dialog.hardcore_check.isEnabled()
    assert not dialog.hardcore_check.isChecked()


def test_stats_dialog_handles_an_empty_history(qapp, isolated_data_dir):
    dialog = StatsDialog(HistoryStore(), get_theme("midnight"), None)
    assert dialog.tiles["words"].value_label.text() == "0"
    assert "No sessions" in dialog.subtitle.text()


def test_stats_dialog_shows_totals(qapp, isolated_data_dir):
    from datetime import datetime

    from app.utils.history import SessionRecord

    store = HistoryStore()
    store.add(
        SessionRecord(
            started_at=datetime.now().isoformat(timespec="seconds"),
            ended_at=datetime.now().isoformat(timespec="seconds"),
            words=1234,
            active_time=600.0,
            wpm=42.0,
        )
    )

    dialog = StatsDialog(store, get_theme("midnight"), None)
    assert dialog.tiles["words"].value_label.text() == "1,234"
    assert dialog.tiles["time"].value_label.text() == "10m"
    assert dialog.session_list.count() == 1


@pytest.mark.parametrize(
    "seconds, expected",
    [(0, "0s"), (45, "45s"), (60, "1m"), (750, "12m"), (3600, "1h 00m"), (11045, "3h 04m")],
)
def test_format_duration(seconds, expected):
    assert format_duration(seconds) == expected


def test_format_duration_handles_negatives():
    assert format_duration(-10) == "0s"


def test_toast_hides_only_after_a_real_fade_out(qapp, editor, pump):
    """The hide handler is connected once, not on every dismissal."""
    toast = Toast(editor)
    toast.apply_theme(editor.theme)
    toast.DURATION_MS = 40

    toast.show_message("first", "info")
    pump(400)
    assert not toast.isVisibleTo(editor)


def test_a_new_toast_cancels_a_running_fade(qapp, editor, pump):
    """Interrupting a fade must not leave the widget hidden or half-faded."""
    toast = Toast(editor)
    toast.apply_theme(editor.theme)
    toast.DURATION_MS = 40

    toast.show_message("first", "info")
    pump(60)
    assert toast._fading_out, "the first toast should be dismissing by now"

    # Give the second toast a long dwell so its own dismissal timer cannot
    # fire before the assertions below.
    toast.DURATION_MS = 5000
    toast.show_message("second", "success")
    pump(120)

    assert toast.isVisibleTo(editor)
    assert toast._label.text() == "second"
    assert not toast._fading_out


def test_toast_fade_signal_is_connected_exactly_once(qapp, editor, pump):
    """Repeated show/dismiss cycles must not accumulate connections."""
    toast = Toast(editor)
    toast.apply_theme(editor.theme)
    toast.DURATION_MS = 30

    calls = []
    original = toast._on_animation_finished
    toast._on_animation_finished = lambda: (calls.append(1), original())[1]
    toast._animation.finished.disconnect()
    toast._animation.finished.connect(toast._on_animation_finished)

    for _ in range(3):
        toast.show_message("cycle", "info")
        pump(420)

    # One fade-in and one fade-out completion per cycle, never more.
    assert len(calls) <= 6
