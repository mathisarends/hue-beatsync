from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from fastapi_canon.testing import running

import hue_beatsync.server.dependencies as dependencies_module
from hue_beatsync.server.defaults import DefaultsStore, YmlDefaultsStore
from hue_beatsync.server.discovery import Discovery, HueDiscovery
from hue_beatsync.server.main import app, composition
from hue_beatsync.server.schemas import SyncSettings
from hue_beatsync.server.sync import BeatSyncManager, SyncManager


@pytest.mark.asyncio
async def test_provider_wires_production_adapters() -> None:
    async with running(app) as services:
        manager = await services.get(SyncManager)
        defaults = await services.get(DefaultsStore)
        discovery = await services.get(Discovery)

    assert isinstance(manager, BeatSyncManager)
    assert isinstance(defaults, YmlDefaultsStore)
    assert isinstance(discovery, HueDiscovery)


@pytest.mark.asyncio
async def test_defaults_are_saved_in_the_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    async with running(composition.build()) as services:
        defaults = await services.get(DefaultsStore)
        defaults.update(SyncSettings(area="Bühne"))

    assert (tmp_path / "beatsync.yml").read_text(encoding="utf-8") == "area: Bühne\n"
    async with running(composition.build()) as services:
        reloaded = await services.get(DefaultsStore)
        assert reloaded.current.area == "Bühne"


class _RunningManager:
    running = True
    area = "Office"
    stops = 0

    async def stop(self) -> None:
        self.running = False
        self.stops += 1


def test_provider_stops_a_running_manager_on_shutdown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = _RunningManager()
    monkeypatch.setattr(dependencies_module, "BeatSyncManager", lambda: manager)
    with TestClient(app) as client:
        assert client.get("/status").json() == {"running": True, "area": "Office"}
        assert manager.stops == 0

    assert manager.stops == 1
