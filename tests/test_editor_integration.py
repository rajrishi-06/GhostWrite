"""End-to-end behaviour of the editor widget.

The first test in this file is the one that matters most: it is the exact
scenario the pre-1.0 app got wrong.
"""

from __future__ import annotations

import pytest

from app.core.deletion_engine import DeletionMode
from app.core.goals import GoalKind
from app.core.timer import DecayState
from app.ui.theme import THEMES


def type_text(editor, text: str) -> None:
    """Insert text the way a person would, through the cursor."""
    editor.text_edit.insertPlainText(text)


# ============================================================ the mechanic
def test_idle_text_is_destroyed(editor, pump):
    """The headline feature. 0.x deleted one word per timeout, then stopped."""
    type_text(editor, "alpha beta gamma delta epsilon zeta")

    pump(1200)
    assert editor.deletion_engine.is_deleting
    assert editor.get_text() != "alpha beta gamma delta epsilon zeta"

    pump(1200)
    assert editor.get_text() == ""


def test_a_whole_run_is_more_than_one_bite(editor, pump):
    """0.x removed exactly one unit per timeout period and then stalled."""
    type_text(editor, "alpha beta gamma delta epsilon zeta")
    pump(1500)

    eaten = len("alpha beta gamma delta epsilon zeta") - len(editor.get_text())
    assert eaten > len("zeta") + 1


def test_decay_does_not_cancel_itself(editor, pump):
    """The regression: engine edits must not read as the user typing."""
    type_text(editor, "one two three four five six seven eight")
    pump(1200)

    assert editor.session_manager.stats.runs_survived == 0, (
        "the engine's own edits were counted as rescues"
    )


def test_typing_rescues_the_draft(editor, pump):
    type_text(editor, "the quick brown fox jumps over the lazy dog")
    pump(1150)
    assert editor.deletion_engine.is_deleting

    type_text(editor, "!")
    pump(50)

    assert not editor.deletion_engine.is_deleting
    assert editor.session_manager.stats.runs_survived == 1
    assert editor.get_text()


def test_rescue_message_survives_the_state_change(editor, pump):
    """The SAFE transition writes its own status and used to clobber this."""
    type_text(editor, "some words to lose")
    pump(1150)
    type_text(editor, "x")
    pump(50)

    from app.ui.editor import RESCUE_MESSAGES

    assert editor.status_label.text() in RESCUE_MESSAGES


def test_emptying_the_page_reports_a_lost_run(editor, pump):
    type_text(editor, "short text")
    pump(1600)

    assert editor.session_manager.stats.runs_lost == 1
    assert editor.decay.state is DecayState.IDLE


def test_countdown_does_not_run_on_an_empty_page(editor, pump):
    pump(100)
    assert not editor.decay.is_running()


def test_clearing_the_page_disarms_the_countdown(editor, pump):
    type_text(editor, "words")
    pump(50)
    assert editor.decay.is_running()

    editor.text_edit.clear()
    pump(50)
    assert not editor.decay.is_running()


def test_pause_protects_work_while_a_dialog_is_open(editor, pump):
    """Opening Settings must not cost the writer a paragraph."""
    type_text(editor, "text that must survive the settings dialog")
    editor.pause_decay()
    pump(1600)

    assert editor.get_text() == "text that must survive the settings dialog"


def test_resume_rearms_the_countdown(editor, pump):
    type_text(editor, "some text")
    editor.pause_decay()
    editor.resume_decay()
    pump(1600)

    assert editor.get_text() == ""


# ================================================================ ember
def test_ember_glows_only_near_the_deadline(editor, pump):
    type_text(editor, "a sentence long enough to show the ember effect clearly")
    pump(200)
    assert editor.deletion_engine._ember_span == 0, "no glow while there is time"

    pump(700)
    assert editor.deletion_engine._ember_span > 0


def test_ember_can_be_switched_off(editor, pump):
    editor.config.set("ember_preview", False)
    type_text(editor, "a sentence long enough to show the ember effect clearly")
    pump(900)
    assert editor.deletion_engine._ember_span == 0


# ============================================================== statistics
def test_word_count_tracks_the_page(editor, pump):
    type_text(editor, "one two three")
    pump(50)
    assert editor.session_manager.stats.words == 3
    assert "3 words" in editor.words_label.text()


def test_single_word_is_not_pluralised(editor, pump):
    type_text(editor, "solitary")
    pump(50)
    assert editor.words_label.text() == "1 word"


