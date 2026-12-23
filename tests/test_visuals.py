import colorsys
from types import SimpleNamespace
from unittest.mock import create_autospec

import numpy as np
import pytest
from hueify.entertainment import Frame

from hue_beatsync import (
    AudioFeatures,
    InvalidSettingError,
    Pulse,
    SpectralAnalyzer,
    Spectrum,
    Sweep,
    VisualOptions,
    channel_positions,
    create_visual,
    visual_names,
)


@pytest.fixture
def analyzer():
    return SpectralAnalyzer(48_000, window_size=128)


@pytest.mark.parametrize(
    ("name", "expected"),
    [("spectrum", Spectrum), ("pulse", Pulse), ("sweep", Sweep)],
)
def test_create_visual(name, expected, analyzer):
    assert isinstance(create_visual(name, {1: -1.0, 2: 1.0}, analyzer), expected)


def test_visual_names_are_stable():
    assert visual_names() == ("spectrum", "pulse", "sweep")


def test_create_visual_rejects_unknown_name(analyzer):
    with pytest.raises(InvalidSettingError, match="unknown visual"):
        create_visual("missing", {1: 0.0}, analyzer)


def features(**overrides):
    defaults = {
        "levels": (0.8, 0.6, 0.4, 0.2, 0.1),
        "energy": 0.5,
        "centroid": 0.4,
        "beats": 1,
        "beat_strength": 0.8,
        "percussiveness": 0.9,
        "bpm": 120.0,
        "loudness": 0.3,
        "silent": False,
    }
    return AudioFeatures(**(defaults | overrides))


def run(visual, analyzer, snapshot, seconds=1.0, delta=0.02):
    frame = frame_with_hueify_signatures()
    analyzer._features = snapshot
    for _ in range(round(seconds / delta)):
        visual.render(frame, SimpleNamespace(delta=delta))
    return frame


def frame_with_hueify_signatures():
    return create_autospec(Frame, instance=True)


def brightnesses(frame):
    return [call.kwargs["brightness_fraction"] for call in frame.set.call_args_list]


def colors(frame):
    return [call.args[1] for call in frame.set.call_args_list]


@pytest.mark.parametrize("name", visual_names())
def test_visual_renders_each_channel(name, analyzer):
    visual = create_visual(name, {1: -1.0, 2: 1.0}, analyzer)
    analyzer._features = features()
    frame = frame_with_hueify_signatures()

    visual.render(frame, SimpleNamespace(delta=0.02))

    assert frame.set.call_count == 2


@pytest.mark.parametrize("name", visual_names())
@pytest.mark.parametrize("brightness", [0.0, 20.0])
def test_brightness_scales_every_frame_without_changing_colors(
    name, brightness, analyzer
):
    positions = {1: -1.0, 2: 1.0}
    full = create_visual(name, positions, analyzer, options=VisualOptions(intensity=65))
    dim = create_visual(
        name,
        positions,
        analyzer,
        options=VisualOptions(intensity=65, brightness=brightness),
    )
    snapshot = features()

    reference = run(full, analyzer, snapshot)
    actual = run(dim, analyzer, snapshot)

    assert colors(actual) == colors(reference)
    assert brightnesses(actual) == pytest.approx(
        [level * brightness / 100 for level in brightnesses(reference)]
    )


@pytest.mark.parametrize("name", visual_names())
def test_intensity_sets_how_far_the_lights_swing_around_a_resting_level(name, analyzer):
    positions = {1: -1.0, 2: 1.0}
    rest = 0.6 * 0.8
    visuals = [
        create_visual(
            name,
            positions,
            analyzer,
            options=VisualOptions(brightness=80, intensity=intensity),
        )
        for intensity in (0, 25, 100)
    ]
    quiet = features(beats=0, levels=(0.0,) * 5, energy=0, centroid=0, silent=True)
    steady, subtle, full = [frame_with_hueify_signatures() for _ in visuals]
    for visual, frame in zip(visuals, (steady, subtle, full), strict=True):
        for snapshot in (quiet, features()):
            analyzer._features = snapshot
            for _ in range(50):
                visual.render(frame, SimpleNamespace(delta=0.02))

    assert len(set(colors(steady)[::2])) == len(set(colors(steady)[1::2])) == 1
    assert brightnesses(steady) == pytest.approx([rest] * steady.set.call_count)
    assert max(brightnesses(full)) - min(brightnesses(full)) > 0.1
    assert brightnesses(subtle) == pytest.approx(
        [rest + 0.25 * (level - rest) for level in brightnesses(full)]
    )


