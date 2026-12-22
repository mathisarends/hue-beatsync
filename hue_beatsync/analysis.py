import math
import statistics
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise
from typing import NamedTuple

import numpy as np

from .errors import InvalidSettingError
from .smoothing import Envelope, PeakFollower
from .tempo import BeatTracker

BAND_NAMES = ("bass", "low mid", "mid", "high mid", "treble")

_LOWEST_FREQUENCY = 30.0
_HIGHEST_FREQUENCY = 14000.0


class FrequencyBand(NamedTuple):
    low_hz: float
    high_hz: float


def band_edges(
    top: float = _HIGHEST_FREQUENCY, bottom: float = _LOWEST_FREQUENCY
) -> tuple[float, ...]:
    if not bottom < top:
        raise InvalidSettingError(
            f"The top frequency must be above {bottom} Hz, got {top}"
        )
    return _log_edges(len(BAND_NAMES), bottom, top)


def _log_edges(count: int, bottom: float, top: float) -> tuple[float, ...]:
    ratio = (top / bottom) ** (1 / count)
    return tuple(bottom * ratio**index for index in range(count + 1))


_BAND_EDGES = band_edges()

_WINDOW_SIZE = 2048
_FLUX_HISTORY = 128

_CENTROID_RANGE = (80.0, 6000.0)

_MIN_BEAT_GAP = 0.26
_ONSET_BANDS = 24
_ONSET_RANGE = (40.0, 12000.0)
_ONSET_LOBES = (
    (70.0, 0.9, 0.45),
    (200.0, 0.8, 0.8),
    (2000.0, 0.75, 1.25),
)
_ONSET_BASE_WEIGHT = 0.03
_ONSET_FLOOR_RATIO = 1e-3
_DRUM_BODY_RANGES = ((40.0, 500.0), (500.0, 4000.0))
_CYMBAL_RANGE = (5000.0, 12000.0)
_MIN_DRUM_PROMINENCE = 3.65
_FLUX_MARGIN = 0.4
_CREST_RANGE = (0.85, 1.60)
_MIN_PERCUSSIVENESS = 0.15
_DECISIVE_ONSET = 3.0
_DECISIVE_PERCUSSIVENESS = 0.5
_PERCUSSIVENESS_ATTACK = 0.25
_PERCUSSIVENESS_RELEASE = 3.0

_LOCK_CONFIDENCE = 0.4
_RELEASE_CONFIDENCE = 0.2
_DOUBT_HOLD = 4.0
_DRUMLESS_HOLD = 15.0
_LOCK_BEATS = 4
_LOCK_WITHIN = 5.0
_ON_GRID = 0.12

_SILENCE_RMS = 8e-4
_SILENCE_HYSTERESIS = 1.25
_SILENCE_HOLD = 1.5

_DEFAULT_SENSITIVITY = 1.2

_BAND_COUNT = len(BAND_NAMES)


@dataclass(frozen=True, slots=True)
class AudioFeatures:
    levels: tuple[float, ...]
    energy: float
    centroid: float
    beats: int
    beat_strength: float
    percussiveness: float
    bpm: float | None
    loudness: float
    silent: bool
    beat_confidence: float = 0.0
    next_beat_at: float | None = None

    def level(self, name: str) -> float:
        return self.levels[BAND_NAMES.index(name)]


_SILENCE = AudioFeatures(
    levels=(0.0,) * _BAND_COUNT,
    energy=0.0,
    centroid=0.5,
    beats=0,
    beat_strength=0.0,
    percussiveness=0.0,
    bpm=None,
    loudness=0.0,
    silent=True,
)