def test_typed_total_survives_total_destruction(editor, pump):
    type_text(editor, "alpha beta gamma")
    pump(1800)

    assert editor.get_text() == ""
    assert editor.session_manager.stats.characters_typed == len("alpha beta gamma")
    assert editor.session_manager.stats.words_lost == 3


# =================================================================== goals
def test_word_goal_reaches_completion(editor, pump):
    editor.start_goal(GoalKind.WORDS, 3, hardcore=False)
    type_text(editor, "one two three")
    pump(50)

    assert editor.goal.met
    assert editor.goal_chip.text() == "Goal met - 3 words"


def test_goal_chip_shows_progress(editor, pump):
    editor.start_goal(GoalKind.WORDS, 10, hardcore=False)
    type_text(editor, "one two")
    pump(50)
    assert editor.goal_chip.text() == "2 / 10 words"


def test_starting_a_goal_persists_it(editor):
    editor.start_goal(GoalKind.WORDS, 750, hardcore=True)
    assert editor.config.get("goal_kind") == "words"
    assert editor.config.get("goal_words") == 750
    assert editor.config.get("hardcore_mode") is True


# ================================================================= themes
@pytest.mark.parametrize("key", list(THEMES))
def test_every_theme_applies_cleanly(editor, key, pump):
    editor.config.set("theme", key)
    editor.apply_theme()
    pump(20)
    assert editor.theme.key == key


def test_theme_change_preserves_the_writing_font(editor, pump):
    """A stylesheet font-size used to override the writer's 18pt prose."""
    editor.config.set("font_size", 24)
    editor.apply_typography()
    before = editor.text_edit.font().pointSize()

    editor.config.set("theme", "paper")
    editor.apply_theme()
    pump(20)

    assert editor.text_edit.font().pointSize() == before == 24


# =============================================================== settings
def test_apply_settings_propagates_everywhere(editor):
    editor.config.update(
        {
            "inactivity_timeout": 12.0,
            "deletion_mode": "line",
            "deletion_speed": 0.25,
            "auto_save_interval": 90,
            "undo_enabled": True,
        }
    )
    editor.apply_settings()

    assert editor.decay.timeout_seconds == 12.0
    assert editor.deletion_engine.mode is DeletionMode.LINE
    assert editor.deletion_engine.deletion_speed == 0.25
    assert editor.session_manager.auto_save_interval == 90
    assert editor.text_edit.isUndoRedoEnabled()


def test_header_sync_does_not_rewrite_the_timeout(qapp, config):
    """A custom timeout used to be silently replaced on the next launch.

    Inserting the custom entry shifted the combo's current index, which
    emitted currentIndexChanged and wrote the neighbour's value back.
    """
    from app.ui.editor import EditorWidget

    config.set("inactivity_timeout", 4.0)
    widget = EditorWidget(config)
    try:
        assert config.get("inactivity_timeout") == 4.0
        assert widget.decay.timeout_seconds == 4.0
    finally:
        widget.cleanup()
        widget.deleteLater()


def test_changing_the_mode_from_the_header_persists(editor):
    editor.mode_combo.setCurrentIndex(editor.mode_combo.findData("line"))
    assert editor.config.get("deletion_mode") == "line"
    assert editor.deletion_engine.mode is DeletionMode.LINE


# =============================================================== plumbing
def test_set_text_does_not_count_as_typing(editor, pump):
    editor.set_text("restored work from a previous session")
    pump(50)
    assert editor.session_manager.stats.characters_typed == 0
    assert editor.session_manager.stats.words == 6


def test_fullscreen_hides_the_chrome(editor):
    editor.toggle_fullscreen(True)
    assert not editor.header.isVisible()
    assert not editor.status_bar.isVisible()

    editor.toggle_fullscreen(False)
    assert editor.header.isVisibleTo(editor)


def test_cleanup_stops_every_timer(editor, pump):
    type_text(editor, "some words")
    editor.cleanup()
    pump(50)

    assert not editor.decay.is_running()
    assert not editor.deletion_engine.is_deleting
    assert not editor.session_manager.auto_save_timer.isActive()


def test_paragraph_focus_dims_other_blocks(editor, pump):
    editor.config.set("paragraph_focus", True)
    type_text(editor, "first paragraph\nsecond paragraph\nthird paragraph")
    pump(50)

    assert len(editor.text_edit.extraSelections()) == 2


def test_paragraph_focus_lifts_when_decay_looms(editor, pump):
    """You need to see the text when it is burning."""
    editor.config.set("paragraph_focus", True)
    type_text(editor, "first paragraph\nsecond paragraph")
    pump(50)
    assert editor.text_edit.extraSelections()

    pump(1200)
    assert editor.text_edit.extraSelections() == []
