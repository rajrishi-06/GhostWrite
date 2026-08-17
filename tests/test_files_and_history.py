"""Tests for file handling and the session history store."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta

import pytest

from app.utils import paths
from app.utils.atomic import read_json, write_json_atomic, write_text_atomic
from app.utils.file_handler import FileHandler, slugify
from app.utils.history import HistoryStore, SessionRecord


# ------------------------------------------------------------- atomic io
def test_atomic_write_creates_parents(tmp_path):
    target = tmp_path / "deep" / "nested" / "file.txt"
    write_text_atomic(target, "content")
    assert target.read_text() == "content"


def test_atomic_write_leaves_no_temp_files(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    target = workspace / "file.txt"
    write_text_atomic(target, "content")
    assert [p.name for p in workspace.iterdir()] == ["file.txt"]


def test_atomic_write_preserves_the_old_file_on_failure(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    target = workspace / "file.txt"
    write_text_atomic(target, "original")

    class Unwritable:
        def __str__(self):
            raise RuntimeError("boom")

    with pytest.raises(TypeError):
        write_text_atomic(target, Unwritable())  # type: ignore[arg-type]

    assert target.read_text() == "original"
    assert not [p for p in workspace.iterdir() if p.name.endswith(".tmp")]


def test_read_json_tolerates_corruption(tmp_path):
    target = tmp_path / "broken.json"
    target.write_text("{{{not json")
    assert read_json(target, default={"ok": True}) == {"ok": True}


def test_read_json_tolerates_a_missing_file(tmp_path):
    assert read_json(tmp_path / "nope.json", default=42) == 42


def test_json_round_trips_unicode(tmp_path):
    target = tmp_path / "data.json"
    write_json_atomic(target, {"text": "naïve 日本語 🎈"})
    assert read_json(target)["text"] == "naïve 日本語 🎈"


# ------------------------------------------------------------ filenames
@pytest.mark.parametrize(
    "text, expected",
    [
        ("The night was warm", "the-night-was-warm"),
        ("", "untitled"),
        ("   ", "untitled"),
        ("!!!???", "untitled"),
    ],
)
def test_slugify(text, expected):
    assert slugify(text) == expected


def test_slugify_strips_path_separators():
    assert "/" not in slugify("a/b\\c")


def test_generated_filenames_are_descriptive(tmp_path):
    handler = FileHandler(tmp_path)
    name = handler.generate_filename(extension="md", text="The night was warm and still")
    assert name.endswith(".md")
    assert "the-night-was-warm" in name


# ---------------------------------------------------------------- saving
def test_save_writes_to_the_default_directory(tmp_path):
    handler = FileHandler(tmp_path / "out")
    path = handler.save_text("hello world")
    assert path.read_text() == "hello world"
    assert path.parent == tmp_path / "out"


def test_saving_twice_does_not_overwrite(tmp_path):
    handler = FileHandler(tmp_path)
    first = handler.save_text("first", filename="piece.md")
    second = handler.save_text("second", filename="piece.md")

    assert first != second
    assert first.read_text() == "first"
    assert second.read_text() == "second"


def test_export_adds_a_markdown_heading(tmp_path):
    handler = FileHandler(tmp_path)
    path = handler.export("body text", tmp_path / "out.md", title="A Title")
    assert path.read_text() == "# A Title\n\nbody text"


def test_export_leaves_plain_text_alone(tmp_path):
    handler = FileHandler(tmp_path)
    path = handler.export("body text", tmp_path / "out.txt", title="A Title")
    assert path.read_text() == "body text"


def test_round_trips_unicode(tmp_path):
    handler = FileHandler(tmp_path)
    text = "naïve café 日本語 🎈"
    assert handler.load_text(handler.save_text(text)) == text


# -------------------------------------------------------------- recovery
def test_recovery_round_trip(isolated_data_dir):
    handler = FileHandler(isolated_data_dir / "out")
    handler.save_recovery("unsaved work")
    assert handler.read_recovery() == "unsaved work"


def test_recovery_uses_a_single_rolling_file(isolated_data_dir):
    handler = FileHandler(isolated_data_dir / "out")
    handler.save_recovery("first")
    handler.save_recovery("second")

    assert handler.read_recovery() == "second"
    assert len(list(paths.sessions_dir().glob("recovery*"))) == 1


def test_blank_recovery_is_treated_as_absent(isolated_data_dir):
    handler = FileHandler(isolated_data_dir / "out")
    handler.save_recovery("   \n  ")
    assert handler.read_recovery() is None


def test_missing_recovery_returns_none(isolated_data_dir):
    assert FileHandler(isolated_data_dir / "out").read_recovery() is None


def test_clearing_recovery(isolated_data_dir):
    handler = FileHandler(isolated_data_dir / "out")
    handler.save_recovery("work")
    assert handler.clear_recovery() is True
    assert handler.read_recovery() is None


def test_snapshots_are_listed_newest_first(isolated_data_dir):
    handler = FileHandler(isolated_data_dir / "out")
    handler.save_recovery("work")
    handler.archive_snapshot("older")

    listing = handler.list_session_files()
    assert len(listing) == 2
    assert listing[0].modified >= listing[1].modified


# --------------------------------------------------------------- history
def _record(**overrides) -> SessionRecord:
    payload = {
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "ended_at": datetime.now().isoformat(timespec="seconds"),
        "words": 100,
        "active_time": 300.0,
        "wpm": 20.0,
        "longest_streak": 45.0,
    }
    payload.update(overrides)
    return SessionRecord(**payload)


def test_records_persist_across_instances(isolated_data_dir):
    HistoryStore().add(_record(words=250))
    assert HistoryStore().records()[0].words == 250


def test_summary_aggregates(isolated_data_dir):
    store = HistoryStore()
    store.add(_record(words=100, active_time=60.0, wpm=30.0))
    store.add(_record(words=250, active_time=120.0, wpm=45.0, words_lost=12))

    summary = store.summary()
    assert summary.total_sessions == 2
    assert summary.total_words == 350
    assert summary.total_words_lost == 12
    assert summary.total_time == 180.0
    assert summary.best_wpm == 45.0
    assert summary.best_session_words == 250


def test_best_streak_is_a_lifetime_high(isolated_data_dir):
    store = HistoryStore()
    store.add(_record(longest_streak=90.0))
    store.add(_record(longest_streak=30.0))
    assert HistoryStore().best_streak == 90.0


def test_day_streak_counts_consecutive_days(isolated_data_dir):
    store = HistoryStore()
    for offset in (0, 1, 2, 5):
        stamp = (datetime.now() - timedelta(days=offset)).isoformat(timespec="seconds")
        store.add(_record(started_at=stamp))

    assert store.summary().current_day_streak == 3


def test_day_streak_is_zero_after_a_gap(isolated_data_dir):
    store = HistoryStore()
    stamp = (datetime.now() - timedelta(days=4)).isoformat(timespec="seconds")
    store.add(_record(started_at=stamp))
    assert store.summary().current_day_streak == 0


def test_daily_words_covers_the_whole_window(isolated_data_dir):
    store = HistoryStore()
    store.add(_record(words=120))

    daily = store.daily_words(14)
    assert len(daily) == 14
    assert daily[-1] == (date.today(), 120)
    assert daily[0][1] == 0


def test_records_are_capped(isolated_data_dir, monkeypatch):
    import app.utils.history as history_module

    monkeypatch.setattr(history_module, "MAX_RECORDS", 5)
    store = HistoryStore()
    for index in range(12):
        store.add(_record(words=index))

    records = store.records()
    assert len(records) == 5
    assert records[-1].words == 11


def test_v1_history_is_read_without_loss(isolated_data_dir):
    paths.history_file().parent.mkdir(parents=True, exist_ok=True)
    paths.history_file().write_text(
        json.dumps(
            {"best_streak": 42.5, "last_session": "2025-01-01T10:00:00", "total_sessions": 7}
        )
    )

    store = HistoryStore()
    assert store.best_streak == 42.5
    assert store.summary().total_sessions == 7


def test_corrupt_history_does_not_crash(isolated_data_dir):
    paths.history_file().parent.mkdir(parents=True, exist_ok=True)
    paths.history_file().write_text("not json at all")
    assert HistoryStore().records() == []


def test_unreadable_entries_are_skipped(isolated_data_dir):
    paths.history_file().parent.mkdir(parents=True, exist_ok=True)
    paths.history_file().write_text(
        json.dumps({"version": 2, "sessions": [{"words": "lots"}, "not a dict", {"words": 5}]})
    )
    # The unparseable "lots" falls back to the field default rather than
    # taking the whole store down with it.
    records = HistoryStore().records()
    assert [r.words for r in records] == [0, 5]


def test_clear_empties_the_store(isolated_data_dir):
    store = HistoryStore()
    store.add(_record())
    store.clear()
    assert HistoryStore().records() == []


# -------------------------------------------------------------- migration
def test_legacy_data_is_migrated_once(tmp_path, monkeypatch):
    legacy = tmp_path / "checkout"
    (legacy / "app" / "assets" / "sessions").mkdir(parents=True)
    (legacy / "config.json").write_text(json.dumps({"font_size": 22}))
    (legacy / "app" / "assets" / "sessions" / "history.json").write_text(
        json.dumps({"best_streak": 12.0})
    )

    data_dir = tmp_path / "migrated-data"
    monkeypatch.setenv("GHOSTWRITE_DATA_DIR", str(data_dir))
    monkeypatch.chdir(legacy)

    migrated = paths.migrate_legacy_data()
    assert any("settings" in note for note in migrated)
    assert json.loads(paths.config_file().read_text())["font_size"] == 22
    assert HistoryStore().best_streak == 12.0


def test_migration_never_clobbers_newer_data(tmp_path, monkeypatch):
    legacy = tmp_path / "checkout"
    legacy.mkdir()
    (legacy / "config.json").write_text(json.dumps({"font_size": 22}))

    data_dir = tmp_path / "newer-data"
    data_dir.mkdir()
    monkeypatch.setenv("GHOSTWRITE_DATA_DIR", str(data_dir))
    monkeypatch.chdir(legacy)
    paths.config_file().write_text(json.dumps({"font_size": 33}))

    paths.migrate_legacy_data()
    assert json.loads(paths.config_file().read_text())["font_size"] == 33


def test_migration_is_silent_when_there_is_nothing_to_do(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert paths.migrate_legacy_data() == []


# ------------------------------------------------------ boolean round-trip
def test_stored_booleans_round_trip(isolated_data_dir):
    HistoryStore().add(_record(goal_kind="words", goal_target=500, goal_met=False))
    assert HistoryStore().records()[0].goal_met is False


@pytest.mark.parametrize("value, expected", [("false", False), ("true", True), (False, False)])
def test_string_booleans_in_history_are_parsed(isolated_data_dir, value, expected):
    """`bool("false")` is True, which read a missed goal back as a met one."""
    paths.history_file().parent.mkdir(parents=True, exist_ok=True)
    paths.history_file().write_text(
        json.dumps(
            {
                "version": 2,
                "sessions": [
                    {
                        "started_at": datetime.now().isoformat(timespec="seconds"),
                        "ended_at": datetime.now().isoformat(timespec="seconds"),
                        "goal_met": value,
                    }
                ],
            }
        )
    )
    assert HistoryStore().records()[0].goal_met is expected


def test_goals_met_is_not_inflated_by_string_booleans(isolated_data_dir):
    paths.history_file().parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().isoformat(timespec="seconds")
    paths.history_file().write_text(
        json.dumps(
            {
                "version": 2,
                "sessions": [
                    {"started_at": stamp, "ended_at": stamp, "goal_met": "false"},
                    {"started_at": stamp, "ended_at": stamp, "goal_met": "true"},
                ],
            }
        )
    )
    assert HistoryStore().summary().goals_met == 1
