from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6.QtGui import QIcon

from ..ml.pose_detector import PoseDetectionResult
from ..services.settings_service import SettingsService
from ..ui import tray as tray_module
from ..ui.dashboard import PostureDashboard

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class DummyScheduler:
    def schedule(self, name, interval_ms, callback) -> None:
        return None

    def single_shot(self, delay_ms, callback) -> None:
        return None

    def shutdown(self) -> None:
        return None


class DummyDetector:
    def __init__(self) -> None:
        self.reload_calls = 0

    def process_frame(self, frame):
        return frame, 0.0, None

    def reload(self) -> None:
        self.reload_calls += 1


class DummyCameraService:
    def __init__(self) -> None:
        self.reload_calls = 0
        self.latest_frame = None
        self.latest_score = 0.0
        self.latest_pose_results = None
        self.background = True
        self.seq = 0
        self.fixed_seq = None

    @contextmanager
    def pause_processing(self):
        yield

    def reload_settings(self) -> None:
        self.reload_calls += 1

    def start(self, callback=None, on_processed=None, on_failed=None) -> bool:
        return True

    def stop(self) -> None:
        return None

    def set_background(self, background: bool) -> None:
        self.background = background

    def get_latest(self):
        # Every poll sees a new frame unless a test pins the sequence number
        if self.fixed_seq is None:
            self.seq += 1
        return (
            self.fixed_seq or self.seq,
            self.latest_frame,
            self.latest_score,
            self.latest_pose_results,
        )


class DummyScoreService:
    def __init__(self) -> None:
        self.reload_calls = 0
        self.pause_calls = 0
        self.resume_calls = 0
        self.mark_absent_calls = 0
        self.added_scores = []
        self.current_streak_s = 0.0

    def reload(self, settings) -> None:
        self.reload_calls += 1

    def reset_session(self) -> None:
        return None

    def mark_absent(self) -> None:
        self.mark_absent_calls += 1

    def pause_session(self) -> None:
        self.pause_calls += 1

    def resume_session(self) -> None:
        self.resume_calls += 1

    def add_score(self, score: float) -> None:
        self.added_scores.append(score)

    def trend_points(self):
        return list(self.added_scores)

    def average_and_stats(self):
        latest = self.added_scores[-1] if self.added_scores else 0.0
        return latest, {
            "count": len(self.added_scores),
            "avg": latest,
            "min": latest,
            "max": latest,
            "duration_s": 0.0,
            "best_streak_s": 0.0,
            "current_streak_s": self.current_streak_s,
        }


class DummyNotificationService:
    def notify_interval_change(self, message: str) -> None:
        return None

    slumps = 0

    def notify_slump(self) -> None:
        self.slumps += 1

    snooze_remaining_s = 0.0

    def snooze(self, seconds: float) -> None:
        self.snooze_remaining_s = float(seconds)


def _seen_pose(seen=True, slumped=False, nudge=False):
    reading = {"seen": seen, "slumped": slumped, "nudge": nudge}
    return PoseDetectionResult(
        SimpleNamespace(pose_landmarks=True), None, 4 / 3, reading, [0.0] * 5
    )


def _build_tray(tmp_path, monkeypatch):
    monkeypatch.setattr(tray_module, "run_onboarding_if_needed", lambda settings: False)
    monkeypatch.setattr(tray_module, "create_score_icon", lambda *a, **k: QIcon())
    monkeypatch.setattr(
        tray_module.PostureTrackerTray, "_setup_signal_handling", lambda self: None
    )
    monkeypatch.setattr(
        tray_module.PostureTrackerTray, "setVisible", lambda self, visible: None
    )

    settings = SettingsService.for_testing(tmp_path / "tray_settings.ini")
    detector = DummyDetector()
    camera = DummyCameraService()
    scores = DummyScoreService()
    tray = tray_module.PostureTrackerTray(
        settings=settings,
        detector=detector,
        camera_service=camera,
        score_service=scores,
        notification_service=DummyNotificationService(),
        scheduler=DummyScheduler(),
        database=None,
    )
    return tray, settings, detector, camera, scores


