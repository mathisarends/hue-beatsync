import numpy as np

_PAD_NOTES = (220.0, 261.6, 329.6, 392.0)
_PAD_VOICES = 7
_PAD_DETUNE = 0.004
_PAD_HARMONICS = 8
_BASS_HARMONICS = 5


def kick(samplerate: int) -> np.ndarray:
    time = _time(samplerate, 0.35)
    frequency = 45.0 + 110.0 * np.exp(-time / 0.03)
    phase = 2 * np.pi * np.cumsum(frequency) / samplerate
    body = np.sin(phase) * np.exp(-time / 0.12)
    click = np.exp(-time / 0.002) * 0.3
    return body + click


def snare(samplerate: int, generator: np.random.Generator) -> np.ndarray:
    time = _time(samplerate, 0.25)
    noise = np.diff(generator.normal(0.0, 1.0, len(time) + 1)) * 0.5
    rattle = noise * np.exp(-time / 0.06)
    tone = np.sin(2 * np.pi * 190.0 * time) * np.exp(-time / 0.05)
    return 0.6 * rattle + 0.5 * tone


def hat(samplerate: int, generator: np.random.Generator) -> np.ndarray:
    time = _time(samplerate, 0.06)
    noise = np.diff(generator.normal(0.0, 1.0, len(time) + 2), n=2) * 0.25
    return noise * np.exp(-time / 0.012)


def bass(samplerate: int, seconds: float, note: float) -> np.ndarray:
    time = _time(samplerate, seconds)
    tone = np.zeros(len(time))
    for harmonic in range(1, _BASS_HARMONICS + 1):
        tone += np.sin(2 * np.pi * note * harmonic * time) / harmonic
    attack = np.minimum(time / 0.01, 1.0)
    release = np.minimum((seconds - time) / 0.02, 1.0)
    return tone * attack * release


def pad(samplerate: int, seconds: float) -> np.ndarray:
    generator = np.random.default_rng(round(seconds * 1000))
    time = _time(samplerate, seconds)
    tone = np.zeros(len(time))
    for note in np.repeat(_PAD_NOTES, _PAD_VOICES):
        frequency = note * (1.0 + generator.uniform(-_PAD_DETUNE, _PAD_DETUNE))
        phases = generator.uniform(0.0, 2 * np.pi, _PAD_HARMONICS)
        for harmonic, phase in enumerate(phases, start=1):
            angle = 2 * np.pi * frequency * harmonic * time + phase
            tone += np.sin(angle) / harmonic**1.5
    swell = 0.8 + 0.2 * np.sin(2 * np.pi * 0.1 * time)
    fade = np.clip(np.minimum(time, seconds - time) / 1.5, 0.0, 1.0)
    return tone / np.abs(tone).max() * swell * fade


def _time(samplerate: int, seconds: float) -> np.ndarray:
    return np.arange(round(seconds * samplerate)) / samplerate
