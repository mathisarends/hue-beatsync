from collections.abc import AsyncIterable
from contextlib import suppress

from dishka import Provider, Scope, make_async_container, provide

from hue_beatsync.server.defaults import DefaultsStore, YmlDefaultsStore
from hue_beatsync.server.discovery import Discovery, HueDiscovery
from hue_beatsync.server.sync import BeatSyncManager, SyncManager, SyncNotRunning


class ManagerProvider(Provider):
    scope = Scope.APP

    @provide
    async def sync_manager(self) -> AsyncIterable[SyncManager]:
        manager = BeatSyncManager()
        try:
            yield manager
        finally:
            with suppress(SyncNotRunning):
                await manager.stop()

    @provide
    def defaults_store(self) -> DefaultsStore:
        return YmlDefaultsStore()

    @provide
    def discovery(self) -> Discovery:
        return HueDiscovery()


container = make_async_container(ManagerProvider())
