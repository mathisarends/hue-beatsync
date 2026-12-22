from typing import NamedTuple

import numpy as np

TOLERANCE = 0.07


class Hit(NamedTuple):
    beat: float
    event: float


def match_events(beats: np.ndarray, events: np.ndarray) -> list[Hit]:
    if not len(events):
        return []
    used = np.zeros(len(events), dtype=bool)
    hits: list[Hit] = []
    for beat in beats:
        distance = np.abs(events - beat)
        distance[used] = np.inf
        nearest = int(np.argmin(distance))
        if distance[nearest] <= TOLERANCE:
            used[nearest] = True
            hits.append(Hit(float(beat), float(events[nearest])))
    return hits
