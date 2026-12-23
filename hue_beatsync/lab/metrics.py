from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass

import numpy as np

from hue_beatsync.errors import InvalidSettingError

from .matching import TOLERANCE, Hit, match_events
from .recording import Recording, Section
from .replay import Replay

type Metrics = dict[str, float | None]

LARGER_IS_BETTER = {
    "f_measure": True,
    "precision": True,
    "recall": True,
    "offset_ms": False,
    "spread_ms": False,
    "lock_s": False,
    "locked": True,
    "tempo_ratio": True,
    "onset_f": True,
    "onset_lag_ms": False,
    "false_per_min": False,
    "flicker": False,
    "contrast": True,
}

_LOCK_BEATS = 4


@dataclass(frozen=True, slots=True, kw_only=True)
class Score:
    f_measure: float | None = None
    precision: float | None = None
    recall: float | None = None
    offset_ms: float | None = None
    spread_ms: float | None = None
    lock_s: float | None = None
    locked: float | None = None
    tempo_ratio: float | None = None
    onset_f: float | None = None
    onset_lag_ms: float | None = None
    false_per_min: float | None = None
    flicker: float | None = None
    contrast: float | None = None

    def as_dict(self) -> Metrics:
        return {key: _rounded(value) for key, value in asdict(self).items()}


def score(
    result: Replay, recording: Recording, *, latency: float | None = None
) -> Score:
    if recording.beats is None:
        raise InvalidSettingError("a score needs the reference beats of the audio")
    beats = recording.beats
    lights = result.flashes + (
        result.settings.visual.lead if latency is None else latency
    )
    calm = [section for section in recording.sections if section.bpm is None]
    lively = [section for section in recording.sections if section.bpm is not None]
    if not lively:
        return Score(
            false_per_min=_false_per_minute(lights, calm),
            flicker=_flicker(result, calm),
        )

    shown = lights[_within(lights, lively)]
    heard = result.onsets[_within(result.onsets, lively)]
    hits = match_events(beats, shown)
    onsets = match_events(beats, heard)
    offsets = _offsets_ms(hits)
    lags = _offsets_ms(onsets)
    return Score(
        f_measure=_f_measure(len(hits), len(shown), len(beats)),
        precision=_ratio(len(hits), len(shown)),
        recall=_ratio(len(hits), len(beats)),
        offset_ms=float(np.median(offsets)) if len(offsets) else None,
        spread_ms=float(np.std(offsets)) if len(offsets) > 1 else None,
        lock_s=_lock(beats, hits, lively),
        locked=_locked(result, lively),
        tempo_ratio=_tempo_ratio(result, lively),
        onset_f=_f_measure(len(onsets), len(heard), len(beats)),
        onset_lag_ms=float(np.median(lags)) if len(lags) else None,
        false_per_min=_false_per_minute(lights, calm),
        flicker=_flicker(result, calm),
        contrast=_contrast(result, lively),
    )


def summarize(scores: Iterable[Score]) -> Metrics:
    collected: dict[str, list[float]] = {key: [] for key in LARGER_IS_BETTER}
    for item in scores:
        for key, value in asdict(item).items():
            if value is not None:
                collected[key].append(abs(value) if key == "offset_ms" else value)
    return {key: _rounded(_mean(values)) for key, values in collected.items()}


def _offsets_ms(hits: Sequence[Hit]) -> np.ndarray:
    offsets = [hit.event - hit.beat for hit in hits]
    return np.array(offsets) * 1000.0


def _locked(result: Replay, sections: Sequence[Section]) -> float | None:
    window = _within(result.times, sections)
    if not window.any():
        return None
    return float((~np.isnan(result.bpm[window])).mean())


def _contrast(result: Replay, sections: Sequence[Section]) -> float | None:
    room = result.brightness.mean(axis=1)
    window = _within(result.times, sections)
    if not window.any():
        return None
    low, high = np.percentile(room[window], (10, 90))
    return float(high - low)


def _within(times: np.ndarray, sections: Sequence[Section]) -> np.ndarray:
    mask = np.zeros(len(times), dtype=bool)
    for section in sections:
        mask |= (times >= section.start - TOLERANCE) & (times < section.end)
    return mask


def _lock(beats: np.ndarray, hits: Sequence[Hit], sections: Sequence[Section]) -> float:
    hit = [beat.beat for beat in hits]
    slowest = 0.0
    for section in sections:
        inside = beats[(beats >= section.start) & (beats < section.end)]
        streak = 0
        locked = section.end - section.start
        for index, was_hit in enumerate(np.isin(inside, hit)):
            streak = streak + 1 if was_hit else 0
            if streak == _LOCK_BEATS:
                locked = float(inside[index - _LOCK_BEATS + 1]) - section.start
                break
        slowest = max(slowest, locked)
    return slowest


def _tempo_ratio(result: Replay, sections: Sequence[Section]) -> float:
    ratios: list[float] = []
    for section in sections:
        middle = (section.start + section.end) / 2
        window = (result.times >= middle) & (result.times < section.end)
        tracked = result.bpm[window]
        tracked = tracked[~np.isnan(tracked)]
        trusted = len(tracked) and section.bpm
        ratios.append(float(np.median(tracked)) / section.bpm if trusted else 0.0)
    return float(np.mean(ratios))


def _false_per_minute(lights: np.ndarray, sections: Sequence[Section]) -> float | None:
    if not sections:
        return None
    seconds = sum(section.end - section.start for section in sections)
    false = 0
    for section in sections:
        false += int(((lights >= section.start) & (lights < section.end)).sum())
    return false / seconds * 60.0


def _flicker(result: Replay, sections: Sequence[Section]) -> float | None:
    if not sections:
        return None
    seconds = sum(section.end - section.start for section in sections)
    brightness = result.brightness
    movement = 0.0
    for section in sections:
        window = (result.times >= section.start) & (result.times < section.end)
        movement += float(np.abs(np.diff(brightness[window], axis=0)).sum())
    return movement / brightness.shape[1] / seconds


def _f_measure(matched: int, shown: int, wanted: int) -> float:
    return _ratio(2 * matched, shown + wanted)


def _ratio(part: int, whole: int) -> float:
    return part / whole if whole else 0.0


def _mean(values: Sequence[float]) -> float | None:
    return float(np.mean(values)) if values else None


def _rounded(value: float | None) -> float | None:
    return None if value is None else round(value, 3)
