import logging
import os
import sys
from types import ModuleType

# MediaPipe imports matplotlib for plots this app never draws. Packaged, that rebuilt
# a font cache for several seconds on every launch, so the apps leave it out.
sys.modules["matplotlib"] = ModuleType("matplotlib")
sys.modules["matplotlib.pyplot"] = sys.modules["matplotlib"].pyplot = ModuleType(
    "pyplot"
)

from batesposture.main import main  # noqa: E402


class StandInCamera:
    """A camera that sees an empty room, so checks never turn on a real one."""

    def __init__(self, *_):
        pass

    def isOpened(self):  # noqa: N802 - OpenCV's name
        return True

    def read(self):
        import numpy as np

        return True, np.zeros((480, 640, 3), np.uint8)

    def set(self, *_):
        return True

    def release(self):
        pass


def self_check() -> None:
    """Start the real app and use every screen, with a stand-in camera."""
    import tempfile
    import time
    from dataclasses import asdict
    from pathlib import Path

    import cv2
    import numpy as np
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from batesposture import application
    from batesposture import main as main_module
    from batesposture.ml import pose_detector
    from batesposture.ml.scoring import calibrate
    from batesposture.services import platform_notification
    from batesposture.services.settings_service import SettingsService
    from batesposture.ui.onboarding import OnboardingWizard

    if sys.platform == "win32":
        import plyer.platforms.win.notification  # noqa: F401

    errors = []  # Qt prints an error raised in a slot, then carries on
    sys.excepthook = lambda *error: (errors.append(error), sys.__excepthook__(*error))

    assert cv2.videoio_registry.getCameraBackends(), "no camera support"
    if bundle := getattr(sys, "_MEIPASS", None):
        model = pose_detector._model_path(1)
        assert model.startswith(bundle), "no bundled model"

    points = np.full((33, 3), 0.5)
    points[[7, 8, 11, 12], :2] = [(0.55, 0.3), (0.45, 0.3), (0.7, 0.7), (0.3, 0.7)]
    person = pose_detector.PoseDetectionResult(None, points, 4 / 3)
    folder = Path(tempfile.mkdtemp())
    settings = SettingsService.for_testing(folder / "settings.ini")
    settings.update_profile(baseline=asdict(calibrate([person.keypoints] * 30, 4 / 3)))

    cv2.VideoCapture = StandInCamera
    application.SettingsService = lambda: settings
    main_module.get_app_data_dir = lambda: folder
    platform_notification.send_notification = lambda *_: None

    def pump(seconds, until=lambda: False):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not until():
            QApplication.processEvents()
            time.sleep(0.01)

    def use_everything(app) -> int:
        tray = app.tray
        assert not QIcon(tray.icon_path).isNull(), "no icon"
        # The detector hides a failed first inference, but only a real one takes time.
        assert app.pose_detector.prewarm_duration_ms > 0, "pose model did not run"
        second = main_module._acquire_single_instance_lock(
            str(folder / "batesposture.lock")
        )
        assert second is None, "two copies can run at once"

        # On the class, because the setup pages load a detector of their own.
        pose_detector.PoseDetector._infer = lambda *_: person
        tray.show()
        if not tray.tracking_enabled:
            tray.toggle_tracking()
        tray.toggle_dashboard()
        pump(20, lambda: tray._last_icon_score >= 0)
        assert tray._last_icon_score > 90, f"score {tray._last_icon_score}"
        tray._refresh_popover()
        tray.popover.show_near(tray.geometry())
        tray._toggle_snooze()
        pump(0.5)
        tray.popover.hide()

        QTimer.singleShot(500, lambda: QApplication.activeModalWidget().accept())
        tray.open_settings()
        tray.toggle_dashboard()
        tray.toggle_tracking()

        wizard = OnboardingWizard(settings)
        wizard.show()
        wizard.next()
        wizard.next()
        page = wizard.calibration_page
        page._begin_calibration()
        pump(20, page.isComplete)
        assert page.isComplete(), page.results_label.text()
        wizard.accept()
        pump(0.5)
        assert not errors, "see the errors above"
        return 0

    application.ApplicationFacade.run = use_everything
    try:
        main()
    except SystemExit as done:
        assert done.code == 0, f"exit code {done.code}"


if "--self-check" in sys.argv:
    try:
        self_check()
    except BaseException:
        logging.exception("Self-check failed")
        os._exit(1)  # an uncaught error would wait on a dialog nobody can close
    logging.info("Self-check passed")
    os._exit(0)

main()
