"""Tests for session statistics and session goals.

These encode the honesty rules the 0.x stats broke: what you typed is
monotonic, what is on the page is not, and the app must never claim you
rescued a draft that it destroyed by itself.
"""

from __future__ import annotations

import pytest

from app.core.goals import GoalKind, SessionGoal
from app.core.session_manager import GoalSummary, SessionManager
from app.utils.history import HistoryStore


@pytest.fixture
def manager(qapp, isolated_data_dir):
    """A started session manager."""
    session = SessionManager(auto_save_interval=600, history=HistoryStore())
    session.start_session()
    yield session
    session.auto_save_timer.stop()
    session._heartbeat.stop()


# ---------------------------------------------------------------- typing
def test_typed_characters_are_counted(manager):
    manager.on_typed("hello")
    manager.on_typed("hello world")
    assert manager.stats.characters_typed == 11


def test_typed_characters_never_decrease(manager):
    """The core lie in 0.x: stats were read off the buffer, so decay
    reduced your 'words written' as it ate them."""
    manager.on_typed("a full sentence of prose")
    typed = manager.stats.characters_typed

    manager.on_decayed("a full sentence", " of prose")
    manager.on_decayed("", "a full sentence")

    assert manager.stats.characters_typed == typed
    assert manager.stats.words == 0


def test_words_lost_is_measured_against_the_peak(manager):
    manager.on_typed("one two three four five")
    manager.on_decayed("one two", " three four five")
    assert manager.stats.words == 2
    assert manager.stats.words_lost == 3


def test_characters_lost_accumulate(manager):
    manager.on_typed("abcdef")
    manager.on_decayed("abc", "def")
    manager.on_decayed("", "abc")
    assert manager.stats.characters_lost == 6


def test_deleting_then_retyping_does_not_double_count(manager):
    manager.on_typed("hello")
    manager.on_decayed("hel", "lo")
    manager.on_typed("hello")
    assert manager.stats.characters_typed == 7  # 5 typed, 2 retyped


# ----------------------------------------------------------------- runs
def test_runs_survived_only_counts_real_rescues(manager):
    """0.x incremented this from its own edits, so it climbed while the
    writer sat perfectly still."""
    manager.on_typed("some words")
    manager.on_decayed("some", " words")
    assert manager.stats.runs_survived == 0

    manager.on_run_survived()
    assert manager.stats.runs_survived == 1


def test_runs_lost_are_counted(manager):
    manager.on_run_lost()
    assert manager.stats.runs_lost == 1


# ------------------------------------------------------------------ wpm
def test_wpm_is_zero_before_meaningful_time(manager):
    manager.on_typed("a few words here")
    assert manager.stats.wpm == 0.0


def test_wpm_uses_active_time(manager):
    manager.on_typed("one two three four five six")
    manager.stats.active_time = 60.0
    manager._refresh_derived()
    assert manager.stats.wpm == pytest.approx(6.0)


# --------------------------------------------------------------- history
def test_an_empty_session_is_not_recorded(manager):
    """Opening and closing the app must not pad the streak."""
    assert manager.end_session() is None
    assert HistoryStore().records() == []


def test_a_real_session_is_recorded(manager):
    manager.on_typed("some genuine writing happened here")
    record = manager.end_session()

    assert record is not None
    assert record.words == 5
    assert HistoryStore().records()[0].characters_typed == record.characters_typed


def test_goal_details_are_stored_with_the_session(manager):
    manager.on_typed("words on the page")
    manager.end_session(goal=GoalSummary(kind="words", target=500, met=True))

    stored = HistoryStore().records()[0]
    assert stored.goal_kind == "words"
    assert stored.goal_target == 500
    assert stored.goal_met is True


def test_ending_twice_is_harmless(manager):
    manager.on_typed("text")
    manager.end_session()
    assert manager.end_session() is None


def test_restored_text_counts_as_words_not_typing(manager):
    """Restoring a recovery file must not inflate the typing count."""
    manager.on_text_replaced("a restored draft of five words")
    assert manager.stats.words == 6
    assert manager.stats.characters_typed == 0


# ---------------------------------------------------------------- goals
def test_no_goal_is_inactive():
    goal = SessionGoal()
    assert not goal.active
    assert not goal.locked
    assert goal.label() == "Free write"


def test_word_goal_tracks_progress():
    goal = SessionGoal(GoalKind.WORDS, 100)
    goal.update(words=25, elapsed_seconds=0)
    assert goal.fraction == pytest.approx(0.25)
    assert goal.label() == "25 / 100 words"


def test_minute_goal_tracks_elapsed_time():
    goal = SessionGoal(GoalKind.MINUTES, 10)
    goal.update(words=0, elapsed_seconds=300)
    assert goal.fraction == pytest.approx(0.5)


def test_reached_fires_once():
    goal = SessionGoal(GoalKind.WORDS, 10)
    fired = []
    goal.reached.connect(lambda: fired.append(1))

    goal.update(words=10, elapsed_seconds=0)
    goal.update(words=25, elapsed_seconds=0)

    assert fired == [1]
    assert goal.met


def test_progress_is_capped_at_one():
    goal = SessionGoal(GoalKind.WORDS, 10)
    goal.update(words=1000, elapsed_seconds=0)
    assert goal.fraction == 1.0


def test_hardcore_locks_until_the_goal_is_met():
    goal = SessionGoal(GoalKind.WORDS, 100, hardcore=True)
    assert goal.locked

    goal.update(words=100, elapsed_seconds=0)
    assert not goal.locked


def test_abandoning_unlocks_immediately():
    goal = SessionGoal(GoalKind.WORDS, 100, hardcore=True)
    assert goal.locked

    goal.abandon()
    assert not goal.locked
    assert not goal.active


def test_a_goal_without_hardcore_never_locks():
    goal = SessionGoal(GoalKind.WORDS, 100, hardcore=False)
    assert not goal.locked


def test_reset_starts_a_fresh_goal():
    goal = SessionGoal(GoalKind.WORDS, 10)
    goal.update(words=10, elapsed_seconds=0)
    assert goal.met

    goal.reset(kind=GoalKind.MINUTES, target=5)
    assert not goal.met
    assert goal.fraction == 0.0
    assert goal.kind is GoalKind.MINUTES


def test_goal_kind_parsing_falls_back_to_none():
    assert GoalKind.from_string("nonsense") is GoalKind.NONE
    assert GoalKind.from_string("words") is GoalKind.WORDS
