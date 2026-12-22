import wave
from collections.abc import Sequence
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np

from hue_beatsync.errors import BeatSyncError

from .recording import Recording, Section

BEATS_SUFFIX = ".beats"

_AUDIO_SUFFIXES = (".wav", ".flac", ".ogg", ".mp3")
_BREAK_BEATS = 4.0
_TEMPO_SPAN = 8


class LabFileError(BeatSyncError):
    pass


def track_files(paths: Sequence[Path]) -> list[Path]:
    found: list[Path] = []
    for path in paths:
        if path.is_dir():
            tracks = [item for item in path.iterdir() if _is_audio(item)]
            found.extend(sorted(tracks))
        else:
            found.append(path)
    return found


def load_track(
    path: Path,
    beats_path: Path | None = None,
    *,
    start: float = 0.0,
    seconds: float | None = None,
) -> Recording:
    soundfile = _soundfile()
    samples, samplerate = soundfile.read(path, dtype="float32", always_2d=True)
    first = round(start * samplerate)
    last = first + round(seconds * samplerate) if seconds else None
    mono = samples.mean(axis=1)[first:last]
    if beats_path is None:
        return Recording(mono, samplerate)

    beats = _load_beats(beats_path) - start
    length = len(mono) / samplerate
    runs = _runs(beats[(beats >= 0.0) & (beats < length)])
    return Recording(
        samples=mono,
        samplerate=samplerate,
        beats=np.concatenate(runs) if runs else np.array([]),
        sections=_sections(runs, length),
    )


def save_wav(path: Path, samples: np.ndarray, samplerate: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(samplerate)
        file.writeframes(pcm.tobytes())
    return path


def _soundfile() -> Any:
    try:
        return import_module("soundfile")
    except ModuleNotFoundError as error:
        raise LabFileError(
            "Reading audio files needs the lab extra: uv sync --extra lab"
        ) from error


def _is_audio(path: Path) -> bool:
    return path.suffix.lower() in _AUDIO_SUFFIXES


def _load_beats(path: Path) -> np.ndarray:
    times: list[float] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        fields = line.replace(",", " ").split()
        if fields and not fields[0].startswith("#"):
            times.append(float(fields[0]))
    return np.array(sorted(times))


def _runs(beats: np.ndarray) -> list[np.ndarray]:
    if len(beats) < 2:
        return []
    gaps = np.diff(beats)
    breaks = np.flatnonzero(gaps > _BREAK_BEATS * np.median(gaps)) + 1
    return [run for run in np.split(beats, breaks) if len(run) > 1]


def _sections(runs: Sequence[np.ndarray], length: float) -> tuple[Section, ...]:
    if not runs:
        return (Section(0.0, length),)
    gaps = [np.diff(run) for run in runs]
    longest_gap = _BREAK_BEATS * float(np.median(np.concatenate(gaps)))
    sections: list[Section] = []
    cursor = 0.0
    for run in runs:
        bpm = _tempo(run)
        start = float(run[0])
        if start - cursor > longest_gap:
            sections.append(Section(cursor, start))
        cursor = min(float(run[-1]) + 60.0 / bpm, length)
        sections.append(Section(start, cursor, bpm))
    if length - cursor > longest_gap:
        sections.append(Section(cursor, length))
    return tuple(sections)


def _tempo(beats: np.ndarray) -> float:
    span = min(_TEMPO_SPAN, len(beats) - 1)
    return 60.0 * span / float(np.median(beats[span:] - beats[:-span]))
