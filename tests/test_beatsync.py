from types import SimpleNamespace
from unittest.mock import create_autospec
from uuid import UUID

import pytest
from hueify.entertainment import Frame

from hue_beatsync import (
    AreaBusyError,
    AudioDevice,
    AudioInputError,
    BeatSync,
    InvalidSettingError,
    SyncStateError,
    VisualOptions,
    beatsync,
)


class Capture:
    def __init__(self, failure=None):
        self.failure = failure
        self.started = False

    def __enter__(self):
        self.started = True
        return self

    def __exit__(self, *_args):
        self.started = False


class Stream:
    def __init__(self):
        self.channels = [SimpleNamespace(channel_id=1, position=SimpleNamespace(x=0.0))]
        self.visual = None
        self.failure = None
        self.open = False

    async def __aenter__(self):
        self.open = True
        return self

    async def __aexit__(self, *_args):
        self.open = False

    async def run(self, visual):
        self.visual = visual
        if self.failure is not None:
            raise self.failure


class Area:
    def __init__(self, *, is_streaming=False):
        self.id = UUID("120832f1-f239-4e16-a722-d41279dffb13")
        self.name = "Music"
        self.is_streaming = is_streaming
        self.rate = None
        self.stream_instance = Stream()

    async def read(self):
        return SimpleNamespace(is_streaming=self.is_streaming)

    def stream(self, *, rate):
        self.rate = rate
        return self.stream_instance


class Entertainment:
    def __init__(self, area):
        self.area = area

    async def by_name(self, name):
        assert name == self.area.name
        return self.area

    def by_id(self, area_id):
        assert area_id == self.area.id
        return self.area


class Hue:
    def __init__(self, entertainment):
        self.entertainment = entertainment
        self.open = False

    async def __aenter__(self):
        self.open = True
        return self

    async def __aexit__(self, *_args):
        self.open = False


@pytest.fixture
def device():
    return AudioDevice(2, "Microphone", 48_000, 2, "WASAPI")


@pytest.fixture
def area():
    return Area()


@pytest.mark.parametrize("area_field", ["name", "id"])
async def test_context_connects_capture_analysis_visual_and_stream(
    monkeypatch, device, area, area_field
):
    hue = Hue(Entertainment(area))
    monkeypatch.setattr(beatsync, "Hue", lambda: hue)
    sync = BeatSync(
        str(getattr(area, area_field)),
        device=device,
        mode="spectrum",
        rate=40,
        visual_options=VisualOptions(brightness=35, intensity=0),
    )
    capture = Capture()
    sync.capture = capture

    async with sync:
        assert hue.open is True
        assert capture.started is True
        assert area.stream_instance.open is True
        await sync.run()
        frame = create_autospec(Frame, instance=True)
        sync.visual.render(frame, SimpleNamespace(delta=0.02))
        assert frame.set.call_args.kwargs["brightness_fraction"] == pytest.approx(0.21)

    assert sync.stream is area.stream_instance
    assert sync.visual is area.stream_instance.visual
    assert area.rate == 40
    assert hue.open is False
    assert capture.started is False
    assert area.stream_instance.open is False


async def test_context_rejects_an_area_owned_by_another_application(
    monkeypatch, device
):
    area = Area(is_streaming=True)
    hue = Hue(Entertainment(area))
    monkeypatch.setattr(beatsync, "Hue", lambda: hue)
    sync = BeatSync("Music", device=device)

    with pytest.raises(AreaBusyError, match="already streaming"):
        async with sync:
            pass

    assert area.rate is None
    assert hue.open is False


async def test_run_propagates_capture_callback_failure(monkeypatch, device, area):
    monkeypatch.setattr(beatsync, "Hue", lambda: Hue(Entertainment(area)))
    sync = BeatSync("Music", device=device)
    failure = ValueError("analysis failed")
    sync.capture = Capture(failure)

    with pytest.raises(AudioInputError, match="analysis failed") as raised:
        async with sync:
            await sync.run()

    assert raised.value.__cause__ is failure
    assert area.stream_instance.open is False


async def test_run_propagates_stream_timeout(monkeypatch, device, area):
    monkeypatch.setattr(beatsync, "Hue", lambda: Hue(Entertainment(area)))
    area.stream_instance.failure = TimeoutError("bridge gone")
    sync = BeatSync("Music", device=device)
    sync.capture = Capture()

    async with sync:
        with pytest.raises(TimeoutError, match="bridge gone"):
            await sync.run()


async def test_run_rejects_negative_duration(device):
    sync = BeatSync("Music", device=device)

    with pytest.raises(InvalidSettingError, match="seconds"):
        await sync.run(-1)


async def test_run_requires_open_context(device):
    sync = BeatSync("Music", device=device)

    with pytest.raises(SyncStateError, match="async with"):
        await sync.run()


def test_area_name_must_not_be_empty(device):
    with pytest.raises(InvalidSettingError, match="area_name"):
        BeatSync("  ", device=device)
