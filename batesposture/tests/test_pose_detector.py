import time

import cv2
import numpy as np
import pytest

from ..ml.pose_detector import PoseDetector, _model_path
from ..services.settings_service import SettingsService


@pytest.fixture
def mock_frame():
    return np.zeros((480, 640, 3), dtype=np.uint8)


@pytest.fixture
def settings_service(tmp_path):
    return SettingsService.for_testing(tmp_path / "pose_settings.ini")


@pytest.fixture
def pd(settings_service):
    """Fixture to provide a pose_detector instance for testing"""
    return PoseDetector(settings_service)


class TestPoseDetector:
    def test_initialization(self, settings_service):
        # Test with default values only
        detector = PoseDetector(settings_service)
        assert detector.pose is not None

    def test_process_empty_frame(self, pd, mock_frame):
        frame, score, landmarks = pd.process_frame(mock_frame)
        assert isinstance(frame, np.ndarray)
        assert score == 0.0
        assert landmarks is None  # or whatever the expected value should be

    def test_different_frame_sizes(self, pd):
        # Create a frame with some basic content instead of all zeros
        frame = np.ones((720, 1280, 3), dtype=np.uint8) * 128  # Gray frame
        # Draw a simple shape that might be recognized as a person
        cv2.rectangle(frame, (500, 200), (700, 600), (255, 255, 255), -1)
        cv2.circle(frame, (600, 150), 50, (255, 255, 255), -1)

        processed_frame, score, landmarks = pd.process_frame(frame)
        assert processed_frame.shape == frame.shape
        assert isinstance(score, float)
        # Make the assertion optional since landmark detection isn't guaranteed
        assert landmarks is None or landmarks.pose_landmarks is not None

    def test_landmark_list_validity(self, pd):
        essential_landmarks = {"NOSE", "LEFT_SHOULDER", "RIGHT_SHOULDER"}
        landmark_names = {lm.name for lm in pd.posture_landmarks}
        assert essential_landmarks.issubset(landmark_names)

    def test_frame_preprocessing(self, pd, mock_frame):
        """Test that frame preprocessing (resize and enhancement) works correctly"""
        frame = (
            np.ones((1080, 1920, 3), dtype=np.uint8) * 128
        )  # Different size gray frame
        processed_frame, _, _ = pd.process_frame(frame)
        assert processed_frame.shape == (720, 1280, 3)  # Check resize


def test_still_scene_reuses_last_inference(pd):
    frame = np.full((720, 1280, 3), 120, dtype=np.uint8)
    pd.process_frame(frame)
    count = pd.inference_count

    pd.process_frame(frame.copy())

    assert pd.inference_count == count


def test_motion_triggers_fresh_inference(pd):
    pd.process_frame(np.full((720, 1280, 3), 120, dtype=np.uint8))
    count = pd.inference_count

    pd.process_frame(np.full((720, 1280, 3), 160, dtype=np.uint8))

    assert pd.inference_count == count + 1


def test_reused_result_expires(pd, monkeypatch):
    frame = np.full((720, 1280, 3), 120, dtype=np.uint8)
    pd.process_frame(frame)
    count = pd.inference_count
    real_monotonic = time.monotonic
    monkeypatch.setattr(
        "batesposture.ml.pose_detector.time.monotonic", lambda: real_monotonic() + 5
    )

    pd.process_frame(frame)

    assert pd.inference_count == count + 1


def test_bundled_model_is_used_without_a_download(tmp_path, monkeypatch):
    model = tmp_path / "models" / "pose_landmarker_full.task"
    model.parent.mkdir()
    model.touch()
    monkeypatch.setattr("sys._MEIPASS", str(tmp_path), raising=False)
    assert _model_path(1) == str(model)
