import math
from typing import NamedTuple

import numpy as np

from .errors import InvalidSettingError

_WINDOW = 6.0
_MIN_HISTORY = 3.0
_UPDATE_INTERVAL_SECONDS = 0.1

_TEMPO_RANGE = (60.0, 180.0)
_TEMPO_PRIOR = 120.0
_TEMPO_PRIOR_OCTAVES = 1.0
_ONSET_BLUR = np.array([0.25, 0.5, 0.25])

_PHASE_DECAY = 0.8
_CAPTURE = 0.15
_PHASE_PULL = 0.3
_PERIOD_PULL = 0.2
_RELOCK_AFTER = 3
_CONFIDENCE_SMOOTHING = 0.3

_COAST_BELOW = 0.5
_COAST_WINDOW_SECONDS = 3
_LOUDEST_HALF_LIFE = 20.0


class _PhaseEstimate(NamedTuple):
    offset_hops: float
    contrast: float


class BeatTracker:
    def __init__(self, hop: float) -> None:
        if hop <= 0.0:
            raise InvalidSettingError("hop must be positive")
        self._hop = hop
        self._envelope = np.zeros(max(round(_WINDOW / hop), 8), dtype=np.float32)
        self._cursor = 0
        self._filled = 0
        self._elapsed = 0.0
        self._since_update = 0.0

        slowest, fastest = _TEMPO_RANGE
        self._lags = np.arange(
            max(math.floor(60.0 / fastest / hop), 1),
            math.ceil(60.0 / slowest / hop) + 1,
        )
        bpm = 60.0 / (self._lags * hop)
        self._prior = np.exp(
            -0.5 * (np.log2(bpm / _TEMPO_PRIOR) / _TEMPO_PRIOR_OCTAVES) ** 2
        )

        self._period: float | None = None
        self._anchor = 0.0
        self._disagreements = 0
        self._confidence = 0.0
        self._loudest = 0.0

    @property
    def period(self) -> float | None:
        return self._period

    @property
    def confidence(self) -> float:
        return self._confidence

    def push(self, onset: float, delta: float) -> None:
        self._elapsed += delta
        self._envelope[self._cursor] = onset
        self._cursor = (self._cursor + 1) % len(self._envelope)
        self._filled = min(self._filled + 1, len(self._envelope))

        self._since_update += delta
        if self._since_update < _UPDATE_INTERVAL_SECONDS:
            return
        self._since_update = 0.0
        if self._filled * self._hop >= _MIN_HISTORY:
            self._estimate()

    def until_next_beat(self) -> float | None:
        if self._period is None:
            return None
        since = (self._elapsed - self._anchor) % self._period
        return self._period - since

    def _estimate(self) -> None:
        envelope = self._recent()
        if self._is_drumless(envelope):
            return
        rises = np.maximum(envelope - envelope.mean(), 0.0)
        if not rises.any():
            self._confidence *= 1.0 - _CONFIDENCE_SMOOTHING
            return

        period = self._tempo(rises)
        phase = self._phase(rises, period / self._hop)
        self._follow(period, self._elapsed - phase.offset_hops * self._hop)
        self._confidence += (phase.contrast - self._confidence) * _CONFIDENCE_SMOOTHING

    def _recent(self) -> np.ndarray:
        if self._filled < len(self._envelope):
            return self._envelope[: self._filled].copy()
        return np.roll(self._envelope, -self._cursor)

    def _is_drumless(self, envelope: np.ndarray) -> bool:
        second = round(1.0 / self._hop)
        latest = envelope[-_COAST_WINDOW_SECONDS * second :]
        peaks = [
            latest[start:][:second].max() for start in range(0, len(latest), second)
        ]
        typical = float(np.median(peaks))
        fade = 0.5 ** (_UPDATE_INTERVAL_SECONDS / _LOUDEST_HALF_LIFE)
        self._loudest = max(typical, self._loudest * fade)
        return typical < _COAST_BELOW * self._loudest

    def _tempo(self, rises: np.ndarray) -> float:
        rises = np.convolve(rises, _ONSET_BLUR, mode="same")
        size = len(rises)
        spectrum = np.fft.rfft(rises, 2 * size)
        correlation = np.fft.irfft(spectrum * np.conj(spectrum))[:size]
        lags = self._lags[self._lags < size - 1]
        best = int(lags[np.argmax(correlation[lags] * self._prior[: len(lags)])])
        return (best + _vertex(correlation, best)) * self._hop

    def _phase(self, rises: np.ndarray, frames: float) -> _PhaseEstimate:
        newest = len(rises) - 1
        offsets = np.arange(math.ceil(frames))
        beats = np.arange(max(int(newest // frames), 1))
        positions = np.rint(newest - offsets[:, None] - beats[None, :] * frames)
        valid = positions >= 0
        samples = rises[np.where(valid, positions, 0).astype(int)] * valid
        scores = samples @ (_PHASE_DECAY ** beats.astype(float))

        best = int(np.argmax(scores))
        peak = scores[best]
        if peak <= 0.0:
            return _PhaseEstimate(float(best), 0.0)
        offbeat = scores[round(best + frames / 2) % len(scores)]
        contrast = min(1.0 - offbeat / peak, 1.0 - scores.mean() / peak)
        return _PhaseEstimate(float(best), float(contrast))

    def _follow(self, period: float, beat: float) -> None:
        if self._period is None:
            self._lock(period, beat)
            return

        error = (beat - self._anchor + self._period / 2) % self._period
        error -= self._period / 2
        agrees = (
            abs(period - self._period) <= _CAPTURE * self._period
            and abs(error) <= _CAPTURE * self._period
        )
        if agrees:
            self._disagreements = 0
            self._period += (period - self._period) * _PERIOD_PULL
            self._anchor += error * _PHASE_PULL
            return

        self._disagreements += 1
        if self._disagreements >= _RELOCK_AFTER:
            self._lock(period, beat)

    def _lock(self, period: float, beat: float) -> None:
        self._period = period
        self._anchor = beat
        self._disagreements = 0


def _vertex(values: np.ndarray, index: int) -> float:
    if not 0 < index < len(values) - 1:
        return 0.0
    left, middle, right = values[index - 1], values[index], values[index + 1]
    curvature = left - 2.0 * middle + right
    if curvature >= 0.0:
        return 0.0
    return float(min(max(0.5 * (left - right) / curvature, -0.5), 0.5))
