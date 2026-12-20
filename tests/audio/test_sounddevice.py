import sys
from types import SimpleNamespace

import numpy as np
import pytest

from hue_beatsync import AudioInputError, InvalidSettingError
from hue_beatsync.audio import (
    AudioCapture,
    AudioDevice,
    SoundDeviceCapture,
    sounddevice,
)


class FakeInputStream:
    latency = 0.0

    def __init__(self, *, callback, **options):
        self._callback = callback
        self.options = options

    def start(self):
        pass

    def stop(self):
        pass

    def close(self):
        pass

    def feed(self, block, *, overflow=False):
        self._callback(
            block, len(block), None, SimpleNamespace(input_overflow=overflow)
        )


@pytest.fixture
def devices():
    return [
        AudioDevice(2, "Built-in Microphone", 48_000, 2, "WASAPI"),
        AudioDevice(7, "USB Microphone", 44_100, 1, "MME"),
    ]


@pytest.fixture
def input_streams(monkeypatch):
    streams = []

    def input_stream(**options):
        stream = FakeInputStream(**options)
        streams.append(stream)
        return stream

    backend = SimpleNamespace(
        InputStream=input_stream,
        WasapiSettings=lambda exclusive: SimpleNamespace(exclusive=exclusive),
    )
    monkeypatch.setitem(sys.modules, "sounddevice", backend)
    return streams


def test_resolve_device_by_index_name_and_default(monkeypatch, devices):
    backend = SimpleNamespace(default=SimpleNamespace(device=(7, None)))
    monkeypatch.setattr(sounddevice, "input_devices", lambda: devices)
    monkeypatch.setitem(sys.modules, "sounddevice", backend)

    assert sounddevice.resolve_device().index == 7
    assert sounddevice.resolve_device("2").index == 2
    assert sounddevice.resolve_device("usb").index == 7


def test_resolve_device_reports_available_inputs(monkeypatch, devices):
    monkeypatch.setattr(sounddevice, "input_devices", lambda: devices)

    with pytest.raises(AudioInputError, match="Built-in Microphone"):
        sounddevice.resolve_device("missing")


def test_capture_callback_downmixes_and_reports_overflow(devices, input_streams):
    received = []
    capture = SoundDeviceCapture(
        devices[0], lambda block, delta: received.append((block, delta))
    )
    stereo = np.array([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32)

    with capture:
        input_streams[-1].feed(stereo, overflow=True)

    assert received[0][0] == pytest.approx([0.5, 0.5])
    assert received[0][1] == pytest.approx(2 / 48_000)
    assert capture.dropouts == 1


def test_capture_reports_listener_failure(devices, input_streams):
    def fail(*_):
        raise ValueError("bad")

    with SoundDeviceCapture(devices[0], fail) as capture:
        input_streams[-1].feed(np.zeros((1, 2), dtype=np.float32))

    assert isinstance(capture.failure, ValueError)


def test_capture_rejects_non_positive_block_size(devices):
    with pytest.raises(InvalidSettingError, match="block_size"):
        SoundDeviceCapture(devices[0], lambda *_: None, block_size=0)


def test_capture_rejects_non_positive_gain(devices):
    with pytest.raises(InvalidSettingError, match="gain"):
        SoundDeviceCapture(devices[0], lambda *_: None, gain=0.0)


def test_exclusive_mode_requires_a_wasapi_device(devices):
    with pytest.raises(InvalidSettingError, match="WASAPI"):
        SoundDeviceCapture(devices[1], lambda *_: None, exclusive=True)

    wasapi_device = devices[0]
    assert wasapi_device.host_api == "WASAPI"
    SoundDeviceCapture(wasapi_device, lambda *_: None, exclusive=True)


def test_gain_scales_and_clips_the_downmixed_block(devices, input_streams):
    received = []
    capture = SoundDeviceCapture(
        devices[0], lambda block, delta: received.append(block), gain=4.0
    )
    stereo = np.array([[0.1, 0.1], [0.5, 0.5]], dtype=np.float32)

    with capture:
        input_streams[-1].feed(stereo)

    assert received[0] == pytest.approx([0.4, 1.0])


def test_start_requests_wasapi_exclusive_settings(devices, input_streams):
    with SoundDeviceCapture(devices[0], lambda *_: None, exclusive=True):
        assert input_streams[-1].options["extra_settings"].exclusive is True


def test_sounddevice_capture_implements_capture_contract(devices):
    capture: AudioCapture = SoundDeviceCapture(devices[0], lambda *_: None)

    assert capture.samplerate == 48_000


def test_missing_optional_dependency_has_install_hint(monkeypatch):
    missing = ModuleNotFoundError(name="sounddevice")
    monkeypatch.setattr(
        sounddevice, "import_module", lambda _name: (_ for _ in ()).throw(missing)
    )

    with pytest.raises(AudioInputError, match=r"hue-beatsync\[sounddevice\]"):
        sounddevice.input_devices()