def saturation(color):
    return colorsys.rgb_to_hsv(*color)[1]


@pytest.mark.parametrize("name", visual_names())
def test_low_intensity_softens_the_colors(name, analyzer):
    def garishness(intensity):
        options = VisualOptions(intensity=intensity)
        visual = create_visual(name, {1: -1.0, 2: 1.0}, analyzer, options=options)
        return max(map(saturation, colors(run(visual, analyzer, features()))))

    assert garishness(25) < 0.75 < 0.85 < garishness(100)


def test_low_intensity_slows_the_color_changes(analyzer):
    def hue_turned(intensity):
        options = VisualOptions(intensity=intensity)
        visual = create_visual("pulse", {1: 0.0}, analyzer, options=options)
        start = visual._hue.value
        for beat in range(1, 9):
            run(visual, analyzer, features(beats=beat, percussiveness=0.3), seconds=0.5)
        return visual._hue.value - start

    assert 0.05 < hue_turned(25) < 0.1


def test_low_intensity_keeps_sweep_waves_close_to_the_background(analyzer):
    def sharpest_cut(intensity):
        options = VisualOptions(intensity=intensity, floor=0.0)
        visual = create_visual("sweep", {1: 0.0}, analyzer, options=options)
        beat = features(energy=0.0, beats=analyzer.features.beats + 1)
        painted = np.array(colors(run(visual, analyzer, beat)))
        return np.abs(np.diff(painted, axis=0)).max()

    assert 0 < sharpest_cut(25) < 40
    assert sharpest_cut(100) > 100


@pytest.mark.parametrize("name", visual_names())
@pytest.mark.parametrize("intensity", [0, 25, 100])
def test_every_visual_stays_within_a_warm_palette(name, intensity, analyzer):
    options = VisualOptions(intensity=intensity, palette="warm")
    visual = create_visual(name, {1: -1.0, 2: 1.0}, analyzer, options=options)
    painted = []

    for beat in range(1, 21):
        painted += colors(run(visual, analyzer, features(beats=beat), seconds=0.5))

    red, green, blue = np.array(painted).T
    assert (red - green).min() > 0
    assert (green - blue).min() > 0


@pytest.mark.parametrize("setting", ["brightness", "intensity"])
@pytest.mark.parametrize("value", [-0.01, 100.01, float("nan")])
def test_visual_options_reject_invalid_percentages(setting, value):
    with pytest.raises(InvalidSettingError, match=setting):
        VisualOptions(**{setting: value})


@pytest.mark.parametrize("name", visual_names())
def test_quiet_audio_still_reaches_the_visible_range(name, analyzer):
    visual = create_visual(name, {1: 0.0}, analyzer, options=VisualOptions(floor=0.2))

    quiet = features(levels=(0.02,) * 5, energy=0.02, percussiveness=0.0)

    frame = run(visual, analyzer, quiet, seconds=2.0)

    assert min(brightnesses(frame)[-5:]) >= 0.19


@pytest.mark.parametrize("name", visual_names())
def test_silence_settles_to_a_dim_visible_glow(name, analyzer):
    visual = create_visual(name, {1: 0.0}, analyzer, options=VisualOptions(floor=0.2))
    run(visual, analyzer, features())
    silent = features(levels=(0.0,) * 5, energy=0.0, silent=True, percussiveness=0.0)

    frame = run(visual, analyzer, silent, seconds=8.0)

    assert 0.1 < brightnesses(frame)[-1] < 0.15


def test_pulse_eases_between_hues_on_calm_material(analyzer):
    visual = create_visual("pulse", {1: 0.0}, analyzer)
    run(visual, analyzer, features(beats=1, percussiveness=0.2), seconds=0.02)

    frame = run(visual, analyzer, features(beats=2, percussiveness=0.2), seconds=0.06)

    steps = colors(frame)
    assert len(set(steps)) > 1
    assert steps[0] != steps[-1]


