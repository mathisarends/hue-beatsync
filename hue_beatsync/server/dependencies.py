from collections.abc import AsyncIterable
from contextlib import suppress
from pathlib import Path

from dishka import Provider, Scope, provide

from .credentials import HueSettings
from .defaults import DefaultsStore, YmlDefaultsStore
from .discovery import Discovery, HueDiscovery
from .sync import BeatSyncManager, SyncManager, SyncNotRunning


class ManagerProvider(Provider):
    scope = Scope.APP
    discovery = provide(HueDiscovery, provides=Discovery)

    @provide
    def hue_settings(self) -> HueSettings:
        return HueSettings()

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
        return YmlDefaultsStore(Path("beatsync.yml"))