def test_refresh_after_settings_change_syncs_database_logging(
    qapp, tmp_path, monkeypatch
):
    tray, settings, detector, camera, scores = _build_tray(tmp_path, monkeypatch)
    try:
        assert tray._database is None

        settings.update_runtime(enable_database_logging=True)
        tray._refresh_after_settings_change()

        assert tray._database is not None
        assert tray.export_action.isEnabled()
        assert detector.reload_calls == 2  # after onboarding, then settings
        assert camera.reload_calls == 1
        assert scores.reload_calls == 1

        settings.update_runtime(enable_database_logging=False)
        tray._refresh_after_settings_change()

        assert tray._database is None
        assert not tray.export_action.isEnabled()
    finally:
        if tray._database:
            tray._database.close()
        tray.hide()


def test_database_open_failure_disables_logging(qapp, tmp_path, monkeypatch):
    tray, settings, detector, camera, scores = _build_tray(tmp_path, monkeypatch)
    warning = MagicMock()
    monkeypatch.setattr(tray_module.QMessageBox, "warning", warning)
    database_factory = MagicMock()
    database_factory.from_settings.side_effect = (
        tray_module.DatabaseInitializationError("database unavailable")
    )
    monkeypatch.setattr(tray_module, "Database", database_factory)

    settings.update_runtime(enable_database_logging=True)
    tray._refresh_after_settings_change()

    warning.assert_called_once()
    assert tray._database is None
    assert not settings.runtime.enable_database_logging
    assert not tray.logging_toggle_action.isChecked()
    assert not tray.export_action.isEnabled()


def test_save_to_db_uses_elapsed_interval_for_scheduled_tracking():
    saved = []
    fake_db = SimpleNamespace(
        save_pose_data=lambda pose, score: saved.append((pose, score))
    )
    fake_tray = SimpleNamespace(
        _database=fake_db,
        _settings=SimpleNamespace(
            runtime=SimpleNamespace(db_write_interval_seconds=300)
        ),
        last_db_save=None,
    )
    bundle = SimpleNamespace(pose_landmarks="pose-landmarks")
    start = datetime(2026, 1, 1, 12, 0, 0)

    with pytest.MonkeyPatch.context() as monkeypatch:

        class FakeDateTime:
            _values = iter(
                (
                    start,
                    start + timedelta(seconds=120),
                    start + timedelta(seconds=301),
                )
            )

            @classmethod
            def now(cls):
                return next(cls._values)

        monkeypatch.setattr(tray_module, "datetime", FakeDateTime)
        tray_module.PostureTrackerTray._save_to_db(fake_tray, 80.0, bundle)
        tray_module.PostureTrackerTray._save_to_db(fake_tray, 81.0, bundle)
        tray_module.PostureTrackerTray._save_to_db(fake_tray, 82.0, bundle)

    assert saved == [("pose-landmarks", 80.0), ("pose-landmarks", 82.0)]


def test_failed_database_write_does_not_advance_save_cooldown():
    fake_tray = SimpleNamespace(
        _database=SimpleNamespace(save_pose_data=lambda pose, score: False),
        _settings=SimpleNamespace(
            runtime=SimpleNamespace(db_write_interval_seconds=300)
        ),
        last_db_save=None,
    )
    bundle = SimpleNamespace(pose_landmarks="pose-landmarks")

    tray_module.PostureTrackerTray._save_to_db(fake_tray, 80.0, bundle)

    assert fake_tray.last_db_save is None


