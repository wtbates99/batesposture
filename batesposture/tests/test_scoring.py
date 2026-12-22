"""Scoring must match the vectors it shares with the browser version."""

import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QSettings

from ..ml.pose_detector import PoseDetectionResult, PoseDetector
from ..ml.scoring import Baseline, Tracker, calibrate
from ..services.settings_service import SettingsService, SettingsStore

VECTORS = json.loads(Path(__file__).with_name("scoring_vectors.json").read_text())


@pytest.mark.parametrize("vector", VECTORS, ids=lambda v: v["name"])
def test_shared_vectors(vector):
    tracker = Tracker(calibrate(vector["calibration"], vector["aspect"]))
    for (t, points), expected in zip(vector["frames"], vector["expected"], strict=True):
        got = tracker.update(t, points, vector["aspect"])
        for key in ("seen", "slumped", "nudge"):
            assert got[key] == expected[key]
        assert got["deviation"] == pytest.approx(expected["deviation"], abs=1e-5)
        assert got["score"] == pytest.approx(expected["score"], abs=1e-5)


def test_baseline_survives_a_restart(tmp_path):
    baseline = calibrate(VECTORS[0]["calibration"], VECTORS[0]["aspect"])
    path = tmp_path / "settings.ini"
    SettingsService.for_testing(path).update_profile(baseline=asdict(baseline))

    stored = SettingsStore(
        QSettings(str(path), QSettings.Format.IniFormat), migrate_legacy=False
    )
    assert Baseline(**stored.profile.baseline) == baseline


def test_detector_scores_against_the_baseline(tmp_path, monkeypatch):
    settings = SettingsService.for_testing(tmp_path / "settings.ini")
    calibration, aspect = VECTORS[0]["calibration"], VECTORS[0]["aspect"]
    detector = PoseDetector(settings)
    points = np.zeros((33, 3))
    points[[7, 8, 11, 12]] = calibration[0]
    pose = PoseDetectionResult(None, points, aspect)
    monkeypatch.setattr(PoseDetector, "_infer", lambda self, frame, aspect: pose)
    frame = np.zeros((480, 640, 3), np.uint8)

    _, score, result = detector.process_frame(frame)
    assert (score, result.reading) == (0.0, None)  # nothing to compare with yet

    settings.update_profile(baseline=asdict(calibrate(calibration, aspect)))
    detector.reload()
    _, score, result = detector.process_frame(frame)
    assert score > 85
    assert result.reading["seen"]
    assert len(result.units) == 5
