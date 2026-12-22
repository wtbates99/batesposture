"""Posture scoring: how far you are from your own baseline.

The browser version at https://posture.palanbates.com runs the same algorithm, and
both must reproduce tests/scoring_vectors.json. Standard library only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from statistics import median

# Landmark indices (MediaPipe Pose): left/right ear, left/right shoulder.
KEYPOINTS = (7, 8, 11, 12)
# Smallest change that counts as one unit, per feature:
# head height and lean, neck length (shoulder widths), shoulder and head tilt (degrees).
FLOOR = (0.06, 0.06, 0.04, 2.0, 3.0)
# +1: only an increase is a slump. -1: only a decrease is. 0: either way counts.
SLUMP_SIGN = (-1, 1, -1, 0, 0)

MIN_CONFIDENCE = 0.5
MIN_SHOULDER_WIDTH = 0.05  # image heights
TURNED = math.log(0.7)  # shoulders this much narrower than baseline: turned away
MIN_SAMPLES = 15
MAX_CALIBRATION_SPREAD = 3.0  # in FLOOR units; more means the person was moving
SHRINKAGE = 50  # pseudo-samples of "features are independent"

MIN_CUTOFF, BETA, D_CUTOFF = 0.1, 0.05, 0.1  # One-Euro filter, Hz
MAX_GAP = 10.0  # seconds; longer gaps restart the filter
ADAPT_BELOW, ADAPT_TAU, ADAPT_LIMIT = 1.5, 3600.0, 0.5
CUSUM_K, CUSUM_H, CUSUM_CAP = 2.5, 60.0, 8.0
OFF_BELOW, OFF_SECONDS = 1.8, 10.0
NUDGE_GAP = 300.0  # seconds between nudges
FORGET_AFTER = 60.0  # seconds unseen before a building slump is dropped
HALF_SCORE = 4.0  # deviation at which the score is 50


def measure(points, aspect):
    """[head height, shoulder width, neck, shoulder tilt, head tilt], confidence; or None."""
    confidence = min(p[2] for p in points)
    (elx, ely), (erx, ery), (slx, sly), (srx, sry) = (
        (p[0] * aspect, p[1]) for p in points
    )
    ux, uy = slx - srx, sly - sry
    width = math.hypot(ux, uy)
    if confidence < MIN_CONFIDENCE or width < MIN_SHOULDER_WIDTH:
        return None
    dx = (elx + erx - slx - srx) / 2
    dy = (ely + ery - sly - sry) / 2
    neck = (dx * uy - dy * ux) / width**2
    shoulder = math.degrees(math.atan2(uy, ux))
    head = math.degrees(math.atan2(ely - ery, elx - erx)) - shoulder
    head = (head + 180) % 360 - 180
    return [-(ely + ery) / 2, width, neck, shoulder, head], confidence


def _features(m, width0):
    return [m[0] / width0, math.log(m[1] / width0), m[2], m[3], m[4]]


def _solve(a, b):
    """Solve a·x = b for a symmetric positive definite a (Gaussian elimination)."""
    n = len(b)
    rows = [list(a[i]) + [b[i]] for i in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            r = rows[j][i] / rows[i][i]
            for k in range(i, n + 1):
                rows[j][k] -= r * rows[i][k]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (rows[i][n] - sum(rows[i][k] * x[k] for k in range(i + 1, n))) / rows[i][
            i
        ]
    return x


@dataclass
class Baseline:
    width: float
    centre: list[float]
    spread: list[float]
    correlation: list[list[float]]


def calibrate(frames, aspect):
    """Baseline from frames held still, or None if too few were usable or they moved."""
    seen = [m[0] for m in (measure(f, aspect) for f in frames) if m]
    if len(seen) < MIN_SAMPLES:
        return None
    width = median(m[1] for m in seen)
    rows = [_features(m, width) for m in seen]
    centre = [median(c) for c in zip(*rows, strict=False)]
    mad = [
        1.4826 * median(abs(v - c) for v in col)
        for col, c in zip(zip(*rows, strict=False), centre, strict=False)
    ]
    if any(s > MAX_CALIBRATION_SPREAD * f for s, f in zip(mad, FLOOR, strict=False)):
        return None
    spread = [max(s, f) for s, f in zip(mad, FLOOR, strict=False)]
    # Correlation of the samples, outliers clipped, shrunk towards independence.
    z = [
        [
            max(-3.0, min(3.0, (v - c) / s))
            for v, c, s in zip(r, centre, spread, strict=False)
        ]
        for r in rows
    ]
    n = len(z)
    mean = [sum(c) / n for c in zip(*z, strict=False)]
    cov = [
        [sum((r[i] - mean[i]) * (r[j] - mean[j]) for r in z) for j in range(5)]
        for i in range(5)
    ]
    keep = n / (n + SHRINKAGE)
    corr = [
        [
            (
                1.0
                if i == j
                else (
                    keep * cov[i][j] / math.sqrt(cov[i][i] * cov[j][j])
                    if cov[i][i] > 1e-12 and cov[j][j] > 1e-12
                    else 0.0
                )
            )
            for j in range(5)
        ]
        for i in range(5)
    ]
    return Baseline(width, centre, spread, corr)


def score_for(deviation):
    return 100 / (1 + (deviation / HALF_SCORE) ** 2)


SLUMP_SCORE = score_for(CUSUM_K)  # below this, a slump is building


def _alpha(cutoff, dt):
    return 1 / (1 + 1 / (2 * math.pi * cutoff * dt))


@dataclass
class Tracker:
    """Feed it one frame every few seconds; it says how far you are from your baseline."""

    baseline: Baseline
    slumped: bool = False
    units: list[float] | None = None  # how far each feature has moved, in units
    _centre: list[float] = field(init=False)
    _x: list[float] | None = None
    _dx: list[float] = field(default_factory=lambda: [0.0] * 5)
    _raw: list[float] = field(default_factory=lambda: [0.0] * 5)
    _t: float = 0.0
    _sum: float = 0.0
    _good: float = 0.0
    _last_nudge: float = -math.inf

    def __post_init__(self):
        self._centre = list(self.baseline.centre)

    def update(self, t, points, aspect):
        """Returns {seen, deviation, score, slumped, nudge}; deviation is None if unseen."""
        base = self.baseline
        measured = measure(points, aspect) if points else None
        features = _features(measured[0], base.width) if measured else None
        if features is None or features[1] < TURNED:
            if self._x is not None and t - self._t > FORGET_AFTER:
                self._x, self._sum, self._good, self.slumped = None, 0.0, 0.0, False
            return {
                "seen": False,
                "deviation": None,
                "score": None,
                "slumped": self.slumped,
                "nudge": False,
            }

        dt = self._smooth(t, features, measured[1])
        z = [
            max(0.0, sign * x) if sign else x
            for x, sign in zip(self._x, SLUMP_SIGN, strict=False)
        ]
        self.units = z
        d = math.sqrt(
            max(
                0.0,
                sum(
                    a * b for a, b in zip(z, _solve(base.correlation, z), strict=False)
                ),
            )
        )
        if d < ADAPT_BELOW:
            self._adapt(features, dt)
        nudge = self._accumulate(d, t, dt)
        return {
            "seen": True,
            "deviation": d,
            "score": score_for(d),
            "slumped": self.slumped,
            "nudge": nudge,
        }

    def _smooth(self, t, features, confidence):
        """One-Euro filter on the standardised features. Returns the seconds since the last frame."""
        raw = [
            (f - c) / s
            for f, c, s in zip(
                features, self._centre, self.baseline.spread, strict=False
            )
        ]
        dt = t - self._t
        if self._x is None or dt > MAX_GAP:
            self._x, self._dx, dt = list(raw), [0.0] * 5, 0.0
        elif dt > 0:
            for i in range(5):
                a = _alpha(D_CUTOFF, dt)
                self._dx[i] += a * ((raw[i] - self._raw[i]) / dt - self._dx[i])
                a = _alpha(MIN_CUTOFF + BETA * abs(self._dx[i]), dt) * confidence
                self._x[i] += a * (raw[i] - self._x[i])
        self._raw, self._t = raw, t
        return dt

    def _adapt(self, features, dt):
        """Follow slow changes, but never far enough to accept a slump."""
        rate = 1 - math.exp(-dt / ADAPT_TAU)
        for i in range(5):
            c0, limit = self.baseline.centre[i], ADAPT_LIMIT * self.baseline.spread[i]
            c = self._centre[i] + (features[i] - self._centre[i]) * rate
            self._centre[i] = max(c0 - limit, min(c0 + limit, c))

    def _accumulate(self, d, t, dt):
        """Cumulative sum with separate on and off rules. Returns whether to nudge now."""
        if self.slumped:
            self._good = self._good + dt if d < OFF_BELOW else 0.0
            if self._good >= OFF_SECONDS:
                self.slumped, self._sum = False, 0.0
            return False
        self._sum = max(0.0, self._sum + (min(d, CUSUM_CAP) - CUSUM_K) * dt)
        if self._sum <= CUSUM_H:
            return False
        self.slumped, self._good = True, 0.0
        if t - self._last_nudge < NUDGE_GAP:
            return False
        self._last_nudge = t
        return True
