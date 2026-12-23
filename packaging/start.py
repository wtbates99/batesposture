import logging
import os
import sys

from batesposture.main import main


def self_check() -> None:
    """Load what a broken build would be missing. Never opens the camera."""
    import cv2
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from batesposture.ml.pose_detector import PoseDetector, _model_path
    from batesposture.services.settings_service import SettingsService

    if sys.platform == "win32":
        import plyer.platforms.win.notification  # noqa: F401

    app = QApplication(sys.argv)
    settings = SettingsService()
    assert not QIcon(settings.resources.icon_path).isNull(), "no icon"
    assert cv2.videoio_registry.getCameraBackends(), "no camera support"
    assert _model_path(1).startswith(sys._MEIPASS), "no bundled model"
    # The detector hides a failed first inference, but only a real one takes time.
    assert PoseDetector(settings).prewarm_duration_ms > 0, "pose model did not run"
    app.quit()


if "--self-check" in sys.argv:
    try:
        self_check()
    except BaseException:
        logging.exception("Self-check failed")
        os._exit(1)  # an uncaught error would wait on a dialog nobody can close
    logging.info("Self-check passed")
    os._exit(0)

main()
