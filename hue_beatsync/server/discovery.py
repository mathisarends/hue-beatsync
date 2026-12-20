import asyncio
from typing import Protocol

from hueify.errors import HueifyError

from hue_beatsync import (
    AudioDevice,
    AudioInputError,
    BeatSyncError,
    input_devices,
    resolve_device,
)
from hue_beatsync.areas import EntertainmentArea, list_areas

from .schemas import AreaInfo, AudioDeviceInfo


class DiscoveryUnavailable(BeatSyncError):
    pass


class Discovery(Protocol):
    async def devices(self) -> list[AudioDeviceInfo]:
        """List available audio inputs and mark the system default when known."""

    async def areas(self) -> list[AreaInfo]:
        """List the bridge's Entertainment areas and their active-stream status."""


class HueDiscovery(Discovery):
    async def devices(self) -> list[AudioDeviceInfo]:
        try:
            devices, default = await asyncio.to_thread(self._query_devices)
        except (AudioInputError, RuntimeError) as error:
            raise DiscoveryUnavailable(str(error)) from error
        if not devices:
            raise DiscoveryUnavailable(
                "No audio input device found. The audio backend loaded but "
                "reports no inputs, which is what a container without access to "
                "the host sound hardware looks like - see the server README."
            )
        return [
            _device(device, is_default=device.index == default) for device in devices
        ]

    async def areas(self) -> list[AreaInfo]:
        try:
            areas = await list_areas()
        except (HueifyError, RuntimeError, ValueError) as error:
            raise DiscoveryUnavailable(str(error)) from error
        return [_area(area) for area in areas]

    def _query_devices(self) -> tuple[list[AudioDevice], int | None]:
        devices = input_devices()
        try:
            default = resolve_device().index
        except AudioInputError:
            default = None
        return devices, default


def _device(device: AudioDevice, *, is_default: bool) -> AudioDeviceInfo:
    return AudioDeviceInfo(
        index=device.index,
        name=device.name,
        samplerate=device.samplerate,
        channels=device.channels,
        host_api=device.host_api,
        is_default=is_default,
        supports_exclusive="WASAPI" in device.host_api,
    )


def _area(area: EntertainmentArea) -> AreaInfo:
    return AreaInfo(
        id=area.id,
        name=area.name,
        active=area.active,
        channels=area.channels,
    )
