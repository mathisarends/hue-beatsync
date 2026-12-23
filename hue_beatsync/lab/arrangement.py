from collections.abc import Callable
from dataclasses import dataclass
from typing import NamedTuple, Self

import numpy as np

from . import instruments
from .recording import Recording, Section

BEATS_PER_BAR = 4

_ROOM_NOISE = 2e-4
_PEAK = 0.5
_BASS_GAIN = 0.3


@dataclass(frozen=True, slots=True)
class Bar:
    start: float
    period: float
    index: int

    def at(self, beat: float) -> float:
        return self.start + beat * self.period


type Groove = Callable[[Arrangement, Bar], None]


class Arrangement:
    def __init__(self, samplerate: int, *, seed: int) -> None:
        self._samplerate = samplerate
        self._generator = np.random.default_rng(seed)
        self._parts: list[_Part] = []
        self._sections: list[Section] = []
        self._beats: list[float] = []
        self._length = 0.0
        self._kick = instruments.kick(samplerate)
        self._snare = instruments.snare(samplerate, self._generator)
        self._hat = instruments.hat(samplerate, self._generator)

    @property
    def length(self) -> float:
        return self._length

    def play(
        self, groove: Groove, *, bpm: float, bars: int, has_beat: bool = True
    ) -> Self:
        period = 60.0 / bpm
        start = self._length
        beats = [start + beat * period for beat in range(bars * BEATS_PER_BAR)]
        for index, downbeat in enumerate(beats[::BEATS_PER_BAR]):
            groove(self, Bar(downbeat, period, index))
        self._length = start + len(beats) * period
        self._sections.append(Section(start, self._length, bpm if has_beat else None))
        if has_beat:
            self._beats.extend(beats)
        return self

    def rest(self, seconds: float) -> Self:
        start = self._length
        self._length += seconds
        self._sections.append(Section(start, self._length))
        return self

    def kick(self, time: float, gain: float = 1.0) -> None:
        self._add(time, self._kick * gain)

    def snare(self, time: float, gain: float = 1.0) -> None:
        self._add(time, self._snare * gain)

    def hat(self, time: float, gain: float) -> None:
        self._add(time, self._hat * gain)

    def bass(self, time: float, seconds: float, note: float) -> None:
        tone = instruments.bass(self._samplerate, seconds, note)
        self._add(time, tone * _BASS_GAIN)

    def pad(self, start: float, end: float, gain: float) -> None:
        self._add(start, instruments.pad(self._samplerate, end - start) * gain)

    def render(self) -> Recording:
        length = round(self._length * self._samplerate)
        mix = self._generator.normal(0.0, _ROOM_NOISE, length)
        for part in self._parts:
            start = round(part.time * self._samplerate)
            end = min(start + len(part.sound), length)
            if start < end:
                mix[start:end] += part.sound[: end - start]
        peak = float(np.abs(mix).max())
        if peak > _PEAK:
            mix *= _PEAK / peak
        return Recording(
            samples=mix.astype(np.float32),
            samplerate=self._samplerate,
            beats=np.array(self._beats),
            sections=tuple(self._sections),
        )

    def _add(self, time: float, sound: np.ndarray) -> None:
        self._parts.append(_Part(time, sound))


class _Part(NamedTuple):
    time: float
    sound: np.ndarray
