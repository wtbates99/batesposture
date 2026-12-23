from __future__ import annotations

import hashlib
import logging
import sys
import time
import urllib.request
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

from ..services.settings_service import SettingsService, get_app_data_dir
from .scoring import KEYPOINTS, Baseline, Tracker

logger = logging.getLogger(__name__)

# model_complexity setting → Pose Landmarker model variant
_MODEL_VARIANTS = {0: "lite", 1: "full", 2: "heavy"}
_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_{0}/float16/1/pose_landmarker_{0}.task"
)
_MODEL_SHA256 = {
    "lite": "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a",
    "full": "5134a3aad27a58b93da0088d431f366da362b44e3ccfbe3462b3827a839011b1",
    "heavy": "64437af838a65d18e5ba7a0d39b465540069bc8aae8308de3e318aad31fcbc7b",
}


def _model_path(model_complexity: int) -> str:
    """Return a local path to the pose model, downloading it on first use."""
    variant = _MODEL_VARIANTS.get(model_complexity, "full")
    name = f"pose_landmarker_{variant}.task"
    # The desktop apps ship with the default model, so they start offline.
    if (bundled := Path(getattr(sys, "_MEIPASS", ""), "models", name)).exists():
        return str(bundled)
    path = get_app_data_dir() / "models" / name
    if path.exists():
        return str(path)

    logger.info("Downloading %s pose model", variant)
    try:
        with urllib.request.urlopen(_MODEL_URL.format(variant), timeout=60) as resp:
            data = resp.read()
    except OSError as exc:
        raise RuntimeError(
            f"Could not download the {variant} pose model. An internet connection "
            "is needed the first time each model is used."
        ) from exc
    if hashlib.sha256(data).hexdigest() != _MODEL_SHA256[variant]:
        raise RuntimeError(f"Checksum mismatch for downloaded {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return str(path)


# Motion gate: inference is skipped while a coarse grayscale thumbnail stays
# within this mean absolute difference (0–255) of the last inferred frame.
# Sensor noise on a still scene measures ~0.8 (p90 ~1.5).
_MOTION_THRESHOLD = 2.5
_MOTION_STRIDE = 16
# Re-run inference at least this often so slow drift is still caught.
_MAX_REUSE_S = 2.0


@dataclass
class PoseDetectionResult:
    results: Any
    # (33, 3) normalized x, y and visibility per landmark
    points: np.ndarray
    # camera width / height, which scoring needs to measure true angles
    aspect: float
    # Tracker.update() output, or None without a baseline
    reading: dict[str, Any] | None = None
    # how far each scoring feature has moved from the baseline, in units
    units: list[float] | None = None

    @property
    def keypoints(self) -> list[list[float]]:
        """The ears and shoulders, as scoring wants them."""
        return self.points[list(KEYPOINTS)].tolist()

    @property
    def pose_landmarks(self) -> Any:
        return getattr(self.results, "pose_landmarks", None)


class PoseDetector:
    """Detects human posture from webcam frames using MediaPipe Pose.

    Resizes each frame to the processing size, runs MediaPipe landmark detection
    (skipped while the scene is still — see ``_MOTION_THRESHOLD``) and scores the
    pose against the user's baseline. Without a baseline it only finds the pose.
    Drawing is left to the UI so frames nobody looks at cost nothing extra.

    process_frame() is infallible — all exceptions are caught and (frame, 0.0, None)
    is returned so the camera capture loop never stops due to a bad frame.
    """

    def __init__(self, settings: SettingsService) -> None:
        self._settings = settings
        self.posture_landmarks = settings.get_posture_landmarks()
        self.frame_width = 0
        self.frame_height = 0
        self._tracker: Tracker | None = None
        self.pose = None
        self._last_timestamp_ms = 0
        self._reference_thumb: np.ndarray | None = None
        self._reference_at = 0.0
        self._reference_result: PoseDetectionResult | None = None
        self.inference_count = 0
        self.reload()
        # Pre-warm MediaPipe so the first real frame isn't delayed by model init.
        # Use a noise frame (not zeros) so MediaPipe does real work — better proxy
        # for actual inference cost on this hardware.
        self.prewarm_duration_ms: float = 0.0
        try:
            rng = np.random.default_rng(0)
            _dummy = rng.integers(50, 200, (480, 640, 3), dtype=np.uint8)
            _t0 = time.perf_counter()
            self._detect_pose(_dummy)
            self.prewarm_duration_ms = (time.perf_counter() - _t0) * 1000
            logger.debug(
                "MediaPipe model pre-warmed in %.0f ms", self.prewarm_duration_ms
            )
        except Exception:  # noqa: BLE001
            logger.exception("The pose model failed its first run")

    def _create_pose(self):
        ml_settings = self._settings.ml
        options = vision.PoseLandmarkerOptions(
            base_options=BaseOptions(
                model_asset_path=_model_path(ml_settings.model_complexity)
            ),
            running_mode=vision.RunningMode.VIDEO,
            min_pose_detection_confidence=ml_settings.min_detection_confidence,
            min_tracking_confidence=ml_settings.min_tracking_confidence,
        )
        return vision.PoseLandmarker.create_from_options(options)

    def reload(self) -> None:
        """Reload detector and scoring settings without restarting the app."""
        runtime = self._settings.runtime
        self.frame_width = runtime.frame_width
        self.frame_height = runtime.frame_height
        baseline = self._settings.profile.baseline
        self._tracker = Tracker(Baseline(**baseline)) if baseline else None

        old_pose = getattr(self, "pose", None)
        try:
            new_pose = self._create_pose()
        except RuntimeError:
            if old_pose is None:
                raise
            # e.g. a newly selected model could not be downloaded while offline
            logger.exception("Keeping the current pose model")
            return
        self.pose = new_pose
        self._reference_thumb = None
        if old_pose is not None and hasattr(old_pose, "close"):
            old_pose.close()

    def process_frame(self, frame: np.ndarray) -> tuple[np.ndarray, float, Any]:
        try:
            thumb = cv2.cvtColor(
                np.ascontiguousarray(frame[::_MOTION_STRIDE, ::_MOTION_STRIDE]),
                cv2.COLOR_BGR2GRAY,
            ).astype(np.int16)
            aspect = frame.shape[1] / frame.shape[0]
            frame = self._preprocess_frame(frame)
            now = time.monotonic()
            # When nothing moved, the previous landmarks still describe this frame.
            if not self._scene_unchanged(thumb, now):
                self._reference_result = self._infer(frame, aspect)
                self._reference_thumb = thumb
                self._reference_at = now
            return self._scored(frame, now)
        except (cv2.error, ValueError, np.linalg.LinAlgError) as exc:
            # Transient per-frame error (image conversion, bad landmark geometry) — skip frame
            logger.warning("Skipping frame due to recoverable error: %s", exc)
            return frame, 0.0, None
        except Exception:  # noqa: BLE001 - unexpected error; keep loop alive
            logger.exception("Unexpected error processing frame")
            return frame, 0.0, None

    def _scene_unchanged(self, thumb: np.ndarray, now: float) -> bool:
        reference = self._reference_thumb
        return (
            reference is not None
            and reference.shape == thumb.shape
            and now - self._reference_at < _MAX_REUSE_S
            and float(np.abs(thumb - reference).mean()) < _MOTION_THRESHOLD
        )

    def _scored(self, frame, now: float) -> tuple[np.ndarray, float, Any]:
        found = self._reference_result
        if self._tracker is None:
            return frame, 0.0, found
        reading = self._tracker.update(
            now, found.keypoints if found else None, found.aspect if found else 1.0
        )
        if found is None:
            return frame, 0.0, None
        scored = replace(found, reading=reading, units=self._tracker.units)
        return frame, reading["score"] or 0.0, scored

    def _infer(self, frame: np.ndarray, aspect: float) -> PoseDetectionResult | None:
        self.inference_count += 1
        results = self._detect_pose(frame)
        if not results.pose_landmarks:
            return None
        points = np.array(
            [[lm.x, lm.y, lm.visibility] for lm in results.pose_landmarks.landmark],
            dtype=float,
        )
        return PoseDetectionResult(results, points, aspect)

    def _preprocess_frame(self, frame: np.ndarray) -> np.ndarray:
        # No contrast enhancement: on real webcam frames CLAHE detected no more
        # poses (fewer when dim) and cost ~25% of per-frame work.
        if frame.shape[1] != self.frame_width or frame.shape[0] != self.frame_height:
            frame = cv2.resize(frame, (self.frame_width, self.frame_height))
        return frame

    def _detect_pose(self, frame: np.ndarray) -> Any:
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        # VIDEO mode requires strictly increasing timestamps
        timestamp_ms = max(int(time.monotonic() * 1000), self._last_timestamp_ms + 1)
        self._last_timestamp_ms = timestamp_ms
        result = self.pose.detect_for_video(image, timestamp_ms)
        # Expose the first pose in the legacy ``pose_landmarks.landmark`` shape
        # that scoring, drawing, and the database layer consume.
        pose_landmarks = (
            SimpleNamespace(landmark=result.pose_landmarks[0])
            if result.pose_landmarks
            else None
        )
        return SimpleNamespace(pose_landmarks=pose_landmarks)
