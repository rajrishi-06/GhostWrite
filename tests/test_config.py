"""Tests for settings loading, validation and persistence."""

from __future__ import annotations

import json

import pytest

from app.utils import paths
from app.utils.config import DEFAULT_CONFIG, SCHEMA, Config, Setting


def test_first_run_writes_a_default_file(isolated_data_dir):
    config = Config()
    assert config.config_path.exists()
    assert config.get("theme") == DEFAULT_CONFIG["theme"]


def test_values_round_trip(isolated_data_dir):
    Config().set("font_size", 24)
    assert Config().get("font_size") == 24


def test_unknown_keys_are_dropped(isolated_data_dir):
    paths.config_file().write_text(json.dumps({"nonsense": 1, "font_size": 20}))
    config = Config()
    assert config.get("font_size") == 20
    assert "nonsense" not in config.settings


def test_setting_an_unknown_key_is_refused(config):
    assert config.set("not_a_setting", 5) is None
    assert "not_a_setting" not in config.settings


@pytest.mark.parametrize(
    "key, value, expected",
    [
        ("font_size", 9999, SCHEMA["font_size"].maximum),
        ("font_size", -5, SCHEMA["font_size"].minimum),
        ("inactivity_timeout", 0.0, SCHEMA["inactivity_timeout"].minimum),
        ("deletion_speed", 100.0, SCHEMA["deletion_speed"].maximum),
        ("sound_volume", 5.0, 1.0),
    ],
)
def test_out_of_range_values_are_clamped(config, key, value, expected):
    assert config.set(key, value) == expected


def test_invalid_choices_fall_back_to_the_default(config):
    assert config.set("theme", "chartreuse") == DEFAULT_CONFIG["theme"]
    assert config.set("deletion_mode", "explode") == DEFAULT_CONFIG["deletion_mode"]


def test_unparseable_values_fall_back_to_the_default(config):
    assert config.set("font_size", "not a number") == DEFAULT_CONFIG["font_size"]


def test_corrupt_file_falls_back_to_defaults(isolated_data_dir):
    paths.config_file().write_text("{ this is not json")
    assert Config().get("theme") == DEFAULT_CONFIG["theme"]


def test_non_object_file_falls_back_to_defaults(isolated_data_dir):
    paths.config_file().write_text("[1, 2, 3]")
    assert Config().get("theme") == DEFAULT_CONFIG["theme"]


def test_missing_keys_are_filled_from_defaults(isolated_data_dir):
    paths.config_file().write_text(json.dumps({"font_size": 20}))
    config = Config()
    assert config.get("theme") == DEFAULT_CONFIG["theme"]
    assert set(config.settings) == set(DEFAULT_CONFIG)


def test_legacy_theme_names_are_migrated(isolated_data_dir):
    paths.config_file().write_text(json.dumps({"theme": "dark"}))
    assert Config().get("theme") == "midnight"

    paths.config_file().write_text(json.dumps({"theme": "light"}))
    assert Config().get("theme") == "paper"


def test_retired_keys_are_ignored(isolated_data_dir):
    paths.config_file().write_text(json.dumps({"fullscreen_mode": True}))
    assert "fullscreen_mode" not in Config().settings


def test_batch_writes_once(config, monkeypatch):
    """The timeout control used to rewrite the file on every drag event."""
    writes = []
    monkeypatch.setattr(config, "_write", lambda settings: writes.append(1))

    with config.batch():
        config.set("font_size", 20)
        config.set("line_height", 1.8)
        config.set("measure", 80)

    assert len(writes) == 1


def test_batch_flushes_even_when_the_body_raises(config, monkeypatch):
    writes = []
    monkeypatch.setattr(config, "_write", lambda settings: writes.append(1))

    with pytest.raises(RuntimeError), config.batch():
        config.set("font_size", 20)
        raise RuntimeError("boom")

    assert len(writes) == 1


def test_reset_restores_every_default(config):
    config.set("font_size", 30)
    config.set("theme", "sepia")
    config.reset_to_defaults()
    assert config.settings == DEFAULT_CONFIG


def test_listeners_are_notified(config):
    seen = []
    config.on_change(lambda key, value: seen.append((key, value)))
    config.set("font_size", 22)
    assert ("font_size", 22) in seen


def test_a_broken_listener_does_not_break_saving(config):
    config.on_change(lambda key, value: 1 / 0)
    config.set("font_size", 22)
    assert Config().get("font_size") == 22


def test_writes_are_atomic(config, isolated_data_dir):
    """No stray temp files may be left behind."""
    config.set("font_size", 21)
    leftovers = [p for p in isolated_data_dir.iterdir() if p.name.endswith(".tmp")]
    assert leftovers == []


def test_setting_coercion_handles_booleans():
    setting = Setting(True, bool)
    assert setting.coerce(0) is False
    assert setting.coerce("yes") is True


def test_every_default_is_valid_under_its_own_schema():
    for key, setting in SCHEMA.items():
        assert setting.coerce(setting.default) == setting.default, key


# --------------------------------------------------------- boolean parsing
@pytest.mark.parametrize("value", ["false", "False", "FALSE", "no", "off", "0", "n", ""])
def test_falsey_strings_turn_a_setting_off(config, value):
    """`bool("false")` is True, so hand-editing a setting off turned it on."""
    config.settings["sound_enabled"] = True
    assert config.set("sound_enabled", value) is False


@pytest.mark.parametrize("value", ["true", "True", "yes", "on", "1", "y"])
def test_truthy_strings_turn_a_setting_on(config, value):
    assert config.set("sound_enabled", value) is True


def test_real_booleans_still_pass_through(config):
    assert config.set("sound_enabled", False) is False
    assert config.set("sound_enabled", True) is True


def test_an_unreadable_boolean_falls_back_to_the_default(config):
    # "maybe" carries no intent; guessing either way would be worse.
    assert config.set("undo_enabled", "maybe") is DEFAULT_CONFIG["undo_enabled"]


def test_falsey_booleans_survive_a_reload(isolated_data_dir):
    """The end-to-end version: hand-edit the file, reopen the app."""
    paths.config_file().write_text(json.dumps({"sound_enabled": "false", "undo_enabled": "0"}))
    config = Config()
    assert config.get("sound_enabled") is False
    assert config.get("undo_enabled") is False
