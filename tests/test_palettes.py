import colorsys

import numpy as np
import pytest

from hue_beatsync import InvalidSettingError, VisualOptions, palette_names
from hue_beatsync.palettes import find_palette

POSITIONS = np.linspace(-1.0, 2.0, 301)


def test_palette_names_are_stable():
    assert palette_names() == ("vivid", "warm", "sunset", "ocean")


def test_visual_options_reject_an_unknown_palette():
    with pytest.raises(InvalidSettingError, match=r"unknown palette 'neon'.*vivid"):
        VisualOptions(palette="neon")


@pytest.mark.parametrize("name", palette_names())
@pytest.mark.parametrize("softness", [0.0, 0.4, 1.0])
def test_colors_never_dim_the_lamp_on_their_own(name, softness):
    palette = find_palette(name)

    colors = [palette.color(at, softness=softness) for at in POSITIONS]

    assert {max(color) for color in colors} == {255}


@pytest.mark.parametrize("name", palette_names())
def test_colors_fade_smoothly_around_the_whole_palette(name):
    palette = find_palette(name)

    colors = np.array([palette.color(at) for at in POSITIONS])

    assert np.abs(np.diff(colors, axis=0)).max() < 20
    assert palette.color(-1e-20) == palette.color(0.0) == palette.color(1.0)


@pytest.mark.parametrize("whiteness", [0.0, 0.25])
def test_vivid_is_the_full_color_wheel(whiteness):
    palette = find_palette("vivid")

    colors = [palette.color(at, softness=whiteness) for at in POSITIONS]

    wheel = [colorsys.hsv_to_rgb(at % 1.0, 1.0 - whiteness, 1.0) for at in POSITIONS]
    assert np.array(colors) == pytest.approx(255 * np.array(wheel), abs=1)


@pytest.mark.parametrize(
    ("name", "strongest", "weakest"),
    [("warm", "red", "blue"), ("ocean", "blue", "red")],
)
def test_a_palette_keeps_to_its_side_of_the_wheel(name, strongest, weakest):
    palette = find_palette(name)

    colors = [palette.color(at) for at in POSITIONS]

    gaps = [getattr(color, strongest) - getattr(color, weakest) for color in colors]
    assert min(gaps) > 100


@pytest.mark.parametrize("name", palette_names())
def test_a_fully_softened_color_is_the_white_of_its_palette(name):
    palette = find_palette(name)

    assert palette.color(0.3, softness=1.0) == palette.white
