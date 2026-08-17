"""Persistent record of every writing session.

The 0.x app remembered a single number (``best_streak``) and threw
everything else away at exit. Keeping a small rolling log of sessions costs
almost nothing and turns the app from a toy into something you can measure
progress with: streak calendars, weekly word counts, personal bests.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from app.utils import paths
from app.utils.atomic import read_json, write_json_atomic
from app.utils.coerce import to_bool
from app.utils.logging_setup import get_logger

log = get_logger("history")

SCHEMA_VERSION = 2
MAX_RECORDS = 500


@dataclass
class SessionRecord:
    """One completed writing session."""

    started_at: str
    ended_at: str
    duration: float = 0.0
    active_time: float = 0.0
    words: int = 0
    words_lost: int = 0
    characters_typed: int = 0
    wpm: float = 0.0
    longest_streak: float = 0.0
    runs_survived: int = 0
    goal_kind: str = "none"
    goal_target: int = 0
    goal_met: bool = False

    @property
    def started(self) -> datetime:
        try:
            return datetime.fromisoformat(self.started_at)
        except ValueError:
            return datetime.now()

    @property
    def day(self) -> date:
        return self.started.date()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> SessionRecord:
        """Build a record from stored JSON, tolerating missing/extra fields."""
        known = {key: payload.get(key) for key in cls.__dataclass_fields__ if key in payload}
        record = cls(
            started_at=str(known.pop("started_at", "") or datetime.now().isoformat()),
            ended_at=str(known.pop("ended_at", "") or datetime.now().isoformat()),
        )
        for key, value in known.items():
            current = getattr(record, key)
            expected = type(current)
            try:
                # bool is handled separately: bool("false") is True, which
                # would flip a stored goal_met the wrong way on read.
                if expected is bool:
                    setattr(record, key, to_bool(value, default=current))
                else:
                    setattr(record, key, expected(value))
            except (TypeError, ValueError):
                continue
        return record


@dataclass
class HistorySummary:
    """Aggregated lifetime statistics."""

    total_sessions: int = 0
    total_words: int = 0
    total_words_lost: int = 0
    total_time: float = 0.0
    best_streak: float = 0.0
    best_wpm: float = 0.0
    best_session_words: int = 0
    goals_met: int = 0
    current_day_streak: int = 0
    days_written: int = 0
    recent: list[SessionRecord] = field(default_factory=list)


class HistoryStore:
    """Append-only session log with lifetime aggregates."""

    def __init__(self, path: str | Path | None = None):
        """
        Args:
            path: Override for the history file location.
        """
        self.path = Path(path) if path else paths.history_file()
        self._data = self._load()

    # ------------------------------------------------------------------ io
    def _load(self) -> dict[str, Any]:
        raw = read_json(self.path)

        if not isinstance(raw, dict):
            return {"version": SCHEMA_VERSION, "best_streak": 0.0, "sessions": []}

        # v1 stored only {"best_streak", "last_session", "total_sessions"}.
        sessions = raw.get("sessions")
        if not isinstance(sessions, list):
            sessions = []

        return {
            "version": SCHEMA_VERSION,
            "best_streak": float(raw.get("best_streak", 0.0) or 0.0),
            "legacy_sessions": int(raw.get("total_sessions", 0) or 0),
            "sessions": sessions,
        }

    def _save(self) -> None:
        try:
            write_json_atomic(self.path, self._data)
        except OSError as error:
            log.error("Could not write history to %s: %s", self.path, error)

    # -------------------------------------------------------------- records
    def records(self) -> list[SessionRecord]:
        """Return all stored sessions, oldest first."""
        out: list[SessionRecord] = []
        for payload in self._data.get("sessions", []):
            if isinstance(payload, dict):
                try:
                    out.append(SessionRecord.from_dict(payload))
                except Exception:  # pragma: no cover - defensive
                    log.debug("Skipping unreadable history entry")
        return out

    def add(self, record: SessionRecord) -> None:
        """Store a completed session and update the lifetime best streak."""
        sessions = self._data.setdefault("sessions", [])
        sessions.append(record.to_dict())
        if len(sessions) > MAX_RECORDS:
            del sessions[: len(sessions) - MAX_RECORDS]

        self._data["best_streak"] = max(
            float(self._data.get("best_streak", 0.0)), record.longest_streak
        )
        self._save()

    @property
    def best_streak(self) -> float:
        """Longest continuous typing run ever recorded, in seconds."""
        return float(self._data.get("best_streak", 0.0))

    # ------------------------------------------------------------- summary
    def summary(self) -> HistorySummary:
        """Aggregate every stored session into lifetime statistics."""
        records = self.records()
        summary = HistorySummary(
            total_sessions=len(records) + int(self._data.get("legacy_sessions", 0)),
            best_streak=self.best_streak,
            recent=records[-30:][::-1],
        )

        days: set[date] = set()
        for record in records:
            summary.total_words += record.words
            summary.total_words_lost += record.words_lost
            summary.total_time += record.active_time
            summary.best_wpm = max(summary.best_wpm, record.wpm)
            summary.best_session_words = max(summary.best_session_words, record.words)
            summary.goals_met += int(record.goal_met)
            days.add(record.day)

        summary.days_written = len(days)
        summary.current_day_streak = self._day_streak(days)
        return summary

    @staticmethod
    def _day_streak(days: set[date]) -> int:
        """Count consecutive days written, ending today or yesterday."""
        if not days:
            return 0

        today = date.today()
        cursor = today if today in days else today - timedelta(days=1)
        if cursor not in days:
            return 0

        streak = 0
        while cursor in days:
            streak += 1
            cursor -= timedelta(days=1)
        return streak

    def daily_words(self, days: int = 14) -> list[tuple[date, int]]:
        """Return ``(day, words)`` for the last ``days`` days, oldest first."""
        totals: dict[date, int] = {}
        for record in self.records():
            totals[record.day] = totals.get(record.day, 0) + record.words

        today = date.today()
        return [
            (today - timedelta(days=offset), totals.get(today - timedelta(days=offset), 0))
            for offset in range(days - 1, -1, -1)
        ]

    def clear(self) -> None:
        """Erase all stored history."""
        self._data = {"version": SCHEMA_VERSION, "best_streak": 0.0, "sessions": []}
        self._save()
