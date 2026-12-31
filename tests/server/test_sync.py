import asyncio
from typing import Any, Self

import pytest
from hueify.errors import AmbiguousResourceError, BridgeConnectionError
from structlog.testing import capture_logs

import hue_beatsync.server.sync as sync_module
from hue_beatsync import (
    AnalysisOptions,
    AreaBusyError,
    AudioInputError,
    InvalidSettingError,
    SyncStateError,
    VisualOptions,
)
from hue_beatsync.server.schemas import (
    ResolvedAnalysis,
    ResolvedAudio,
    ResolvedSettings,
    ResolvedVisual,
)
from hue_beatsync.server.sync import (
    AreaRequired,
    BeatSyncManager,
    SyncAlreadyRunning,
    SyncNotRunning,
    SyncStartFailed,
)


class FakeBeatSync:
    def __init__(self, area: str, **options: Any) -> None:
        self.area_name = area
        self.options = options
        self.entered = False
        self.exited = False
        self.finish = asyncio.Event()
        self.closed = asyncio.Event()
        self.error: Exception | None = None

    async def __aenter__(self) -> Self:
        self.entered = True
        return self

    async def __aexit__(self, *args: object) -> None:
        self.exited = True
        self.closed.set()

    async def run(self) -> None:
        await self.finish.wait()
        if self.error is not None:
            raise self.error


@pytest.fixture
def beatsyncs(monkeypatch: pytest.MonkeyPatch) -> list[FakeBeatSync]:
    created: list[FakeBeatSync] = []

    def create(area: str, **options: Any) -> FakeBeatSync:
        beatsync = FakeBeatSync(area, **options)
        created.append(beatsync)
        return beatsync

    monkeypatch.setattr(sync_module, "BeatSync", create)
    return created


@pytest.mark.asyncio
async def test_start_forwards_resolved_settings_and_stop_cleans_up(
    beatsyncs: list[FakeBeatSync],
) -> None:
    settings = ResolvedSettings(
        area="Office",
        audio=ResolvedAudio(device=3, exclusive=True, gain=1.4),
        analysis=ResolvedAnalysis(
            sensitivity=1.5,
            gamma=0.9,
            floor=0.2,
            max_frequency=12_000,
        ),
        visual=ResolvedVisual(
            mode="sweep",
            rate=30,
            lead=0.15,
            palette="warm",
            brightness=30,
            intensity=80,
        ),
    )
    manager = BeatSyncManager()

    await manager.start(settings)
    await asyncio.sleep(0)

    beatsync = beatsyncs[0]
    assert manager.running is True
    assert manager.area == "Office"
    assert beatsync.entered is True
    assert beatsync.options == {
        "device": 3,
        "mode": "sweep",
        "rate": 30,
        "exclusive": True,
        "gain": 1.4,
        "analysis_options": AnalysisOptions(sensitivity=1.5, max_frequency=12_000),
        "visual_options": VisualOptions(
            gamma=0.9,
            floor=0.2,
            lead=0.15,
            palette="warm",
            brightness=30,
            intensity=80,
        ),
    }

    await manager.stop()

    assert manager.running is False
    assert manager.area is None
    assert beatsync.exited is True


@pytest.mark.parametrize("area", [None, ""])
async def test_start_rejects_missing_area(
    beatsyncs: list[FakeBeatSync], area: str | None
) -> None:
    manager = BeatSyncManager()

    with pytest.raises(AreaRequired, match="area is required"):
        await manager.start(ResolvedSettings(area=area))

    assert beatsyncs == []


