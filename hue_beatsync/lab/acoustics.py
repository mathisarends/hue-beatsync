import numpy as np

_REVERB_SECONDS = 0.5
_DRY_SHARE = 0.6
_WET_SHARE = 0.4
_TREBLE_CUTOFF_HZ = 8000.0
_MICROPHONE_RMS = 0.02
_MICROPHONE_NOISE = 3e-4


def through_a_room(samples: np.ndarray, samplerate: int, *, seed: int) -> np.ndarray:
    generator = np.random.default_rng(seed)
    reverb = _reverb(samplerate, generator)
    wet = _convolve(samples, reverb)[: len(samples)]
    muffled = _lowpass(_DRY_SHARE * samples + _WET_SHARE * wet, samplerate)
    level = _MICROPHONE_RMS / float(np.sqrt(np.mean(muffled**2)))
    noise = generator.normal(0.0, _MICROPHONE_NOISE, len(muffled))
    return (level * muffled + noise).astype(np.float32)


def _reverb(samplerate: int, generator: np.random.Generator) -> np.ndarray:
    time = np.arange(round(_REVERB_SECONDS * samplerate)) / samplerate
    decay = np.exp(-time / (_REVERB_SECONDS / 6.9))
    tail = generator.normal(0.0, 1.0, len(time)) * decay
    return tail / np.sqrt(np.sum(tail**2))


def _convolve(signal: np.ndarray, response: np.ndarray) -> np.ndarray:
    size = len(signal) + len(response) - 1
    spectrum = np.fft.rfft(signal, size) * np.fft.rfft(response, size)
    return np.fft.irfft(spectrum, size)


def _lowpass(signal: np.ndarray, samplerate: int) -> np.ndarray:
    spectrum = np.fft.rfft(signal)
    frequencies = np.fft.rfftfreq(len(signal), 1 / samplerate)
    spectrum /= np.sqrt(1.0 + (frequencies / _TREBLE_CUTOFF_HZ) ** 8)
    return np.fft.irfft(spectrum, len(signal))
