from collections.abc import Sequence
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np

from hue_beatsync.errors import BeatSyncError

from .metrics import Score
from .recording import Recording, Section
from .replay import Replay

_SPECTROGRAM_WINDOW = 2048
_SPECTROGRAM_HOP = 512
_SPECTROGRAM_RANGE_HZ = (30.0, 8000.0)
_SPECTROGRAM_RANGE_DB = 70
_HEADING_METRICS = (
    "f_measure",
    "offset_ms",
    "lock_s",
    "tempo_ratio",
    "false_per_min",
)


class TimelineError(BeatSyncError):
    pass


class Window(NamedTuple):
    start: float
    end: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Timeline:
    title: str
    recording: Recording
    result: Replay
    latency: float
    score: Score
    window: Window | None = None


def draw_timeline(timeline: Timeline, path: Path) -> Path:
    pyplot = _pyplot()
    result = timeline.result
    figure, axes = pyplot.subplots(
        4,
        1,
        figsize=(16, 9),
        sharex=True,
        gridspec_kw={"height_ratios": (2.2, 1.3, 1.2, 1.6)},
    )
    spectrum_axis, beat_axis, tempo_axis, lamp_axis = axes
    figure.suptitle(_heading(timeline), fontsize=11, x=0.01, ha="left")

    _draw_spectrogram(spectrum_axis, timeline.recording)
    _draw_beats(beat_axis, timeline)
    _draw_tempo(tempo_axis, result, timeline.recording.sections)
    _draw_lamps(lamp_axis, result)

    window = timeline.window
    if window is None:
        window = Window(0.0, float(result.times[-1]))
    lamp_axis.set_xlim(window.start, window.end)
    lamp_axis.set_xlabel("seconds")
    figure.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=110)
    pyplot.close(figure)
    return path


def _pyplot() -> Any:
    try:
        matplotlib = import_module("matplotlib")
    except ModuleNotFoundError as error:
        raise TimelineError(
            "Timelines need the lab extra: uv sync --extra lab"
        ) from error
    matplotlib.use("Agg")
    return import_module("matplotlib.pyplot")


def _heading(timeline: Timeline) -> str:
    metrics = timeline.score.as_dict()
    shown = [
        f"{key} {metrics[key]}" for key in _HEADING_METRICS if metrics[key] is not None
    ]
    return f"{timeline.title}\n{'   '.join(shown)}"


def _draw_spectrogram(axis: Any, recording: Recording) -> None:
    samples, samplerate = recording.samples, recording.samplerate
    padded = np.pad(samples, (0, max(_SPECTROGRAM_WINDOW - len(samples), 0)))
    windows = np.lib.stride_tricks.sliding_window_view(padded, _SPECTROGRAM_WINDOW)
    frames = windows[::_SPECTROGRAM_HOP] * np.hanning(_SPECTROGRAM_WINDOW)
    power = np.abs(np.fft.rfft(frames, axis=1)) ** 2
    frequencies = np.fft.rfftfreq(_SPECTROGRAM_WINDOW, 1 / samplerate)
    lowest, highest = _SPECTROGRAM_RANGE_HZ
    keep = (frequencies >= lowest) & (frequencies <= highest)
    decibels = 10 * np.log10(power[:, keep].T + 1e-12)
    centers = np.arange(len(frames)) * _SPECTROGRAM_HOP + _SPECTROGRAM_WINDOW / 2
    loudest = float(decibels.max())
    axis.pcolormesh(
        centers / samplerate,
        frequencies[keep],
        decibels,
        shading="auto",
        cmap="magma",
        vmin=loudest - _SPECTROGRAM_RANGE_DB,
        vmax=loudest,
    )
    axis.set_yscale("log")
    axis.set_ylabel("Hz")


def _draw_beats(axis: Any, timeline: Timeline) -> None:
    result, recording = timeline.result, timeline.recording
    for section in recording.sections:
        if section.bpm is None:
            axis.axvspan(section.start, section.end, color="#d8e6f3", lw=0)
    if recording.beats is not None:
        axis.vlines(recording.beats, 0, 1, color="#999999", lw=0.8, label="true beat")
    strengths = result.beats[~np.isnan(result.beats)]
    axis.scatter(
        result.flashes + timeline.latency,
        np.full(len(strengths), 0.72),
        c=strengths,
        cmap="viridis",
        vmin=0,
        vmax=1,
        s=28,
        marker="v",
        label=f"light (frame + {timeline.latency * 1000:.0f} ms)",
        zorder=3,
    )
    axis.scatter(
        result.onsets,
        np.full(len(result.onsets), 0.28),
        color="#d1495b",
        s=18,
        marker="|",
        label="detected onset",
        zorder=3,
    )
    axis.set_ylim(0, 1)
    axis.set_yticks([])
    axis.legend(loc="upper right", fontsize=8, ncols=3)


def _draw_tempo(axis: Any, result: Replay, sections: Sequence[Section]) -> None:
    tempo = axis.plot(
        result.times, result.bpm, color="#2e86ab", lw=1.2, label="tracked BPM"
    )
    for section in sections:
        if section.bpm is not None:
            span = (section.start, section.end)
            axis.hlines(section.bpm, *span, color="#2e86ab", lw=0.8, linestyles=":")
    axis.set_ylabel("BPM")
    axis.set_ylim(60, 200)

    other = axis.twinx()
    percussiveness = other.plot(
        result.times,
        result.percussiveness,
        color="#f18f01",
        lw=1.0,
        label="percussiveness",
    )
    confidence = other.plot(
        result.times, result.confidence, color="#6a994e", lw=0.8, label="confidence"
    )
    other.set_ylim(0, 1.05)
    lines = tempo + percussiveness + confidence
    axis.legend(handles=lines, loc="upper right", fontsize=8, ncols=3)


def _draw_lamps(axis: Any, result: Replay) -> None:
    lamps = np.clip(result.colors.transpose(1, 0, 2), 0.0, 1.0)
    seconds = len(result.times) / result.settings.rate
    axis.imshow(
        lamps,
        aspect="auto",
        interpolation="nearest",
        extent=(0.0, seconds, len(result.channels) - 0.5, -0.5),
    )
    names = [f"lamp {channel}" for channel in result.channels]
    axis.set_yticks(range(len(names)), names)
