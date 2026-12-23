from __future__ import annotations

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QLabel, QScrollArea

from ..services.settings_service import SettingsService, SettingsStore
from ..ui.dashboard import PostureDashboard
from ..ui.onboarding import CalibrationPage, OnboardingWizard
from ..ui.settings_dialog import SettingsDialog
from ..ui.theme import DARK, LIGHT


def test_settings_pages_fit_minimum_window_without_horizontal_scroll(qapp, tmp_path):
    settings = SettingsService.for_testing(tmp_path / "layout_settings.ini")
    dialog = SettingsDialog(settings)
    dialog.resize(dialog.minimumSize())
    dialog.show()
    qapp.processEvents()

    for index, (section, *_rest) in enumerate(dialog.SECTION_DEFS):
        dialog.section_stack.setCurrentIndex(index)
        qapp.processEvents()
        scroll = dialog.section_stack.currentWidget()
        assert isinstance(scroll, QScrollArea)
        assert scroll.horizontalScrollBar().maximum() == 0, section

    dialog.close()


def test_settings_theme_preview_updates_entire_dialog(qapp, tmp_path):
    settings = SettingsService.for_testing(tmp_path / "theme_settings.ini")
    dialog = SettingsDialog(settings)

    dialog.theme_combo.setCurrentIndex(dialog.theme_combo.findData("dark"))

    assert DARK.canvas in dialog.styleSheet()


def test_dashboard_breakdown_remains_readable_at_minimum_size(qapp):
    dashboard = PostureDashboard("light")
    dashboard.resize(dashboard.minimumSize())
    dashboard.show()
    qapp.processEvents()

    rows = list(dashboard.component_rows.values())
    assert len(rows) == 5
    assert all(row.width() >= 150 and row.height() >= 38 for row in rows)
    assert dashboard.video_view.width() >= 320
    assert not dashboard.video_view.geometry().intersects(
        dashboard.sparkline.geometry()
    )

    dashboard.close()


def test_dashboard_highlights_worst_component_and_coaches_on_it(qapp):
    dashboard = PostureDashboard("light")
    # head height, lean, neck, shoulders, head level: units from the baseline
    dashboard.update_score(50.0, [1.0, 0.0, 5.0, 0.5, -3.0], None)

    assert dashboard.component_rows["neck"].flagged
    assert not dashboard.component_rows["head_level"].flagged  # flagged is the worst
    assert "head back" in dashboard.feedback_label.text()
    dashboard.close()


def test_dashboard_makes_paused_and_tracking_states_visible(qapp):
    dashboard = PostureDashboard("light")

    dashboard.set_tracking_state("paused")

    assert dashboard.video_overlay.isVisible() is False
    dashboard.show()
    qapp.processEvents()
    assert dashboard.video_overlay.isVisible()
    assert "Paused" in dashboard.subtitle.text()

    dashboard.set_tracking_state("tracking")
    assert not dashboard.video_overlay.isVisible()
    assert dashboard.subtitle.text() == "Tracking posture"
    dashboard.close()


def test_calibration_progress_reports_detection_state(qapp, tmp_path):
    settings = SettingsService.for_testing(tmp_path / "calibration_progress.ini")
    page = CalibrationPage(settings)

    page._update_progress(50, 3, "Move back so both shoulders are in view")

    assert page.progress_bar.value() == 50
    assert "3s remaining" in page.status_label.text()
    assert "shoulders" in page.status_label.text()


def test_framing_hint_requires_head_and_shoulders_in_view():
    import numpy as np

    from ..ml.mediapipe_compat import PoseLandmark
    from ..ui.onboarding import framing_hint

    points = np.full((33, 3), 0.5)
    points[PoseLandmark.LEFT_EAR, :2] = (0.55, 0.3)
    points[PoseLandmark.RIGHT_EAR, :2] = (0.45, 0.3)
    points[PoseLandmark.LEFT_SHOULDER, :2] = (0.7, 0.6)
    points[PoseLandmark.RIGHT_SHOULDER, :2] = (0.3, 0.6)
    assert framing_hint(points) == ""
    assert "Looking for you" in framing_hint(None)

    points[PoseLandmark.LEFT_SHOULDER, 0] = 1.08
    assert "shoulders" in framing_hint(points)
    points[PoseLandmark.LEFT_SHOULDER, 0] = 0.7
    points[PoseLandmark.LEFT_EAR, 1] = -0.02
    assert "head" in framing_hint(points)


def test_calibration_start_waits_for_good_framing(qapp, tmp_path):
    settings = SettingsService.for_testing(tmp_path / "calibration_framing.ini")
    page = CalibrationPage(settings)

    page.preview.framing_changed.emit("Move back so both shoulders are in view")
    assert not page.start_button.isEnabled()
    assert "shoulders" in page.status_label.text()
    page.preview.framing_changed.emit("")
    assert page.start_button.isEnabled()


def test_settings_camera_picker_only_shows_verified_ids(qapp, tmp_path):
    settings = SettingsService.for_testing(tmp_path / "camera_picker.ini")
    dialog = SettingsDialog(settings, available_camera_ids=[0, 2])

    assert [dialog.camera_combo.itemData(i) for i in range(2)] == [0, 2]
    assert dialog.camera_combo.count() == 2
    dialog.close()


