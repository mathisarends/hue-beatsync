from collections.abc import Awaitable, Callable

from fastapi import HTTPException
from fastapi_canon import Inject, Router
from hueify.errors import HueifyError

from hue_beatsync import BeatSyncError

from .defaults import DefaultsStore
from .discovery import Discovery, DiscoveryUnavailable
from .schemas import (
    AREA_ERRORS,
    DEVICE_ERRORS,
    START_ERRORS,
    STOP_ERRORS,
    AreaInfo,
    AudioDeviceInfo,
    StatusResponse,
    SyncSettings,
)
from .sync import SyncManager, SyncNotRunning

router = Router()

_MISSING_AREA = "area is required (pass it, or configure a default via PUT /defaults)"


async def _discover[T](query: Callable[[], Awaitable[T]]) -> T:
    try:
        return await query()
    except DiscoveryUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


def _status(manager: SyncManager) -> StatusResponse:
    return StatusResponse(running=manager.running, area=manager.area)


@router.get(
    "/devices",
    responses=DEVICE_ERRORS,
    description="The audio inputs that can be passed as `device`.",
)
async def list_devices(discovery: Inject[Discovery]) -> list[AudioDeviceInfo]:
    return await _discover(discovery.devices)


@router.get(
    "/areas",
    responses=AREA_ERRORS,
    description="The Hue entertainment areas that can be passed as `area`.",
)
async def list_areas(discovery: Inject[Discovery]) -> list[AreaInfo]:
    return await _discover(discovery.areas)


@router.get("/status", operation_id="get_status")
async def status(manager: Inject[SyncManager]) -> StatusResponse:
    return _status(manager)


@router.post("/start", operation_id="start_sync", responses=START_ERRORS)
async def start(
    request: SyncSettings,
    manager: Inject[SyncManager],
    defaults: Inject[DefaultsStore],
) -> StatusResponse:
    resolved = defaults.resolve(request)
    if not resolved.area:
        raise HTTPException(status_code=422, detail=_MISSING_AREA)
    try:
        await manager.start(resolved)
    except (BeatSyncError, HueifyError, RuntimeError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return _status(manager)


@router.post("/stop", operation_id="stop_sync", responses=STOP_ERRORS)
async def stop(manager: Inject[SyncManager]) -> StatusResponse:
    try:
        await manager.stop()
    except SyncNotRunning as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return _status(manager)


@router.get("/defaults")
async def get_defaults(defaults: Inject[DefaultsStore]) -> SyncSettings:
    return defaults.current


@router.put("/defaults")
async def set_defaults(
    request: SyncSettings, defaults: Inject[DefaultsStore]
) -> SyncSettings:
    return defaults.update(request)
