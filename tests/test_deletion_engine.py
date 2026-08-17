"""Tests for the deletion engine.

The regression that motivates most of this file: decay used to cancel
itself after one step because ``setPlainText`` re-emitted ``textChanged``.
"""

from __future__ import annotations

import pytest
from PyQt6.QtWidgets import QTextEdit

from app.core.deletion_engine import DeletionEngine, DeletionMode


@pytest.fixture
def surface(qapp):
    """A bare text edit to run the engine against."""
    return QTextEdit()


@pytest.fixture
def engine(surface):
    """An engine with acceleration off so step counts are predictable."""
    return DeletionEngine(
        surface, mode=DeletionMode.CHARACTER, deletion_speed=0.01, accelerate=False
    )


# --------------------------------------------------------------- modes
def test_character_mode_removes_one_character(engine, surface):
    surface.setPlainText("abc")
    engine._perform_deletion()
    assert surface.toPlainText() == "ab"


def test_word_mode_removes_trailing_word_and_its_space(engine, surface):
    engine.set_mode(DeletionMode.WORD)
    surface.setPlainText("one two three")
    engine._perform_deletion()
    assert surface.toPlainText() == "one two"


def test_word_mode_removes_trailing_whitespace_with_the_word(engine, surface):
    engine.set_mode(DeletionMode.WORD)
    surface.setPlainText("one two   ")
    engine._perform_deletion()
    assert surface.toPlainText() == "one"


def test_word_mode_empties_a_single_word(engine, surface):
    engine.set_mode(DeletionMode.WORD)
    surface.setPlainText("solitary")
    engine._perform_deletion()
    assert surface.toPlainText() == ""


def test_line_mode_removes_the_last_line(engine, surface):
    engine.set_mode(DeletionMode.LINE)
    surface.setPlainText("first\nsecond\nthird")
    engine._perform_deletion()
    assert surface.toPlainText() == "first\nsecond"


def test_line_mode_empties_a_single_line(engine, surface):
    engine.set_mode(DeletionMode.LINE)
    surface.setPlainText("only line")
    engine._perform_deletion()
    assert surface.toPlainText() == ""


@pytest.mark.parametrize(
    "text",
    ["naïve café", "日本語のテキスト", "emoji 🎈 tail", "Ω≈ç√∫"],
)
def test_unicode_survives_character_deletion(engine, surface, text):
    """Deleting must not corrupt multi-byte text."""
    surface.setPlainText(text)
    engine._perform_deletion()
    remaining = surface.toPlainText()
    assert text.startswith(remaining)
    assert len(remaining) < len(text)


def test_newlines_are_reported_as_newlines(engine, surface):
    """Qt reports selections with U+2029; the engine must translate it."""
    engine.set_mode(DeletionMode.LINE)
    surface.setPlainText("first\nsecond")
    removed = engine._delete_tail(len("\nsecond"))
    assert " " not in removed
    assert removed == "\nsecond"


# ------------------------------------------------------------- cascade
def test_deletion_runs_to_completion(engine, surface, pump):
    """The regression test: a run must empty the document, not stop at one step."""
    surface.setPlainText("alpha beta gamma delta epsilon")
    engine.set_mode(DeletionMode.WORD)
    engine.start_deletion()
    pump(400)

    assert surface.toPlainText() == ""
    assert not engine.is_deleting


def test_exhausted_fires_once(engine, surface, pump):
    fired = []
    engine.exhausted.connect(lambda: fired.append(1))
    surface.setPlainText("two words")
    engine.start_deletion()
    pump(300)
    assert fired == [1]


def test_start_is_a_no_op_on_empty_text(engine, surface):
    surface.setPlainText("")
    engine.start_deletion()
    assert not engine.is_deleting


def test_stop_is_idempotent(engine, surface):
    surface.setPlainText("text")
    engine.start_deletion()
    engine.stop_deletion()
    engine.stop_deletion()
    assert not engine.is_deleting


def test_is_applying_brackets_every_edit(engine, surface):
    """The editor relies on this flag to tell decay apart from typing."""
    surface.setPlainText("some words here")
    seen = []
    surface.textChanged.connect(lambda: seen.append(engine.is_applying))
    engine._perform_deletion()
    assert seen and all(seen)
    assert not engine.is_applying


# --------------------------------------------------------- acceleration
def test_acceleration_shortens_the_interval(surface):
    engine = DeletionEngine(surface, deletion_speed=0.1, accelerate=True)
    baseline = engine._interval_ms()
    engine._steps = 100
    assert engine._interval_ms() < baseline