@pytest.mark.parametrize(
    "error",
    [
        AreaBusyError("area is already streaming"),
        ValueError("invalid mode"),
        RuntimeError("bridge rejected stream"),
        BridgeConnectionError("bridge offline"),
        AmbiguousResourceError("two areas are named 'Zimmer'"),
    ],
)
async def test_start_reports_a_failed_connection_and_can_be_retried(
    beatsyncs: list[FakeBeatSync], monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    async def fail_to_open(_stream: FakeBeatSync) -> FakeBeatSync:
        raise error

    manager = BeatSyncManager()
    with monkeypatch.context() as patch:
        patch.setattr(FakeBeatSync, "__aenter__", fail_to_open)
        with pytest.raises(SyncStartFailed) as failed:
            await manager.start(ResolvedSettings(area="Office"))

    assert str(failed.value) == str(error)
    assert failed.value.__cause__ is error
    assert manager.running is False
    await manager.start(ResolvedSettings(area="Office"))
    assert len(beatsyncs) == 2
    await manager.stop()


async def test_start_reports_a_rejected_audio_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def reject(_area: str, **_options: Any) -> FakeBeatSync:
        raise AudioInputError("no input matches 'Mixer'")

    monkeypatch.setattr(sync_module, "BeatSync", reject)
    manager = BeatSyncManager()

    with pytest.raises(SyncStartFailed, match="no input matches 'Mixer'"):
        await manager.start(ResolvedSettings(area="Office"))

    assert manager.running is False


@pytest.mark.asyncio
async def test_start_rejects_a_second_running_sync(
    beatsyncs: list[FakeBeatSync],
) -> None:
    manager = BeatSyncManager()
    await manager.start(ResolvedSettings(area="Office"))

    with pytest.raises(SyncAlreadyRunning, match="Office"):
        await manager.start(ResolvedSettings(area="Kitchen"))

    assert len(beatsyncs) == 1
    await manager.stop()


@pytest.mark.asyncio
async def test_stop_rejects_when_no_sync_is_running() -> None:
    manager = BeatSyncManager()

    with pytest.raises(SyncNotRunning, match="no sync is running"):
        await manager.stop()


@pytest.mark.parametrize(
    "error",
    [
        None,
        RuntimeError("audio input disconnected"),
        InvalidSettingError("invalid duration"),
        SyncStateError("stream closed"),
    ],
)
async def test_completed_stream_releases_its_context_and_can_restart(
    beatsyncs: list[FakeBeatSync], error: Exception | None
) -> None:
    manager = BeatSyncManager()
    await manager.start(ResolvedSettings(area="Office"))
    stream = beatsyncs[0]
    stream.error = error
    stream.finish.set()
    await asyncio.wait_for(stream.closed.wait(), timeout=1)

    assert manager.running is False
    assert manager.area is None
    await manager.start(ResolvedSettings(area="Office"))
    await manager.stop()
    assert len(beatsyncs) == 2
    assert all(stream.exited for stream in beatsyncs)


async def test_failed_stream_is_logged_with_its_area(
    beatsyncs: list[FakeBeatSync],
) -> None:
    manager = BeatSyncManager()
    await manager.start(ResolvedSettings(area="Office"))
    stream = beatsyncs[0]
    stream.error = RuntimeError("audio input disconnected")

    with capture_logs() as logs:
        stream.finish.set()
        await asyncio.wait_for(stream.closed.wait(), timeout=1)

    assert logs == [
        {
            "event": "sync.stream_failed",
            "area": "Office",
            "exc_info": True,
            "log_level": "error",
        }
    ]


async def test_failed_close_is_logged_with_its_area(
    beatsyncs: list[FakeBeatSync], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fail_to_close(_stream: FakeBeatSync, *_args: object) -> None:
        raise RuntimeError("bridge unreachable")

    monkeypatch.setattr(FakeBeatSync, "__aexit__", fail_to_close)
    manager = BeatSyncManager()
    await manager.start(ResolvedSettings(area="Office"))

    with capture_logs() as logs, pytest.raises(RuntimeError, match="unreachable"):
        await manager.stop()

    assert len(beatsyncs) == 1
    assert manager.running is False
    assert logs == [
        {
            "event": "sync.close_failed",
            "area": "Office",
            "exc_info": True,
            "log_level": "error",
        }
    ]


async def test_start_rejects_overlap_during_bridge_connection(
    beatsyncs: list[FakeBeatSync], monkeypatch: pytest.MonkeyPatch
) -> None:
    connecting = asyncio.Event()
    connected = asyncio.Event()

    async def enter(stream: FakeBeatSync) -> FakeBeatSync:
        connecting.set()
        await connected.wait()
        return stream

    monkeypatch.setattr(FakeBeatSync, "__aenter__", enter)
    manager = BeatSyncManager()
    first = asyncio.create_task(manager.start(ResolvedSettings(area="Office")))
    await asyncio.wait_for(connecting.wait(), timeout=1)
    second = asyncio.create_task(manager.start(ResolvedSettings(area="Kitchen")))
    await asyncio.sleep(0)
    connected.set()

    await asyncio.wait_for(first, timeout=1)
    with pytest.raises(SyncAlreadyRunning, match="Office"):
        await asyncio.wait_for(second, timeout=1)
    assert len(beatsyncs) == 1
    await manager.stop()


async def test_stop_waits_for_cleanup_before_a_start_can_proceed(
    beatsyncs: list[FakeBeatSync], monkeypatch: pytest.MonkeyPatch
) -> None:
    closing = asyncio.Event()
    allow_close = asyncio.Event()
    original_exit = FakeBeatSync.__aexit__

    async def exit_stream(stream: FakeBeatSync, *args: object) -> None:
        closing.set()
        await allow_close.wait()
        await original_exit(stream, *args)

    monkeypatch.setattr(FakeBeatSync, "__aexit__", exit_stream)
    manager = BeatSyncManager()
    await manager.start(ResolvedSettings(area="Office"))
    beatsyncs[0].finish.set()
    await asyncio.wait_for(closing.wait(), timeout=1)

    stop = asyncio.create_task(manager.stop())
    await asyncio.sleep(0)
    restart = asyncio.create_task(manager.start(ResolvedSettings(area="Kitchen")))
    await asyncio.sleep(0)
    assert not stop.done()
    assert len(beatsyncs) == 1

    allow_close.set()
    await asyncio.wait_for(stop, timeout=1)
    await asyncio.wait_for(restart, timeout=1)
    assert beatsyncs[0].exited
    assert manager.area == "Kitchen"
    await manager.stop()
