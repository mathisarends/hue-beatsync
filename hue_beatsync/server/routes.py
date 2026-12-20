from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, HTTPException
from hueify.errors import HueifyError

from hue_beatsync import BeatSyncError

from .defaults import DefaultsStore
from .discovery import Discovery, DiscoveryUnavailable
from .schemas import (
    AreaInfo,
    AudioDeviceInfo,
    StatusResponse,
    SyncSettings,
)
from .sync import SyncManager, SyncNotRunning

router = APIRouter(route_class=DishkaRoute)


@router.get(
    "/devices",
    response_model=list[AudioDeviceInfo],
    status_code=200,
    operation_id="list_devices",
    description="The audio inputs that can be passed as `device`.",
)
async def list_devices(discovery: FromDishka[Discovery]) -> list[AudioDeviceInfo]:
    try:
        return await discovery.devices()
    except DiscoveryUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@router.get(
    "/areas",
    response_model=list[AreaInfo],
    status_code=200,
    operation_id="list_areas",
    description="The Hue entertainment areas that can be passed as `area`.",
)
async def list_areas(discovery: FromDishka[Discovery]) -> list[AreaInfo]:
    try:
        return await discovery.areas()
    except DiscoveryUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@router.get(
    "/status", response_model=StatusResponse, status_code=200, operation_id="get_status"
)
async def status(manager: FromDishka[SyncManager]) -> StatusResponse:
    return StatusResponse(running=manager.running, area=manager.area)


@router.post(
    "/start", response_model=StatusResponse, status_code=200, operation_id="start_sync"
)
async def start(
    request: SyncSettings,
    manager: FromDishka[SyncManager],
    defaults: FromDishka[DefaultsStore],
) -> StatusResponse:
    resolved = defaults.resolve(request)
    if not resolved.area:
        raise HTTPException(
            status_code=422,
            detail=(
                "area is required (pass it, or configure a default via PUT /defaults)"
            ),
        )
    try:
        await manager.start(resolved)
    except (BeatSyncError, HueifyError, RuntimeError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return StatusResponse(running=manager.running, area=manager.area)


@router.post(
    "/stop", response_model=StatusResponse, status_code=200, operation_id="stop_sync"
)
async def stop(manager: FromDishka[SyncManager]) -> StatusResponse:
    try:
        await manager.stop()
    except SyncNotRunning as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return StatusResponse(running=manager.running, area=manager.area)


@router.get(
    "/defaults",
    response_model=SyncSettings,
    status_code=200,
    operation_id="get_defaults",
)
async def get_defaults(defaults: FromDishka[DefaultsStore]) -> SyncSettings:
    return defaults.current


@router.put(
    "/defaults",
    response_model=SyncSettings,
    status_code=200,
    operation_id="set_defaults",
)
async def set_defaults(
    request: SyncSettings, defaults: FromDishka[DefaultsStore]
) -> SyncSettings:
    return defaults.update(request)