def test_acceleration_can_be_disabled(surface):
    engine = DeletionEngine(surface, deletion_speed=0.1, accelerate=False)
    baseline = engine._interval_ms()
    engine._steps = 100
    assert engine._interval_ms() == baseline


# --------------------------------------------------------------- fade
def test_fade_dims_before_removing(engine, surface):
    engine.set_mode(DeletionMode.FADE)
    surface.setPlainText("fading text")

    engine._perform_deletion()
    assert surface.toPlainText() == "fading text", "first fade step must not delete"

    for _ in range(10):
        engine._perform_deletion()
    assert len(surface.toPlainText()) < len("fading text")


def test_stopping_clears_fade_formatting(engine, surface):
    """A rescued run must not leave the text greyed out."""
    engine.set_mode(DeletionMode.FADE)
    engine.set_palette("#ffffff", "#000000", "#ff0000")
    surface.setPlainText("some text")
    engine.start_deletion()
    engine._perform_deletion()
    engine.stop_deletion()

    cursor = surface.textCursor()
    cursor.setPosition(1)
    assert cursor.charFormat().foreground().color().name() == "#ffffff"


def test_ember_tints_only_the_tail(engine, surface):
    engine.set_palette("#ffffff", "#000000", "#ff0000")
    surface.setPlainText("x" * 200)
    engine.clear_formatting()  # what apply_theme() does after a palette change
    engine.show_ember(1.0)

    tail = surface.textCursor()
    tail.setPosition(199)
    assert tail.charFormat().foreground().color().name() == "#ff0000"

    head = surface.textCursor()
    head.setPosition(1)
    assert head.charFormat().foreground().color().name() == "#ffffff"


def test_clear_ember_restores_the_foreground(engine, surface):
    engine.set_palette("#ffffff", "#000000", "#ff0000")
    surface.setPlainText("some text")
    engine.show_ember(1.0)
    engine.clear_ember()

    cursor = surface.textCursor()
    cursor.setPosition(len("some text") - 1)
    assert cursor.charFormat().foreground().color().name() == "#ffffff"


def test_ember_is_suppressed_during_deletion(engine, surface):
    surface.setPlainText("some text")
    engine.start_deletion()
    engine.show_ember(1.0)
    assert engine._ember_span == 0


# --------------------------------------------------------------- modes
def test_mode_parsing_falls_back_to_word():
    assert DeletionMode.from_string("nonsense") is DeletionMode.WORD
    assert DeletionMode.from_string("LINE") is DeletionMode.LINE


def test_every_mode_has_a_label_and_description():
    for mode in DeletionMode:
        assert mode.label
        assert mode.description


# ---------------------------------------------------- line mode boundaries
@pytest.mark.parametrize(
    "text, expected",
    [
        ("first\nsecond", "first"),
        ("first\nsecond\n", "first"),
        ("first\nsecond\n\n", "first"),
        ("para one\n\npara two\n\n", "para one\n"),
        ("only one line", ""),
        ("only one line\n\n\n", ""),
        ("first\n\n\n\n", ""),
    ],
)
def test_line_mode_eats_one_visible_line_per_step(engine, surface, text, expected):
    """Trailing newlines are consumed with the line they follow.

    Deleting only a trailing newline would be a step in which nothing
    visibly changed - a dead frame in the decay animation. So a step takes
    the last line of *text* plus any blank lines hanging off it. What it
    must never do is take two lines of prose at once, which the cases here
    pin down.
    """
    surface.setPlainText(text)
    engine.set_mode(DeletionMode.LINE)
    engine._perform_deletion()
    assert surface.toPlainText() == expected


@pytest.mark.parametrize(
    "text",
    ["a\nb\nc", "a\nb\nc\n", "a\n\nb\n\nc\n\n", "\n\n\n", "one line only"],
)
def test_line_mode_always_terminates(engine, surface, text):
    """However the newlines fall, repeated steps must empty the document."""
    surface.setPlainText(text)
    engine.set_mode(DeletionMode.LINE)

    for _ in range(40):
        if not surface.toPlainText():
            break
        before = surface.toPlainText()
        engine._perform_deletion()
        assert len(surface.toPlainText()) < len(before), "a step made no progress"

    assert surface.toPlainText() == ""


def test_line_mode_never_eats_two_lines_of_prose(engine, surface):
    surface.setPlainText("alpha\nbeta\ngamma\n")
    engine.set_mode(DeletionMode.LINE)
    engine._perform_deletion()

    remaining = surface.toPlainText()
    assert "beta" in remaining, "beta was taken along with gamma"
    assert "gamma" not in remaining
