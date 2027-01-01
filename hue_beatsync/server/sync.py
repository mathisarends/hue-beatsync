import asyncio
from typing import Protocol

import structlog
from hueify.errors import HueifyError

from hue_beatsync import (
    AnalysisOptions,
    BeatSync,
    BeatSyncError,
    InvalidSettingError,
    VisualOptions,
)

from .schemas import ResolvedSettings

logger = structlog.get_logger(__name__)


class AreaRequired(InvalidSettingError):
    pass


class SyncStartFailed(BeatSyncError):
    pass


class SyncAlreadyRunning(BeatSyncError):
    pass


class SyncNotRunning(BeatSyncError):
    pass


class SyncManager(Protocol):
    @property
    def running(self) -> bool:
        """Whether the manager still owns the stream, including during cleanup."""

    @property
    def area(self) -> str | None:
        """The selected area name or ID while the manager owns a stream."""

    async def start(self, settings: ResolvedSettings) -> None:
        """Open one stream or raise if another stream already owns the manager."""

    async def stop(self) -> None:
        """Stop playback and wait until the bridge and audio input are released."""


class BeatSyncManager(SyncManager):
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._area: str | None = None
        self._stream: asyncio.Task[None] | None = None
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self._task is not None

    @property
    def area(self) -> str | None:
        return self._area

    async def start(self, settings: ResolvedSettings) -> None:
        if not settings.area:
            raise AreaRequired("area is required")
        async with self._lock:
            if self.running:
                raise SyncAlreadyRunning(f"already streaming to {self.area!r}")
            beatsync = await _open(settings.area, settings)
            self._area = beatsync.area_name
            self._stream = asyncio.create_task(self._play(beatsync))
            self._task = asyncio.create_task(self._finish(beatsync, self._stream))
            self._task.add_done_callback(_observe_cleanup)

    async def stop(self) -> None:
        async with self._lock:
            if self._stream is None or self._task is None:
                raise SyncNotRunning("no sync is running")
            playback, cleanup = self._stream, self._task
            playback.cancel()
            await asyncio.shield(cleanup)

    async def _play(self, beatsync: BeatSync) -> None:
        try:
            await beatsync.run()
        except Exception:
            logger.exception("sync.stream_failed", area=self.area)

    async def _finish(self, beatsync: BeatSync, stream: asyncio.Task[None]) -> None:
        try:
            await stream
        except asyncio.CancelledError:
            pass
        finally:
            try:
                await beatsync.__aexit__(None, None, None)
            except Exception:
                logger.exception("sync.close_failed", area=self.area)
                raise
            finally:
                self._area = None
                self._stream = None
                self._task = None


async def _open(area: str, settings: ResolvedSettings) -> BeatSync:
    try:
        beatsync = BeatSync(
            area,
            device=settings.audio.device,
            mode=settings.visual.mode,
            rate=settings.visual.rate,
            exclusive=settings.audio.exclusive,
            gain=settings.audio.gain,
            analysis_options=AnalysisOptions(
                sensitivity=settings.analysis.sensitivity,
                max_frequency=settings.analysis.max_frequency,
            ),
            visual_options=VisualOptions(
                gamma=settings.analysis.gamma,
                floor=settings.analysis.floor,
                lead=settings.visual.lead,
                palette=settings.visual.palette,
                brightness=settings.visual.brightness,
                intensity=settings.visual.intensity,
            ),
        )
        await beatsync.__aenter__()
    except (BeatSyncError, HueifyError, RuntimeError, ValueError) as error:
        raise SyncStartFailed(str(error)) from error
    return beatsync


def _observe_cleanup(task: asyncio.Task[None]) -> None:
    if not task.cancelled():
        task.exception()
