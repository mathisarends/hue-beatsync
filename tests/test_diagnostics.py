import sys
from types import SimpleNamespace

import numpy as np
import pytest

from hue_beatsync import AudioDevice, AudioFeatures, InvalidSettingError, diagnostics

SILENT = AudioFeatures((0.0,) * 5, 0.0, 0.5, 4, 0.0, 0.0, None, 0.0, True)
ACTIVE = AudioFeatures(
    (0.2, 0.4, 0.6, 0.8, 1.0), 0.7, 0.6, 6, 0.8, 0.5, 120.0, 0.03, False
)


class Analyzer:
    def __init__(self, _samplerate):
        self.snapshots = iter((SILENT, ACTIVE))
        self.current = SILENT

    @property
    def features(self):
        self.current = next(self.snapshots, self.current)
        return self.current

    def feed(self, _block, _delta):
        pass


class OverflowingInputStream:
    latency = 0.012

    def __init__(self, *, callback, **_options):
        self._callback = callback

    def start(self):
        block = np.zeros((1, 2), dtype=np.float32)
        self._callback(block, len(block), None, SimpleNamespace(input_overflow=True))

    def stop(self):
        pass

    def close(self):
        pass


@pytest.fixture
def loopback_backend(monkeypatch):
    loopback = {
        "name": "Loopback",
        "default_samplerate": 48_000,
        "max_input_channels": 2,
        "hostapi": 0,
    }
    backend = SimpleNamespace(
        InputStream=OverflowingInputStream,
        default=SimpleNamespace(device=(0, None)),
        query_devices=lambda: [loopback],
        query_hostapis=lambda: [{"name": "WASAPI"}],
    )
    monkeypatch.setitem(sys.modules, "sounddevice", backend)


async def test_audio_diagnostic_is_finite_and_summarizes_features(
    monkeypatch, loopback_backend
):
    monkeypatch.setattr(diagnostics, "SpectralAnalyzer", Analyzer)

    result = await diagnostics.diagnose_audio(
        duration_seconds=0.002, interval_seconds=0.001
    )

    assert result.device == AudioDevice(0, "Loopback", 48_000, 2, "WASAPI")
    assert result.audio_detected is True
    assert result.beats == 2
    assert result.bpm == 120.0
    assert result.dropouts == 1
    assert result.levels == ACTIVE.levels


@pytest.mark.parametrize("duration_seconds", [0.0, -1.0])
async def test_audio_diagnostic_rejects_non_positive_duration(duration_seconds):
    with pytest.raises(InvalidSettingError, match="duration_seconds"):
        await diagnostics.diagnose_audio(duration_seconds=duration_seconds)
