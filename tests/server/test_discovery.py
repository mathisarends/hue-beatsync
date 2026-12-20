from types import SimpleNamespace

import pytest
from hueify.errors import BridgeConnectionError

import hue_beatsync.server.discovery as discovery_module
from hue_beatsync import AudioDevice, AudioInputError
from hue_beatsync.server.discovery import DiscoveryUnavailable, HueDiscovery


async def test_devices_tolerates_a_missing_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    devices = [AudioDevice(3, "Microphone", 48_000, 1, "Windows WASAPI")]

    def fail_to_resolve() -> None:
        raise AudioInputError("no default device")

    monkeypatch.setattr(discovery_module, "input_devices", lambda: devices)
    monkeypatch.setattr(discovery_module, "resolve_device", fail_to_resolve)

    result = await HueDiscovery().devices()

    assert len(result) == 1
    assert result[0].index == 3
    assert result[0].is_default is False


@pytest.mark.asyncio
async def test_devices_map_backend_data_and_mark_the_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    devices = [
        AudioDevice(3, "Speakers", 48_000, 2, "Windows WASAPI"),
        AudioDevice(4, "Microphone", 44_100, 1, "MME"),
    ]
    monkeypatch.setattr(discovery_module, "input_devices", lambda: devices)
    monkeypatch.setattr(discovery_module, "resolve_device", lambda: devices[0])

    result = await HueDiscovery().devices()

    assert [device.index for device in result] == [3, 4]
    assert result[0].is_default is True
    assert result[0].supports_exclusive is True
    assert result[1].is_default is False
    assert result[1].supports_exclusive is False


@pytest.mark.asyncio
async def test_devices_report_an_empty_backend_as_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_to_resolve() -> None:
        raise AudioInputError("no default device")

    monkeypatch.setattr(discovery_module, "input_devices", list)
    monkeypatch.setattr(discovery_module, "resolve_device", fail_to_resolve)

    with pytest.raises(DiscoveryUnavailable, match="No audio input device found"):
        await HueDiscovery().devices()


@pytest.mark.asyncio
async def test_device_backend_failures_are_normalized(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail() -> None:
        raise RuntimeError("PortAudio failed")

    monkeypatch.setattr(discovery_module, "input_devices", fail)

    with pytest.raises(DiscoveryUnavailable, match="PortAudio failed"):
        await HueDiscovery().devices()


@pytest.mark.asyncio
async def test_areas_map_bridge_data(monkeypatch: pytest.MonkeyPatch) -> None:
    async def list_fake_areas() -> list[SimpleNamespace]:
        return [
            SimpleNamespace(
                id="area-1",
                name="Living Room",
                active=True,
                channels=3,
            )
        ]

    monkeypatch.setattr(discovery_module, "list_areas", list_fake_areas)

    result = await HueDiscovery().areas()

    assert result[0].model_dump() == {
        "id": "area-1",
        "name": "Living Room",
        "active": True,
        "channels": 3,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("error_type", [RuntimeError, BridgeConnectionError])
async def test_area_backend_failures_are_normalized(
    monkeypatch: pytest.MonkeyPatch,
    error_type: type[Exception],
) -> None:
    async def fail() -> None:
        raise error_type("bridge offline")

    monkeypatch.setattr(discovery_module, "list_areas", fail)

    with pytest.raises(DiscoveryUnavailable, match="bridge offline"):
        await HueDiscovery().areas()
