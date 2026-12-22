"""Integration tests for the camera → scoring pipeline."""

from __future__ import annotations

from unittest.mock import patch

import numpy as np
import pytest

from ..data.database import Database
from ..services.score_service import ScoreService
from ..services.settings_service import (
    SettingsService,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def settings(tmp_path):
    svc = SettingsService.for_testing(tmp_path / "settings.ini")
    svc.update_runtime(notifications_enabled=True, focus_mode_enabled=False)
    return svc


@pytest.fixture
def score_service(settings):
    svc = ScoreService(settings)
    svc.reset_session()
    return svc


@pytest.fixture
def db(tmp_path, settings):
    manager = Database(str(tmp_path / "test.db"), settings.get_posture_landmarks())
    yield manager
    manager.close()


# ---------------------------------------------------------------------------
# 1. Score accumulation
# ---------------------------------------------------------------------------


def test_score_service_accumulates_scores(score_service):
    """ScoreService.average() should converge toward the submitted values."""
    for _ in range(10):
        score_service.add_score(80.0)

    avg = score_service.average()
    assert 70.0 <= avg <= 90.0, f"Expected ~80, got {avg}"


def test_score_service_returns_zero_when_empty(score_service):
    assert score_service.average() == 0.0


# ---------------------------------------------------------------------------
# 2. Settings reload propagates to ScoreService
# ---------------------------------------------------------------------------


def test_settings_reload_resizes_buffer(settings, score_service):
    for _ in range(5):
        score_service.add_score(75.0)

    settings.update_ml(score_buffer_size=200)
    score_service.reload(settings)
    # Buffer was resized; existing scores are cleared
    assert score_service.average() == 0.0


# ---------------------------------------------------------------------------
# 3. Absence handling — mark_absent() must not pollute the score buffer
# ---------------------------------------------------------------------------


def test_mark_absent_does_not_add_scores(score_service):
    """mark_absent() must leave the rolling buffer untouched."""
    for _ in range(5):
        score_service.add_score(80.0)
    avg_before = score_service.average()

    for _ in range(10):
        score_service.mark_absent()

    avg_after = score_service.average()
    assert avg_after == pytest.approx(avg_before, abs=1.0)


def test_mark_absent_breaks_streak(score_service):
    """A good-posture streak must be ended by an absence so time away never inflates it."""
    with patch("batesposture.services.score_service.monotonic", return_value=1000.0):
        for _ in range(10):
            score_service.add_score(90.0)

    with patch("batesposture.services.score_service.monotonic", return_value=1010.0):
        assert score_service.current_streak_s > 0.0
        score_service.mark_absent()
    assert score_service.current_streak_s == 0.0


def test_mark_absent_saves_best_streak(score_service):
    """best_streak_s must capture the streak that was broken by absence."""
    with patch("batesposture.services.score_service.monotonic", return_value=1000.0):
        for _ in range(10):
            score_service.add_score(90.0)

    with patch("batesposture.services.score_service.monotonic", return_value=1010.0):
        streak_before = score_service.current_streak_s
        score_service.mark_absent()
    assert score_service.best_streak_s >= streak_before


def test_mark_absent_idempotent_when_no_streak(score_service):
    """Calling mark_absent() repeatedly without a streak must not raise."""
    for _ in range(5):
        score_service.mark_absent()
    assert score_service.current_streak_s == 0.0


def test_pause_session_excludes_absence_from_duration(settings):
    score_service = ScoreService(settings)
    with patch(
        "batesposture.services.score_service.monotonic",
        side_effect=[0.0, 1.0, 6.0, 11.0, 12.0, 15.0],
    ):
        score_service.reset_session()
        score_service.add_score(50.0)
        score_service.pause_session()
        paused_stats = score_service.session_stats()
        score_service.resume_session()
        resumed_stats = score_service.session_stats()

    assert paused_stats["duration_s"] == pytest.approx(6.0)
    assert resumed_stats["duration_s"] == pytest.approx(9.0)


# ---------------------------------------------------------------------------
# 4. Thread safety: concurrent add_score calls don't corrupt state
# ---------------------------------------------------------------------------


def test_score_service_thread_safety(score_service):
    """Hammering add_score from multiple threads should not raise or corrupt data."""
    import threading

    errors: list[Exception] = []

    def _worker():
        try:
            for _ in range(100):
                score_service.add_score(float(np.random.uniform(0, 100)))
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=_worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f"Thread safety errors: {errors}"
    stats = score_service.session_stats()
    assert stats["count"] > 0


# ---------------------------------------------------------------------------
# 5. Dashboard history round-trip through Database
# ---------------------------------------------------------------------------


def test_dashboard_history_persists_and_reloads(db):
    pairs = [(1000.0 + i, float(50 + i)) for i in range(10)]
    db.save_dashboard_history(pairs)
    loaded = db.load_dashboard_history()
    assert len(loaded) == 10
    assert loaded[0] == pytest.approx((1000.0, 50.0))
    assert loaded[-1] == pytest.approx((1009.0, 59.0))


def test_dashboard_history_limit(db):
    pairs = [(float(i), float(i)) for i in range(200)]
    db.save_dashboard_history(pairs)
    loaded = db.load_dashboard_history(limit=50)
    assert len(loaded) == 50
    # Should be the most-recent 50 entries
    assert loaded[0][0] == pytest.approx(150.0)


def test_dashboard_history_empty_db(db):
    assert db.load_dashboard_history() == []