def test_onboarding_has_visible_brand_asset(qapp, tmp_path):
    settings = SettingsService.for_testing(tmp_path / "onboarding_layout.ini")
    wizard = OnboardingWizard(settings)

    pixmaps = [
        label.pixmap()
        for label in wizard.welcome_page.findChildren(QLabel)
        if label.pixmap() is not None
    ]
    assert pixmaps and not pixmaps[0].isNull()

    wizard.close()


def test_invalid_saved_theme_falls_back_to_system(tmp_path):
    qsettings = QSettings(
        str(tmp_path / "invalid_theme.ini"), QSettings.Format.IniFormat
    )
    qsettings.setValue("profile/preferred_theme", "neon")

    store = SettingsStore(qsettings=qsettings, migrate_legacy=False)

    assert store.profile.preferred_theme == "system"


def test_settings_camera_list_fills_in_after_background_detection(qapp, tmp_path):
    settings = SettingsService.for_testing(tmp_path / "camera_async.ini")
    dialog = SettingsDialog(settings)
    assert "Detecting cameras" in dialog.camera_help_label.text()

    dialog.set_available_cameras([0, 1])

    assert [dialog.camera_combo.itemData(i) for i in range(2)] == [0, 1]
    assert dialog.camera_combo.currentData() == 0
    assert "Detecting" not in dialog.camera_help_label.text()
    dialog.close()


def test_video_frames_head_and_shoulders_then_eases_back_out(qapp):
    import numpy as np

    from ..ui.dashboard import VideoView

    view = VideoView()
    view.resize(640, 360)
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    points = np.full((33, 3), 0.5)
    points[[7, 8], 1] = 0.40  # ears
    points[[11, 12], 1] = 0.50  # shoulders: neck = 0.1 of the frame
    points[[11, 12], 0] = (0.45, 0.55)

    view.set_frame(frame, points)
    framed = view._crop
    assert framed.height() == pytest.approx(0.5 * 720)  # min zoom (4.5 * 0.1 < 0.5)
    assert framed.width() / framed.height() == pytest.approx(640 / 360)
    assert 0 <= framed.left() and framed.right() <= 1280

    for _ in range(30):  # nobody detected for a while
        view._crop_at -= 0.2
        view.set_frame(frame)
    assert view._crop.height() == pytest.approx(720, rel=0.02)


def test_resolution_presets_keep_custom_value(qapp, tmp_path):
    from ..services.settings_service import SettingsService
    from ..ui.settings_dialog import SettingsDialog

    settings = SettingsService.for_testing(tmp_path / "settings.ini")
    settings.update_runtime(frame_width=800, frame_height=600)
    dialog = SettingsDialog(settings)
    assert dialog.resolution_combo.currentData() == (800, 600)
    dialog.resolution_combo.setCurrentIndex(1)
    assert dialog.resolution_combo.currentData() == (1280, 720)


def _calibrate(page, samples):
    page.preview.start = lambda: None  # no camera in tests
    page._begin_calibration()
    for sample in samples:
        page.preview.sampled.emit(sample)
    page._finish_calibration()


def _sample(ear_y=0.3, left_shoulder_x=0.7):
    import numpy as np

    from ..ml.pose_detector import PoseDetectionResult

    points = np.full((33, 3), 0.5)
    points[:, 2] = 1.0
    points[[7, 8, 11, 12], :2] = [
        (0.55, ear_y),
        (0.45, ear_y),
        (left_shoulder_x, 0.7),
        (0.3, 0.7),
    ]
    return PoseDetectionResult(None, points, 4 / 3)


def test_calibration_uses_only_well_framed_samples(qapp, tmp_path):
    page = CalibrationPage(SettingsService.for_testing(tmp_path / "c.ini"))
    cut_off = _sample(left_shoulder_x=1.1)
    _calibrate(page, [_sample()] * 20 + [cut_off] * 9 + [None])

    assert page.baseline().width == pytest.approx(0.4 * 4 / 3)
    assert page.isComplete() and page.start_button.isEnabled()


@pytest.mark.parametrize(
    "samples, reason",
    [
        ([_sample] * 5, "couldn't see"),
        ([lambda i=i: _sample(ear_y=0.2 + i * 0.01) for i in range(20)], "moving"),
    ],
)
def test_calibration_says_why_it_failed(qapp, tmp_path, samples, reason):
    page = CalibrationPage(SettingsService.for_testing(tmp_path / "c.ini"))
    _calibrate(page, [make() for make in samples])

    assert not page.isComplete()
    assert reason in page.results_label.text()


@pytest.mark.parametrize("theme, colors", [("dark", DARK), ("light", LIGHT)])
def test_onboarding_pages_follow_the_chosen_theme(qapp, tmp_path, theme, colors):
    settings = SettingsService.for_testing(tmp_path / "wizard_theme.ini")
    settings.update_profile(preferred_theme=theme)
    wizard = OnboardingWizard(settings)
    wizard.show()
    qapp.processEvents()

    corner = wizard.grab().toImage().pixelColor(wizard.welcome_page.pos())
    assert corner.name() == colors.canvas
    wizard.reject()


def test_settings_theme_reaches_native_controls(qapp, tmp_path, monkeypatch):
    # The offscreen platform ignores colour schemes, so check what is asked for.
    asked = []
    monkeypatch.setattr(
        "batesposture.ui.settings_dialog.use_color_scheme", asked.append
    )
    dialog = SettingsDialog(SettingsService.for_testing(tmp_path / "native.ini"))
    dialog.theme_combo.setCurrentIndex(dialog.theme_combo.findData("dark"))
    assert asked == ["system", "dark"]
    dialog.close()
