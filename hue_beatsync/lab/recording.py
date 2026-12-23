from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class Section:
    start: float
    end: float
    bpm: float | None = None


@dataclass(frozen=True, slots=True)
class Recording:
    samples: np.ndarray
    samplerate: int
    beats: np.ndarray | None = None
    sections: tuple[Section, ...] = ()
