from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple

from .errors import InvalidSettingError


class Rgb(NamedTuple):
    red: int
    green: int
    blue: int


@dataclass(frozen=True, slots=True)
class Palette:
    colors: tuple[Rgb, ...]
    white: Rgb

    def color(self, position: float, *, softness: float = 0.0) -> Rgb:
        count = len(self.colors)
        place = position % 1.0 * count
        index = int(place)
        first = self.colors[index % count]
        second = self.colors[(index + 1) % count]
        pure = _blend(first, second, place - index)
        return _at_full_value(_blend(pure, self.white, softness))


_PALETTES = {
    "vivid": Palette(
        colors=(
            Rgb(255, 0, 0),
            Rgb(255, 255, 0),
            Rgb(0, 255, 0),
            Rgb(0, 255, 255),
            Rgb(0, 0, 255),
            Rgb(255, 0, 255),
        ),
        white=Rgb(255, 255, 255),
    ),
    "warm": Palette(
        colors=(
            Rgb(255, 140, 40),
            Rgb(255, 85, 20),
            Rgb(255, 165, 80),
            Rgb(255, 110, 45),
        ),
        white=Rgb(255, 180, 107),
    ),
    "sunset": Palette(
        colors=(
            Rgb(255, 130, 30),
            Rgb(255, 60, 40),
            Rgb(255, 40, 120),
            Rgb(170, 50, 255),
            Rgb(255, 60, 90),
        ),
        white=Rgb(255, 190, 150),
    ),
    "ocean": Palette(
        colors=(
            Rgb(0, 180, 255),
            Rgb(0, 80, 255),
            Rgb(80, 60, 255),
            Rgb(0, 120, 255),
            Rgb(0, 255, 190),
        ),
        white=Rgb(170, 215, 255),
    ),
}


def find_palette(name: str) -> Palette:
    try:
        return _PALETTES[name]
    except KeyError as error:
        choices = ", ".join(palette_names())
        raise InvalidSettingError(
            f"unknown palette {name!r}; choose from {choices}"
        ) from error


def palette_names() -> tuple[str, ...]:
    return tuple(_PALETTES)


def _blend(
    first: Sequence[float], second: Sequence[float], share: float
) -> list[float]:
    return [a + (b - a) * share for a, b in zip(first, second, strict=True)]


def _at_full_value(channels: Sequence[float]) -> Rgb:
    scale = 255 / max(channels)
    red, green, blue = [round(channel * scale) for channel in channels]
    return Rgb(red, green, blue)