def test_tracking_pauses_after_human_absence_grace_period(qapp, tmp_path, monkeypatch):
    tray, settings, detector, camera, scores = _build_tray(tmp_path, monkeypatch)
    camera.latest_frame = object()
    camera.latest_pose_results = None
    tray.tracking_enabled = True

    start = datetime(2026, 1, 1, 12, 0, 0)
    with pytest.MonkeyPatch.context() as patch_ctx:

        class FakeDateTime:
            _values = iter((start, start + timedelta(seconds=3)))

            @classmethod
            def now(cls):
                return next(cls._values)

        patch_ctx.setattr(tray_module, "datetime", FakeDateTime)
        tray._update_tracking()
        assert not tray._tracking_paused_for_absence
        tray._update_tracking()

    assert tray._tracking_paused_for_absence
    assert scores.mark_absent_calls == 2
    assert scores.pause_calls == 1
    assert tray.toolTip() == "Away from desk — tracking paused"


def test_tracking_resumes_when_human_returns(qapp, tmp_path, monkeypatch):
    tray, settings, detector, camera, scores = _build_tray(tmp_path, monkeypatch)
    tray.tracking_enabled = True
    tray._tracking_paused_for_absence = True
    tray._absence_started_at = datetime(2026, 1, 1, 12, 0, 0)
    tray._continuous_tracking_start = datetime(2026, 1, 1, 11, 0, 0)
    tray._break_reminder_sent = True
    tray.last_db_save = datetime(2026, 1, 1, 11, 55, 0)

    camera.latest_frame = object()
    camera.latest_score = 88.0
    camera.latest_pose_results = _seen_pose()

    resume_time = datetime(2026, 1, 1, 12, 5, 0)
    with pytest.MonkeyPatch.context() as patch_ctx:

        class FakeDateTime:
            @classmethod
            def now(cls):
                return resume_time

        patch_ctx.setattr(tray_module, "datetime", FakeDateTime)
        tray._update_tracking()

    assert not tray._tracking_paused_for_absence
    assert tray._absence_started_at is None
    assert scores.resume_calls == 1
    assert scores.added_scores == [88.0]
    assert tray.last_db_save is None
    assert tray._continuous_tracking_start == resume_time
    assert tray._break_reminder_sent is False


def test_selected_interval_is_loaded_and_persisted(qapp, tmp_path, monkeypatch):
    tray, settings, detector, camera, scores = _build_tray(tmp_path, monkeypatch)

    tray.set_interval(15)

    assert tray.tracking_interval == 15
    assert settings.runtime.selected_tracking_interval == 15
    tray.hide()


def test_cancelled_onboarding_keeps_automatic_schedule_idle(
    qapp, tmp_path, monkeypatch
):
    tray, settings, detector, camera, scores = _build_tray(tmp_path, monkeypatch)

    tray._check_interval()

    assert tray.last_tracking_time is None
    assert not tray.toggle_tracking_action.isEnabled()
    tray.hide()


def test_scheduled_stop_keeps_dashboard_with_countdown(qapp, tmp_path, monkeypatch):
    tray, settings, detector, camera, scores = _build_tray(tmp_path, monkeypatch)
    dashboard = PostureDashboard(78.0, "light")
    tray.video_window = dashboard
    tray.tracking_enabled = True
    tray.tracking_interval = 30
    tray.last_tracking_time = datetime.now()
    tray._auto_schedule_enabled = True

    tray._stop_interval_tracking()
    tray._check_interval()

    assert tray.video_window is dashboard
    assert tray.toggle_dashboard_action.isEnabled()
    assert dashboard.subtitle.text().startswith("Next scan in")
    dashboard.close()
    tray.video_window = None
    tray.hide()


def test_same_camera_frame_is_scored_only_once(qapp, tmp_path, monkeypatch):
    tray, settings, detector, camera, scores = _build_tray(tmp_path, monkeypatch)
    tray.tracking_enabled = True
    camera.fixed_seq = 7
    camera.latest_frame = object()
    camera.latest_score = 80.0
    camera.latest_pose_results = _seen_pose()

    tray._update_tracking()
    tray._update_tracking()

    assert scores.added_scores == [80.0]


