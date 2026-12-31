from fastapi_canon.error import Conflict, InvalidArgument, Unavailable

from .discovery import DiscoveryUnavailable
from .sync import AreaRequired, SyncAlreadyRunning, SyncNotRunning, SyncStartFailed

discovery_unavailable = Unavailable(DiscoveryUnavailable, detail=str)
area_required = InvalidArgument(
    AreaRequired,
    detail="area is required (pass it, or configure a default via PUT /defaults)",
)
sync_already_running = Conflict(SyncAlreadyRunning, detail=str)
sync_start_failed = Conflict(SyncStartFailed, detail=str)
sync_not_running = Conflict(SyncNotRunning, detail=str)
