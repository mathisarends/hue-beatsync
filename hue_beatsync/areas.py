from dataclasses import dataclass, replace

from hueify import Hue
from hueify.clip.models import (
    EntertainmentConfiguration,
    EntertainmentConfigurationUpdate,
    StreamAction,
)

from .errors import BeatSyncError, InvalidSettingError


@dataclass(frozen=True, slots=True)
class EntertainmentArea:
    id: str
    name: str
    active: bool
    channels: int


class AreaNotFoundError(BeatSyncError):
    def __init__(self, wanted: str, areas: tuple[str, ...]) -> None:
        self.areas = areas
        known = ", ".join(areas) or "none"
        super().__init__(
            f"No entertainment area matches {wanted!r}. Available: {known}"
        )


async def list_areas() -> list[EntertainmentArea]:
    async with Hue() as hue:
        configurations = await hue.entertainment.read_all()
    return sorted(
        (_area(configuration) for configuration in configurations),
        key=lambda area: (area.name.casefold(), area.name),
    )


# smelt: ignore[visibility/prefer-private-symbol] -- Library API, see docs/python.md.
async def stop_area(wanted: str) -> EntertainmentArea:
    if not wanted.strip():
        raise InvalidSettingError("area must not be empty")

    async with Hue() as hue:
        configurations = await hue.entertainment.read_all()
        areas = [_area(configuration) for configuration in configurations]
        area = _find_area(wanted, areas)
        if area.active:
            stop = EntertainmentConfigurationUpdate(action=StreamAction.STOP)
            response = await hue.clip.entertainment.update(area.id, stop)
            response.raise_for_errors()
    return replace(area, active=False)


def _area(configuration: EntertainmentConfiguration) -> EntertainmentArea:
    return EntertainmentArea(
        id=str(configuration.id),
        name=configuration.name,
        active=configuration.is_streaming,
        channels=len(configuration.channels),
    )


def _find_area(wanted: str, areas: list[EntertainmentArea]) -> EntertainmentArea:
    normalized = wanted.strip().casefold()
    for area in areas:
        if area.id.casefold() == normalized or area.name.casefold() == normalized:
            return area
    names = sorted((area.name for area in areas), key=str.casefold)
    raise AreaNotFoundError(wanted, tuple(names))
