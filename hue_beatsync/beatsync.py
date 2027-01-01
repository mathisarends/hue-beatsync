import asyncio
from contextlib import AsyncExitStack
from types import TracebackType
from typing import Self
from uuid import UUID

from hueify import Hue
from hueify.entertainment import EntertainmentArea, EntertainmentStream

from .analysis import SpectralAnalyzer, band_edges
from .audio import (
    AudioDevice,
    SoundDeviceCapture,
    resolve_device,
)
from .errors import (
    AreaBusyError,
    AudioInputError,
    InvalidSettingError,
    SyncStateError,
)
from .options import AnalysisOptions, VisualOptions
from .timing import fine_timer
from .visuals import Visual, channel_positions, create_visual

_DEFAULT_MODE = "pulse"
_DEFAULT_RATE = 50
_DEFAULT_ANALYSIS_OPTIONS = AnalysisOptions()
_DEFAULT_VISUAL_OPTIONS = VisualOptions(floor=0.12)
_FAILURE_POLL_INTERVAL_SECONDS = 0.05


class BeatSync:
    def __init__(
        self,
        area_name: str,
        *,
        device: int | str | AudioDevice | None = None,
        mode: str = _DEFAULT_MODE,
        rate: int = _DEFAULT_RATE,
        exclusive: bool = False,
        gain: float = 1.0,
        analysis_options: AnalysisOptions = _DEFAULT_ANALYSIS_OPTIONS,
        visual_options: VisualOptions = _DEFAULT_VISUAL_OPTIONS,
    ) -> None:
        _validate_area_name(area_name)
        self.area_name = area_name
        self.device = (
            device if isinstance(device, AudioDevice) else resolve_device(device)
        )
        self.mode = mode
        self.rate = rate
        self.visual_options = visual_options
        self.analyzer = SpectralAnalyzer(
            self.device.samplerate,
            sensitivity=analysis_options.sensitivity,
            edges=band_edges(analysis_options.max_frequency),
        )
        self.capture = SoundDeviceCapture(
            self.device, self.analyzer.feed, exclusive=exclusive, gain=gain
        )
        self.stream: EntertainmentStream | None = None
        self.visual: Visual | None = None
        self._stack: AsyncExitStack | None = None
        self._running = False

    async def __aenter__(self) -> Self:
        if self._stack is not None:
            raise SyncStateError("BeatSync is already open")

        stack = AsyncExitStack()
        try:
            stack.enter_context(fine_timer())
            hue = await stack.enter_async_context(Hue())
            area = await _find_area(hue, self.area_name)
            configuration = await area.read()
            if configuration.is_streaming:
                raise AreaBusyError(
                    f"Entertainment area {self.area_name!r} is already streaming"
                )

            self.stream = await stack.enter_async_context(area.stream(rate=self.rate))
            self.visual = create_visual(
                self.mode,
                channel_positions(self.stream.channels),
                self.analyzer,
                options=self.visual_options,
            )
            stack.enter_context(self.capture)
        except BaseException:
            await stack.aclose()
            raise

        self._stack = stack
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> bool | None:
        stack = self._stack
        self._stack = None
        if stack is None:
            return None
        return await stack.__aexit__(exc_type, exc_val, exc_tb)

    async def run(self, seconds: float | None = None) -> None:
        if self._running:
            raise SyncStateError("BeatSync is already running")
        if seconds is not None and seconds < 0:
            raise InvalidSettingError("seconds must not be negative")
        if self._stack is None or self.stream is None or self.visual is None:
            raise SyncStateError("use 'async with BeatSync(...)' before calling run()")

        self._running = True
        deadline: asyncio.Timeout = asyncio.timeout(seconds)
        try:
            try:
                async with deadline:
                    await self._run_stream(self.stream, self.visual)
            except TimeoutError:
                if not deadline.expired():
                    raise
        finally:
            self._running = False

    async def _run_stream(self, stream: EntertainmentStream, visual: Visual) -> None:
        stream_task = asyncio.create_task(stream.run(visual))
        failure_task = asyncio.create_task(self._wait_for_capture_failure())
        tasks = {stream_task, failure_task}
        try:
            done, pending = await asyncio.wait(
                tasks, return_when=asyncio.FIRST_COMPLETED
            )
            for task in pending:
                task.cancel()
            for task in done:
                failure = task.result()
                if failure is not None:
                    raise AudioInputError(
                        f"Audio capture failed: {failure}"
                    ) from failure
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _wait_for_capture_failure(self) -> BaseException:
        while self.capture.failure is None:  # noqa: ASYNC110 -- set by audio thread
            await asyncio.sleep(_FAILURE_POLL_INTERVAL_SECONDS)
        return self.capture.failure


async def _find_area(hue: Hue, wanted: str) -> EntertainmentArea:
    try:
        area_id = UUID(wanted)
    except ValueError:
        return await hue.entertainment.by_name(wanted)
    return hue.entertainment.by_id(area_id)


def _validate_area_name(area_name: str) -> None:
    if not area_name.strip():
        raise InvalidSettingError("area_name must not be empty")
