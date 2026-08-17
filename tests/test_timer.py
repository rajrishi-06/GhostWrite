"""Tests for the decay countdown."""

from __future__ import annotations

import pytest

from app.core.timer import DecayController, DecayState


@pytest.fixture
def controller(qapp):
    """A controller with a short, test-friendly timeout."""
    return DecayController(timeout_seconds=0.5, warning_threshold=0.2)


def test_starts_idle(controller):
    assert controller.state is DecayState.IDLE
    assert not controller.is_running()
    assert controller.progress() == 0.0


def test_start_arms_the_countdown(controller):
    controller.start()
    assert controller.state is DecayState.SAFE
    assert controller.is_running()


def test_progresses_through_every_state(controller, pump):
    seen = []
    controller.state_changed.connect(seen.append)
    controller.start()
    pump(700)

    assert seen == [DecayState.SAFE, DecayState.WARNING, DecayState.DECAYING]


def test_expired_is_emitted_exactly_once(controller, pump):
    """The 0.x timer re-emitted its timeout ten times a second, forever."""
    fired = []
    controller.expired.connect(lambda: fired.append(1))
    controller.start()
    pump(900)

    assert fired == [1]


def test_warning_is_emitted_exactly_once(controller, pump):
    fired = []
    controller.warning.connect(lambda: fired.append(1))
    controller.start()
    pump(900)

    assert fired == [1]


def test_reset_returns_to_safe(controller, pump):
    controller.start()
    pump(300)
    controller.reset()

    assert controller.state is DecayState.SAFE
    assert controller.get_remaining_time() > 0.4


def test_reset_after_expiry_rearms(controller, pump):
    controller.start()
    pump(700)
    assert controller.state is DecayState.DECAYING

    controller.reset()
    assert controller.state is DecayState.SAFE

    fired = []
    controller.expired.connect(lambda: fired.append(1))
    pump(700)
    assert fired == [1], "a rescued countdown must be able to expire again"


def test_stop_disarms(controller, pump):
    controller.start()
    controller.stop()
    pump(700)

    assert controller.state is DecayState.IDLE
    assert not controller.is_running()


def test_pause_freezes_the_countdown(controller, pump):
    """Opening a dialog must not cost the writer a paragraph."""
    fired = []
    controller.expired.connect(lambda: fired.append(1))
    controller.start()
    controller.pause()
    pump(700)

    assert fired == []


def test_resume_gives_a_full_countdown(controller, pump):
    controller.start()
    pump(300)
    controller.pause()
    controller.resume()

    assert controller.get_remaining_time() > 0.4


def test_progress_is_bounded(controller, pump):
    controller.start()
    pump(900)
    assert controller.progress() == 1.0
    assert controller.get_remaining_time() == 0.0


def test_timing_is_measured_not_accumulated(controller, pump):
    """Elapsed time must come from a clock, not a per-tick increment.

    The old implementation added 0.1 per tick, so a busy event loop - which
    is exactly what fast typing produces - made the countdown run slow.
    """
    controller.start()
    pump(300)
    assert 0.25 <= controller.elapsed() <= 0.40


def test_set_timeout_restarts_the_countdown(controller, pump):
    controller.start()
    pump(300)
    controller.set_timeout(2.0)

    assert controller.timeout_seconds == 2.0
    assert controller.get_remaining_time() > 1.9


def test_timeout_is_never_zero(controller):
    controller.set_timeout(0.0)
    assert controller.timeout_seconds > 0.0


def test_warning_threshold_is_clamped_below_the_timeout(controller):
    controller.set_timeout(1.0)
    controller.set_warning_threshold(10.0)
    assert controller.warning_threshold <= 1.0
