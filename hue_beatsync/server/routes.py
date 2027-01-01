from fastapi_canon import Inject, Router

from . import errors
from .defaults import DefaultsStore
from .discovery import Discovery
from .schemas import (
    VALIDATION_RESPONSE,
    AreaInfo,
    AudioDeviceInfo,
    StatusResponse,
    SyncSettings,
)
from .sync import SyncManager

router = Router()


def _status(manager: SyncManager) -> StatusResponse:
    return StatusResponse(running=manager.running, area=manager.area)


@router.get(
    "/devices",
    raises=[errors.discovery_unavailable],
    description="The audio inputs that can be passed as `device`.",
)
async def list_devices(discovery: Inject[Discovery]) -> list[AudioDeviceInfo]:
    return await discovery.devices()


@router.get(
    "/areas",
    raises=[errors.discovery_unavailable],
    description="The Hue entertainment areas that can be passed as `area`.",
)
async def list_areas(discovery: Inject[Discovery]) -> list[AreaInfo]:
    return await discovery.areas()


@router.get("/status", operation_id="get_status")
async def status(manager: Inject[SyncManager]) -> StatusResponse:
    return _status(manager)


@router.post(
    "/start",
    operation_id="start_sync",
    raises=[
        errors.area_required,
        errors.sync_already_running,
        errors.sync_start_failed,
    ],
    openapi_extra=VALIDATION_RESPONSE,
)
async def start(
    request: SyncSettings,
    manager: Inject[SyncManager],
    defaults: Inject[DefaultsStore],
) -> StatusResponse:
    await manager.start(defaults.resolve(request))
    return _status(manager)


@router.post("/stop", operation_id="stop_sync", raises=[errors.sync_not_running])
async def stop(manager: Inject[SyncManager]) -> StatusResponse:
    await manager.stop()
    return _status(manager)


@router.get("/defaults")
async def get_defaults(defaults: Inject[DefaultsStore]) -> SyncSettings:
    return defaults.current


@router.put("/defaults")
async def set_defaults(
    request: SyncSettings, defaults: Inject[DefaultsStore]
) -> SyncSettings:
    return defaults.update(request)