class SpectralAnalyzer:
    def __init__(
        self,
        samplerate: int,
        window_size: int = _WINDOW_SIZE,
        sensitivity: float = _DEFAULT_SENSITIVITY,
        edges: tuple[float, ...] = _BAND_EDGES,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        _validate_analysis_options(samplerate, window_size, edges)

        self._samplerate = samplerate
        self._window = np.hanning(window_size).astype(np.float32)
        self._buffer = np.zeros(window_size, dtype=np.float32)
        self._edges = edges

        frequencies = np.fft.rfftfreq(window_size, 1 / samplerate)
        self._bands = _band_slices(frequencies, edges)
        self._log_frequencies = np.log(np.maximum(frequencies, 1.0))

        self._followers = [PeakFollower() for _ in range(_BAND_COUNT)]
        self._energy_follower = PeakFollower()
        self._centroid = Envelope(0.12, 0.12, value=0.5)
        self._onsets = _OnsetDetector(sensitivity, frequencies)
        self._clock = clock
        self._tracker: BeatTracker | None = None
        self._grid = _GridLock()

        self._features = _SILENCE
        self._elapsed = 0.0
        self._quiet_for = _SILENCE_HOLD

    @property
    def features(self) -> AudioFeatures:
        return self._features

    @property
    def bands(self) -> tuple[FrequencyBand, ...]:
        return tuple(FrequencyBand(low, high) for low, high in pairwise(self._edges))

    def now(self) -> float:
        return self._clock()

    def feed(self, block: np.ndarray, delta: float) -> None:
        self._elapsed += delta
        self._push(block)

        loudness = float(np.sqrt(np.mean(np.square(self._buffer))))
        if self._is_silent(loudness, delta):
            self._decay(delta, loudness)
            return

        spectrum = np.abs(np.fft.rfft(self._buffer * self._window)).astype(np.float32)
        levels = self._band_levels(spectrum, delta)
        energy = self._energy_follower.normalize(float(spectrum.mean()), delta)
        strength = self._onsets.feed(spectrum, self._elapsed, delta)
        tracker = self._track(delta)
        locked = self._grid.update(tracker, self._elapsed, beats=self._onsets.beats)
        until_next_beat = tracker.until_next_beat() if locked else None

        self._features = AudioFeatures(
            levels=levels,
            energy=energy,
            centroid=self._centroid.update(
                _centroid_of(spectrum, self._log_frequencies), delta
            ),
            beats=self._onsets.beats,
            beat_strength=strength,
            percussiveness=self._onsets.percussiveness,
            bpm=60.0 / tracker.period if until_next_beat is not None else None,
            loudness=loudness,
            silent=False,
            beat_confidence=tracker.confidence,
            next_beat_at=(
                self._clock() + until_next_beat if until_next_beat is not None else None
            ),
        )

    def _track(self, delta: float) -> BeatTracker:
        if self._tracker is None:
            self._tracker = BeatTracker(hop=delta)
        self._tracker.push(self._onsets.flux, delta)
        return self._tracker

    def _is_silent(self, loudness: float, delta: float) -> bool:
        gate = _SILENCE_RMS * (_SILENCE_HYSTERESIS if self._features.silent else 1.0)
        if loudness >= gate:
            self._quiet_for = 0.0
            return False
        self._quiet_for += delta
        return self._quiet_for >= _SILENCE_HOLD

    def _push(self, block: np.ndarray) -> None:
        size = len(self._buffer)
        if len(block) >= size:
            self._buffer = block[-size:].copy()
            return
        self._buffer = np.concatenate((self._buffer[len(block) :], block))

    def _band_levels(self, spectrum: np.ndarray, delta: float) -> tuple[float, ...]:
        return tuple(
            follower.normalize(float(spectrum[band].mean()), delta)
            for follower, band in zip(self._followers, self._bands, strict=True)
        )

    def _decay(self, delta: float, loudness: float) -> None:
        if self._tracker is not None:
            self._tracker.push(0.0, delta)
        current = self._features
        fade = 0.5 ** (delta / 0.25)
        self._features = AudioFeatures(
            levels=tuple(level * fade for level in current.levels),
            energy=current.energy * fade,
            centroid=self._centroid.value,
            beats=self._onsets.beats,
            beat_strength=0.0,
            percussiveness=self._onsets.settle(delta),
            bpm=None,
            loudness=loudness,
            silent=True,
        )


class _HeardBeat(NamedTuple):
    at: float
    grid_error: float


class _GridLock:
    __slots__ = ("_beats", "_heard", "_locked", "_trusted_at")

    def __init__(self) -> None:
        self._locked = False
        self._trusted_at = 0.0
        self._beats = 0
        self._heard = deque([_HeardBeat(-math.inf, 1.0)] * _LOCK_BEATS, _LOCK_BEATS)

    def update(self, tracker: BeatTracker, elapsed: float, *, beats: int) -> bool:
        if beats != self._beats:
            self._beats = beats
            self._heard.append(_HeardBeat(elapsed, _grid_error(tracker)))

        errors = [beat.grid_error for beat in self._heard]
        is_steady = elapsed - self._heard[0].at <= _LOCK_WITHIN
        is_on_grid = is_steady and max(errors) <= _ON_GRID
        if is_on_grid or tracker.confidence >= _RELEASE_CONFIDENCE:
            self._trusted_at = elapsed

        if self._locked:
            is_doubted = elapsed - self._trusted_at >= _DOUBT_HOLD
            is_drumless = elapsed - self._heard[-1].at >= _DRUMLESS_HOLD
            self._locked = not (is_doubted or is_drumless)
        else:
            is_confident = tracker.confidence >= _LOCK_CONFIDENCE
            self._locked = is_steady and (is_on_grid or is_confident)
        return self._locked


class _OnsetDetector:
    def __init__(self, sensitivity: float, frequencies: np.ndarray) -> None:
        low, high = _ONSET_RANGE
        edges = _log_edges(_ONSET_BANDS, low, high)
        self._sensitivity = sensitivity
        self._bands = _band_slices(frequencies, edges)
        self._weights = _onset_weights(edges)
        self._drum_body = tuple(
            np.flatnonzero((frequencies >= low) & (frequencies < high))
            for low, high in _DRUM_BODY_RANGES
        )
        low, high = _CYMBAL_RANGE
        self._cymbals = np.flatnonzero((frequencies >= low) & (frequencies < high))
        self._previous = np.zeros(_ONSET_BANDS, dtype=np.float32)
        self._history: deque[float] = deque(maxlen=_FLUX_HISTORY)
        self._percussiveness = Envelope(_PERCUSSIVENESS_ATTACK, _PERCUSSIVENESS_RELEASE)
        self._last_beat = -math.inf
        self._beats = 0
        self._flux_value = 0.0

    @property
    def beats(self) -> int:
        return self._beats

    @property
    def flux(self) -> float:
        return self._flux_value

    @property
    def percussiveness(self) -> float:
        return self._percussiveness.value

    def feed(self, spectrum: np.ndarray, elapsed: float, delta: float) -> float:
        flux = self._flux_value = self._flux(spectrum)
        history = self._history
        history.append(flux)
        if len(history) < history.maxlen:
            return 0.0
        if self._drum_prominence(spectrum) < _MIN_DRUM_PROMINENCE:
            self._percussiveness.update(0.0, delta)
            return 0.0

        mean = statistics.fmean(history)
        deviation = statistics.pstdev(history, mean)
        percussiveness = self._percussiveness.update(
            _crest_to_percussiveness(deviation, mean), delta
        )
        threshold = max(
            mean + self._sensitivity * deviation, mean * (1.0 + _FLUX_MARGIN)
        )
        if flux <= threshold or elapsed - self._last_beat < _MIN_BEAT_GAP:
            return 0.0

        if flux >= threshold * _DECISIVE_ONSET:
            self._percussiveness.hit(_DECISIVE_PERCUSSIVENESS)
        elif percussiveness < _MIN_PERCUSSIVENESS:
            return 0.0

        self._last_beat = elapsed
        self._beats += 1
        return min((flux - threshold) / max(threshold, 1e-6), 1.0)

    def settle(self, delta: float) -> float:
        return self._percussiveness.update(0.0, delta)

    def _flux(self, spectrum: np.ndarray) -> float:
        means = [spectrum[band].mean() for band in self._bands]
        bands = np.array(means, dtype=np.float32)
        floor = max(float(bands.max()) * _ONSET_FLOOR_RATIO, 1e-9)
        compressed = np.log(np.maximum(bands, floor))
        rise = np.maximum(compressed - self._previous, 0.0)
        self._previous = compressed
        return float(np.dot(rise, self._weights))

    def _drum_prominence(self, spectrum: np.ndarray) -> float:
        body = sum(float(spectrum[band].mean()) for band in self._drum_body)
        cymbals = float(spectrum[self._cymbals].mean())
        return body / max(cymbals, 1e-9)


def _validate_analysis_options(
    samplerate: int, window_size: int, edges: tuple[float, ...]
) -> None:
    if samplerate <= 0:
        raise InvalidSettingError("samplerate must be positive")
    if window_size <= 0:
        raise InvalidSettingError("window_size must be positive")
    if len(edges) != _BAND_COUNT + 1 or any(
        low >= high for low, high in pairwise(edges)
    ):
        raise InvalidSettingError(
            f"edges must contain {_BAND_COUNT + 1} increasing values"
        )


def _grid_error(tracker: BeatTracker) -> float:
    until_next = tracker.until_next_beat()
    if until_next is None or tracker.period is None:
        return 1.0
    return min(until_next, tracker.period - until_next) / tracker.period


def _onset_weights(edges: tuple[float, ...]) -> np.ndarray:
    centers = np.sqrt(np.array(edges[:-1]) * np.array(edges[1:]))
    weights = np.full(len(centers), _ONSET_BASE_WEIGHT)
    for center, width, gain in _ONSET_LOBES:
        weights += gain * np.exp(-0.5 * (np.log2(centers / center) / width) ** 2)
    return weights.astype(np.float32)


def _crest_to_percussiveness(deviation: float, mean: float) -> float:
    if mean <= 0.0:
        return 0.0
    low, high = _CREST_RANGE
    return min(max((deviation / mean - low) / (high - low), 0.0), 1.0)


def _centroid_of(spectrum: np.ndarray, log_frequencies: np.ndarray) -> float:
    total = float(spectrum.sum())
    if total <= 0.0:
        return 0.5
    center = float(np.dot(spectrum, log_frequencies) / total)
    low, high = (math.log(edge) for edge in _CENTROID_RANGE)
    return min(max((center - low) / (high - low), 0.0), 1.0)


def _band_slices(
    frequencies: np.ndarray, edges: tuple[float, ...]
) -> tuple[np.ndarray, ...]:
    slices = []
    for low, high in pairwise(edges):
        indices = np.flatnonzero((frequencies >= low) & (frequencies < high))
        if indices.size == 0:
            indices = np.array([int(np.argmin(np.abs(frequencies - low)))])
        slices.append(indices)
    return tuple(slices)
