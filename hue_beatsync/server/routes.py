from fastapi import HTTPException
from fastapi_canon import Inject, Router
from hueify.errors import HueifyError

from hue_beatsync import BeatSyncError

from .defaults import DefaultsStore
from .discovery import Discovery, DiscoveryUnavailable
from .schemas import (
    AreaInfo,
    AudioDeviceInfo,
    ErrorDetail,
    StatusResponse,
    SyncSettings,
)
from .sync import SyncManager, SyncNotRunning

router = Router()


@router.get(
    "/devices",
    response_model=list[AudioDeviceInfo],
    status_code=200,
    operation_id="list_devices",
    responses={503: {"model": ErrorDetail, "description": "Audio input unavailable"}},
    description="The audio inputs that can be passed as `device`.",
)
async def list_devices(discovery: Inject[Discovery]) -> list[AudioDeviceInfo]:
    try:
        return await discovery.devices()
    except DiscoveryUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@router.get(
    "/areas",
    response_model=list[AreaInfo],
    status_code=200,
    operation_id="list_areas",
    responses={503: {"model": ErrorDetail, "description": "Hue bridge unavailable"}},
    description="The Hue entertainment areas that can be passed as `area`.",
)
async def list_areas(discovery: Inject[Discovery]) -> list[AreaInfo]:
    try:
        return await discovery.areas()
    except DiscoveryUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@router.get(
    "/status", response_model=StatusResponse, status_code=200, operation_id="get_status"
)
async def status(manager: Inject[SyncManager]) -> StatusResponse:
    return StatusResponse(running=manager.running, area=manager.area)


@router.post(
    "/start",
    response_model=StatusResponse,
    status_code=200,
    operation_id="start_sync",
    responses={
        409: {"model": ErrorDetail, "description": "Cannot start the stream"},
        422: {
            "description": "Missing area or invalid settings",
            "content": {
                "application/json": {
                    "schema": {
                        "anyOf": [
                            {"$ref": "#/components/schemas/ErrorDetail"},
                            {"$ref": "#/components/schemas/HTTPValidationError"},
                        ]
                    }
                }
            },
        },
    },
)
async def start(
    request: SyncSettings,
    manager: Inject[SyncManager],
    defaults: Inject[DefaultsStore],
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
    "/stop",
    response_model=StatusResponse,
    status_code=200,
    operation_id="stop_sync",
    responses={409: {"model": ErrorDetail, "description": "No stream running"}},
)
async def stop(manager: Inject[SyncManager]) -> StatusResponse:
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
async def get_defaults(defaults: Inject[DefaultsStore]) -> SyncSettings:
    return defaults.current


@router.put(
    "/defaults",
    response_model=SyncSettings,
    status_code=200,
    operation_id="set_defaults",
)
async def set_defaults(
    request: SyncSettings, defaults: Inject[DefaultsStore]
) -> SyncSettings:
    return defaults.update(request)
