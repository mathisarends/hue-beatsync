import math
from dataclasses import dataclass, field
from typing import NamedTuple

import numpy as np
from hueify.entertainment import Frame, Tick

from hue_beatsync.analysis import SpectralAnalyzer, band_edges
from hue_beatsync.options import AnalysisOptions, VisualOptions
from hue_beatsync.visuals import Visual, create_visual

from .recording import Recording

_POSITIONS = {1: -1.0, 2: -0.5, 3: 0.0, 4: 0.5, 5: 1.0}
_BLOCK_SIZE = 512


@dataclass(frozen=True, slots=True, kw_only=True)
class ReplaySettings:
    mode: str = "pulse"
    rate: int = 50
    analysis: AnalysisOptions = field(default_factory=AnalysisOptions)
    visual: VisualOptions = field(default_factory=lambda: VisualOptions(floor=0.12))


@dataclass(frozen=True, slots=True, kw_only=True)
class Replay:
    settings: ReplaySettings
    channels: tuple[int, ...]
    times: np.ndarray
    colors: np.ndarray
    beats: np.ndarray
    bpm: np.ndarray
    percussiveness: np.ndarray
    confidence: np.ndarray
    onsets: np.ndarray

    @property
    def brightness(self) -> np.ndarray:
        return self.colors.max(axis=2)

    @property
    def flashes(self) -> np.ndarray:
        return self.times[~np.isnan(self.beats)]


def replay(recording: Recording, settings: ReplaySettings) -> Replay:
    clock = _Clock()
    samplerate = recording.samplerate
    highest = min(settings.analysis.max_frequency, samplerate / 2 - 1)
    analyzer = SpectralAnalyzer(
        samplerate,
        sensitivity=settings.analysis.sensitivity,
        edges=band_edges(highest),
        clock=clock,
    )
    visual = create_visual(settings.mode, _POSITIONS, analyzer, options=settings.visual)
    frame = Frame(_POSITIONS)

    block_seconds = _BLOCK_SIZE / samplerate
    blocks = len(recording.samples) // _BLOCK_SIZE
    frame_seconds = 1.0 / settings.rate
    moments: list[_Moment] = []
    onsets: list[float] = []
    fed = 0
    for index in range(int(blocks * block_seconds * settings.rate)):
        now = index * frame_seconds
        while fed < blocks and (fed + 1) * block_seconds <= now:
            start = fed * _BLOCK_SIZE
            fed += 1
            clock.now = fed * block_seconds
            before = analyzer.features.beats
            block = recording.samples[start : start + _BLOCK_SIZE]
            analyzer.feed(block, block_seconds)
            if analyzer.features.beats != before:
                onsets.append(clock.now)
        clock.now = now
        visual.render(frame, Tick(index=index, elapsed=now, delta=frame_seconds))
        moments.append(_moment(now, frame, visual, analyzer=analyzer))

    return _collect(settings, moments, onsets)


class _Clock:
    __slots__ = ("now",)

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class _Moment(NamedTuple):
    time: float
    colors: tuple[tuple[float, ...], ...]
    beat: float
    bpm: float
    percussiveness: float
    confidence: float


def _moment(
    time: float, frame: Frame, visual: Visual, *, analyzer: SpectralAnalyzer
) -> _Moment:
    features = analyzer.features
    return _Moment(
        time=time,
        colors=tuple(frame.colors().values()),
        beat=math.nan if visual.beat is None else visual.beat,
        bpm=math.nan if features.bpm is None else features.bpm,
        percussiveness=features.percussiveness,
        confidence=features.beat_confidence,
    )


def _collect(
    settings: ReplaySettings, moments: list[_Moment], onsets: list[float]
) -> Replay:
    def column(name: str) -> np.ndarray:
        values = [getattr(moment, name) for moment in moments]
        return np.array(values, dtype=float)

    return Replay(
        settings=settings,
        channels=tuple(_POSITIONS),
        times=column("time"),
        colors=column("colors").reshape(len(moments), len(_POSITIONS), 3),
        beats=column("beat"),
        bpm=column("bpm"),
        percussiveness=column("percussiveness"),
        confidence=column("confidence"),
        onsets=np.array(onsets),
    )
