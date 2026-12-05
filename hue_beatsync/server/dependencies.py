from collections.abc import AsyncIterable
from contextlib import suppress

from dishka import Provider, Scope, make_async_container, provide

from .defaults import DefaultsStore, YmlDefaultsStore
from .discovery import Discovery, HueDiscovery
from .sync import BeatSyncManager, SyncManager, SyncNotRunning


class ManagerProvider(Provider):
    scope = Scope.APP
    discovery = provide(HueDiscovery, provides=Discovery)

    @provide
    async def sync_manager(self) -> AsyncIterable[SyncManager]:
        manager = BeatSyncManager()
        try:
            yield manager
        finally:
            with suppress(SyncNotRunning):
                await manager.stop()

    @provide
    def defaults_store(  # smelt: ignore[FWK002] -- Use the default path without DI.
        self,
    ) -> DefaultsStore:
        return YmlDefaultsStore()


container = make_async_container(ManagerProvider())