def test_camera_runs_full_rate_only_while_dashboard_is_open(
    qapp, tmp_path, monkeypatch
):
    tray, settings, detector, camera, scores = _build_tray(tmp_path, monkeypatch)
    assert camera.background is True

    tray.toggle_dashboard()
    assert camera.background is False

    tray.toggle_dashboard()
    assert camera.background is True


def test_minimized_dashboard_drops_camera_to_background_rate(
    qapp, tmp_path, monkeypatch
):
    tray, settings, detector, camera, scores = _build_tray(tmp_path, monkeypatch)
    tray.toggle_dashboard()
    assert camera.background is False

    tray.video_window.showMinimized()
    qapp.processEvents()

    assert camera.background is True
    tray.toggle_dashboard()


def test_camera_failure_stops_tracking_and_shows_error(qapp, tmp_path, monkeypatch):
    tray, settings, detector, camera, scores = _build_tray(tmp_path, monkeypatch)
    messages = []
    monkeypatch.setattr(tray, "showMessage", lambda title, *a: messages.append(title))
    tray._start_tracking()
    tray.toggle_dashboard()
    assert tray.tracking_enabled

    tray.camera_failed.emit()

    assert not tray.tracking_enabled
    assert messages == ["Camera unavailable"]
    assert "Camera unavailable" in tray.video_window.subtitle.text()
    tray.toggle_dashboard()


def test_popover_reflects_tracking_state_and_snooze(qapp, tmp_path, monkeypatch):
    tray, settings, detector, camera, scores = _build_tray(tmp_path, monkeypatch)
    tray._refresh_popover()
    assert tray.popover.headline.text() == "Setup needed"  # onboarding skipped

    tray._onboarding_cancelled = False
    tray._refresh_popover()
    assert tray.popover.headline.text() == "Not tracking"
    assert tray.popover.tracking_button.text() == "Start tracking"

    tray._start_tracking()
    camera.latest_frame = object()
    camera.latest_score = 82.0
    camera.latest_pose_results = _seen_pose()
    tray._update_tracking()
    tray._refresh_popover()
    assert tray.popover.headline.text() == "Good posture"
    assert tray.popover.ring.score == 82.0
    assert tray.popover.tracking_button.text() == "Pause tracking"

    tray._toggle_snooze()
    tray._refresh_popover()
    assert tray.snooze_action.isChecked()
    assert "snoozed" in tray.popover.snooze_button.text()


def test_popover_opens_on_click_and_closes_on_second_click(qapp, tmp_path, monkeypatch):
    tray, settings, detector, camera, scores = _build_tray(tmp_path, monkeypatch)
    trigger = tray_module.QSystemTrayIcon.ActivationReason.Trigger

    tray._on_activated(trigger)
    assert tray.popover.isVisible()

    tray._on_activated(trigger)
    assert not tray.popover.isVisible()


def test_a_nudge_from_scoring_notifies_once(qapp, tmp_path, monkeypatch):
    tray, settings, detector, camera, scores = _build_tray(tmp_path, monkeypatch)
    tray._start_tracking()
    camera.latest_frame = object()
    camera.latest_score = 40.0

    camera.latest_pose_results = _seen_pose(slumped=True, nudge=True)
    tray._update_tracking()
    camera.latest_pose_results = _seen_pose(slumped=True)
    tray._update_tracking()

    assert tray._notifications.slumps == 1
    assert tray._last_icon_alert


def test_a_person_turned_away_is_absent_not_a_bad_score(qapp, tmp_path, monkeypatch):
    tray, settings, detector, camera, scores = _build_tray(tmp_path, monkeypatch)
    tray._start_tracking()
    camera.latest_frame = object()
    camera.latest_pose_results = _seen_pose(seen=False)

    tray._update_tracking()

    assert scores.added_scores == []
    assert scores.mark_absent_calls == 1
