from types import SimpleNamespace
from uuid import UUID

import pytest
from hueify.clip.models import (
    EntertainmentConfigurationUpdate,
    HueApiError,
    HueApiResponse,
    ResourceIdentifier,
    StreamAction,
)
from hueify.errors import BridgeError

from hue_beatsync import areas
from hue_beatsync.areas import AreaNotFoundError, EntertainmentArea


class Entertainment:
    def __init__(self, configurations, errors=()):
        self.configurations = configurations
        self.errors = list(errors)
        self.updates = []

    async def read_all(self):
        return self.configurations

    async def update(self, area_id, data):
        self.updates.append((area_id, data))
        return HueApiResponse[ResourceIdentifier](errors=self.errors, data=[])


class Hue:
    def __init__(self, entertainment):
        self.entertainment = entertainment
        self.clip = SimpleNamespace(entertainment=entertainment)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        pass


def configuration(name, *, active=False, channels=2):
    return SimpleNamespace(
        id=UUID(int=len(name)),
        name=name,
        is_streaming=active,
        channels=[object()] * channels,
    )


async def test_list_areas_returns_stable_product_models(monkeypatch):
    entertainment = Entertainment(
        [configuration("Studio", active=True), configuration("Music", channels=4)]
    )
    monkeypatch.setattr(areas, "Hue", lambda: Hue(entertainment))

    result = await areas.list_areas()

    assert result == [
        EntertainmentArea(str(UUID(int=5)), "Music", active=False, channels=4),
        EntertainmentArea(str(UUID(int=6)), "Studio", active=True, channels=2),
    ]


async def test_stop_area_releases_active_area(monkeypatch):
    configuration_ = configuration("Studio", active=True)
    entertainment = Entertainment([configuration_])
    monkeypatch.setattr(areas, "Hue", lambda: Hue(entertainment))

    stopped = await areas.stop_area("studio")

    assert stopped.active is False
    assert entertainment.updates == [
        (
            str(configuration_.id),
            EntertainmentConfigurationUpdate(action=StreamAction.STOP),
        )
    ]


async def test_stop_area_reports_a_stop_the_bridge_rejected(monkeypatch):
    entertainment = Entertainment(
        [configuration("Studio", active=True)],
        errors=[HueApiError(description="not the active streamer")],
    )
    monkeypatch.setattr(areas, "Hue", lambda: Hue(entertainment))

    with pytest.raises(BridgeError, match="not the active streamer"):
        await areas.stop_area("Studio")


async def test_stop_area_is_idempotent(monkeypatch):
    entertainment = Entertainment([configuration("Studio")])
    monkeypatch.setattr(areas, "Hue", lambda: Hue(entertainment))

    await areas.stop_area("Studio")

    assert entertainment.updates == []


async def test_unknown_area_lists_available_names(monkeypatch):
    entertainment = Entertainment([configuration("Studio"), configuration("Music")])
    monkeypatch.setattr(areas, "Hue", lambda: Hue(entertainment))

    with pytest.raises(AreaNotFoundError) as caught:
        await areas.stop_area("Kitchen")

    assert caught.value.areas == ("Music", "Studio")