def test_fast_beats_do_not_retarget_an_unfinished_hue_transition(analyzer):
    visual = create_visual("pulse", {1: 0.0}, analyzer)
    run(visual, analyzer, features(beats=1, percussiveness=0.2), seconds=0.02)
    target = visual._hue.target

    for beat in range(2, 5):
        run(visual, analyzer, features(beats=beat, percussiveness=0.2), seconds=0.1)

    assert visual._hue.target == target


def test_beats_in_a_calm_passage_only_nudge_the_hue(analyzer):
    visual = create_visual("pulse", {1: 0.0}, analyzer)
    start = visual._hue.value

    run(visual, analyzer, features(beats=1, percussiveness=0.03), seconds=1.0)

    assert start < visual._hue.value < start + 0.05


def test_sweep_sends_softer_waves_through_a_calm_passage(analyzer):
    def wave_peak(percussiveness):
        visual = create_visual(
            "sweep", {1: 0.0}, analyzer, options=VisualOptions(floor=0.0)
        )
        calm = features(energy=0.0, beats=0, percussiveness=percussiveness)
        run(visual, analyzer, calm)
        beat = features(energy=0.0, beats=1, percussiveness=percussiveness)
        return max(brightnesses(run(visual, analyzer, beat)))

    assert 0.2 < wave_peak(0.0) < 0.5 * wave_peak(0.9)


def test_pulse_flashes_at_full_strength_in_the_beat_frame(analyzer):
    visual = create_visual(
        "pulse", {1: 0.0}, analyzer, options=VisualOptions(floor=0.0)
    )
    quiet = features(levels=(0.0,) * 5, energy=0.0, beats=0)
    run(visual, analyzer, quiet, seconds=1.0)

    beat = features(
        levels=(0.0,) * 5,
        energy=0.0,
        beats=1,
        beat_strength=1.0,
        percussiveness=1.0,
    )
    frame = run(visual, analyzer, beat, seconds=0.02)

    assert brightnesses(frame)[0] == pytest.approx(0.85, abs=0.01)


def test_pulse_cuts_to_the_next_hue_on_a_beat_that_hits(analyzer):
    visual = create_visual("pulse", {1: 0.0}, analyzer)
    run(visual, analyzer, features(beats=1), seconds=0.02)

    frame = run(visual, analyzer, features(beats=2), seconds=0.06)

    steps = colors(frame)
    assert steps[0] == steps[-1]
    assert visual._hue.value == visual._hue.target


@pytest.mark.parametrize("name", visual_names())
def test_percussive_material_goes_darker_between_hits_than_ambient(name, analyzer):
    def resting_brightness(percussiveness):
        visual = create_visual(
            name, {1: 0.0}, analyzer, options=VisualOptions(floor=0.2)
        )
        between_hits = features(
            levels=(0.0,) * 5, energy=0.0, beats=0, percussiveness=percussiveness
        )
        return brightnesses(run(visual, analyzer, between_hits, seconds=2.0))[-1]

    assert resting_brightness(0.9) < resting_brightness(0.0) * 0.5


def test_pulse_pumps_a_steady_kick_against_a_sustained_bassline(analyzer):
    visual = create_visual(
        "pulse", {1: 0.0}, analyzer, options=VisualOptions(floor=0.18)
    )
    bassline = (0.4, 1.0, 0.5, 0.3, 0.2)
    measured = []
    for beat in range(1, 9):
        frame = run(
            visual,
            analyzer,
            features(levels=bassline, beats=beat, percussiveness=0.55),
            seconds=0.5,
        )
        measured = brightnesses(frame)

    assert max(measured) > 4 * min(measured)


