import asyncio
import statistics
from collections.abc import Callable
from dataclasses import dataclass

from .analysis import AudioFeatures, SpectralAnalyzer
from .audio import AudioDevice, SoundDeviceCapture, resolve_device
from .errors import InvalidSettingError


@dataclass(frozen=True, slots=True)
class AudioDiagnostic:
    device: AudioDevice
    duration_seconds: float
    audio_detected: bool
    beats: int
    bpm: float | None
    dropouts: int
    latency_ms: float
    max_loudness: float
    max_energy: float
    max_percussiveness: float
    levels: tuple[float, ...]


# smelt: ignore[visibility/prefer-private-symbol] -- Library API, see docs/python.md.
async def diagnose_audio(
    device: int | str | AudioDevice | None = None,
    *,
    duration_seconds: float = 5.0,
    interval_seconds: float = 0.1,
    exclusive: bool = False,
    gain: float = 1.0,
    listener: Callable[[float, AudioFeatures], None] | None = None,
) -> AudioDiagnostic:
    if duration_seconds <= 0.0:
        raise InvalidSettingError("duration_seconds must be positive")
    if interval_seconds <= 0.0:
        raise InvalidSettingError("interval_seconds must be positive")

    resolved = device if isinstance(device, AudioDevice) else resolve_device(device)
    analyzer = SpectralAnalyzer(resolved.samplerate)
    capture = SoundDeviceCapture(
        resolved, analyzer.feed, exclusive=exclusive, gain=gain
    )
    samples: list[AudioFeatures] = []
    elapsed = 0.0
    initial_beats = analyzer.features.beats

    with capture:
        while elapsed < duration_seconds:
            step = min(interval_seconds, duration_seconds - elapsed)
            await asyncio.sleep(step)
            elapsed += step
            if capture.failure is not None:
                raise capture.failure
            features = analyzer.features
            samples.append(features)
            if listener is not None:
                listener(elapsed, features)

    return _summarize(
        resolved,
        duration_seconds,
        capture,
        initial_beats=initial_beats,
        samples=samples,
    )


def _summarize(
    device: AudioDevice,
    duration_seconds: float,
    capture: SoundDeviceCapture,
    *,
    initial_beats: int,
    samples: list[AudioFeatures],
) -> AudioDiagnostic:
    latest = samples[-1]
    bpms = [sample.bpm for sample in samples if sample.bpm is not None]
    levels = tuple(
        max(sample.levels[index] for sample in samples)
        for index in range(len(latest.levels))
    )
    audio_detected = any(not sample.silent for sample in samples)
    max_loudness = max(sample.loudness for sample in samples)
    max_energy = max(sample.energy for sample in samples)
    max_percussiveness = max(sample.percussiveness for sample in samples)
    return AudioDiagnostic(
        device=device,
        duration_seconds=duration_seconds,
        audio_detected=audio_detected,
        beats=max(latest.beats - initial_beats, 0),
        bpm=statistics.median(bpms) if bpms else None,
        dropouts=capture.dropouts,
        latency_ms=capture.latency * 1000.0,
        max_loudness=max_loudness,
        max_energy=max_energy,
        max_percussiveness=max_percussiveness,
        levels=levels,
    )