def test_crowded_beats_flash_weaker_than_spaced_ones(analyzer):
    quiet = features(levels=(0.0,) * 5, energy=0.0)

    def peak_at(gap_seconds):
        visual = create_visual(
            "pulse", {1: 0.0}, analyzer, options=VisualOptions(floor=0.0)
        )
        run(visual, analyzer, quiet, seconds=2.0)
        steps = max(round(gap_seconds / 0.02), 1)
        beat = 0

        def cycle(frame):
            nonlocal beat
            beat += 1
            for _ in range(steps):
                analyzer._features = features(levels=(0.0,) * 5, energy=0.0, beats=beat)
                visual.render(frame, SimpleNamespace(delta=0.02))

        for _ in range(5):
            cycle(frame_with_hueify_signatures())
        measured = frame_with_hueify_signatures()
        cycle(measured)
        return max(brightnesses(measured))

    assert peak_at(0.5) > peak_at(0.12) * 1.5


def test_visual_options_reject_a_floor_outside_the_range():
    with pytest.raises(InvalidSettingError, match="floor"):
        VisualOptions(floor=1.0)


def test_channel_positions_uses_entertainment_geometry():
    channels = [
        SimpleNamespace(channel_id=3, position=SimpleNamespace(x=-0.5)),
        SimpleNamespace(channel_id=7, position=SimpleNamespace(x=0.75)),
    ]

    assert channel_positions(channels) == {3: -0.5, 7: 0.75}


@pytest.mark.parametrize("positions, gamma", [({}, 1.0), ({1: 0.0}, 0.0)])
def test_visual_rejects_invalid_configuration(positions, gamma, analyzer):
    with pytest.raises(InvalidSettingError):
        Pulse(positions, analyzer, VisualOptions(gamma=gamma))


@pytest.mark.parametrize("travel, width", [(0.0, 0.25), (0.7, 0.0)])
def test_sweep_rejects_invalid_motion(travel, width, analyzer):
    with pytest.raises(InvalidSettingError):
        Sweep({1: 0.0}, analyzer, travel=travel, width=width)


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def predicted(due, **overrides):
    defaults = {
        "levels": (0.0,) * 5,
        "energy": 0.0,
        "beats": 0,
        "percussiveness": 1.0,
        "beat_confidence": 1.0,
        "next_beat_at": due,
    }
    return features(**(defaults | overrides))


def warmed_up(analyzer, **options):
    visual = create_visual(
        "pulse", {1: 0.0}, analyzer, options=VisualOptions(floor=0.0, **options)
    )
    run(visual, analyzer, predicted(100.0), seconds=2.0)
    return visual


def flashed(visual, analyzer, clock, snapshot, at):
    clock.now = at
    frame = run(visual, analyzer, snapshot, seconds=0.02)
    return brightnesses(frame)[0] > 0.5


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def clocked(clock):
    return SpectralAnalyzer(48_000, window_size=128, clock=clock)


def test_a_predicted_beat_fires_its_lead_ahead(clocked, clock):
    visual = warmed_up(clocked, lead=0.1)
    beat = predicted(10.0)

    assert not flashed(visual, clocked, clock, beat, at=9.88)
    assert flashed(visual, clocked, clock, beat, at=9.91)


def test_a_predicted_beat_fires_in_the_frame_closest_to_its_lead(clocked, clock):
    visual = warmed_up(clocked, lead=0.1)
    beat = predicted(10.0)

    assert not flashed(visual, clocked, clock, beat, at=9.885)
    assert flashed(visual, clocked, clock, beat, at=9.895)


def test_a_predicted_beat_fires_once_while_its_prediction_wobbles(clocked, clock):
    visual = warmed_up(clocked, lead=0.1)
    flashed(visual, clocked, clock, predicted(10.0), at=9.91)
    run(visual, clocked, predicted(10.0), seconds=1.0)

    assert not flashed(visual, clocked, clock, predicted(10.004), at=9.95)
    assert flashed(visual, clocked, clock, predicted(10.5), at=10.4)


def test_detected_beats_do_not_fire_while_beats_are_predicted(clocked, clock):
    visual = warmed_up(clocked)

    assert not flashed(visual, clocked, clock, predicted(10.0, beats=1), at=9.0)


def test_visual_options_reject_a_negative_lead():
    with pytest.raises(InvalidSettingError, match="lead"):
        VisualOptions(lead=-0.1)
