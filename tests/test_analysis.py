from itertools import pairwise

import numpy as np
import pytest

from hue_beatsync import (
    AudioFeatures,
    InvalidSettingError,
    SpectralAnalyzer,
    band_edges,
)


def test_band_edges_are_logarithmic():
    edges = band_edges(top=960.0, bottom=30.0)
    ratios = [high / low for low, high in pairwise(edges)]

    assert len(edges) == 6
    assert ratios == pytest.approx([2.0] * 5)


def test_band_edges_reject_invalid_range():
    with pytest.raises(InvalidSettingError, match="top frequency"):
        band_edges(top=30.0, bottom=30.0)


@pytest.mark.parametrize("samplerate, window_size", [(0, 128), (48_000, 0)])
def test_analyzer_rejects_invalid_dimensions(samplerate, window_size):
    with pytest.raises(InvalidSettingError):
        SpectralAnalyzer(samplerate, window_size=window_size)


def test_analyzer_rejects_malformed_band_edges():
    with pytest.raises(InvalidSettingError, match="6 increasing values"):
        SpectralAnalyzer(48_000, edges=(30.0, 100.0))


def test_silent_input_publishes_silent_features():
    analyzer = SpectralAnalyzer(48_000, window_size=128)

    analyzer.feed(np.zeros(64, dtype=np.float32), delta=64 / 48_000)

    assert analyzer.features.silent is True
    assert analyzer.features.loudness == 0.0
    assert analyzer.features.levels == (0.0,) * 5


def test_tone_publishes_normalized_features():
    rate = 48_000
    size = 2_048
    time = np.arange(size) / rate
    tone = np.sin(2 * np.pi * 440 * time).astype(np.float32) * 0.5
    analyzer = SpectralAnalyzer(rate, window_size=size)

    analyzer.feed(tone, delta=size / rate)

    features = analyzer.features
    assert features.silent is False
    assert 0.0 <= features.energy <= 1.0
    assert all(0.0 <= level <= 1.0 for level in features.levels)
    assert features.level("mid") > features.level("treble")


def test_audio_features_resolves_named_level():
    features = AudioFeatures(
        levels=(1, 2, 3, 4, 5),
        energy=0,
        centroid=0,
        beats=0,
        beat_strength=0,
        percussiveness=0,
        bpm=None,
        loudness=0,
        silent=False,
    )

    assert features.level("high mid") == 4


def _feed(analyzer, samples, rate=48_000, block=512):
    for start in range(0, len(samples) - block, block):
        analyzer.feed(samples[start : start + block], delta=block / rate)


def _ambient_pad(rate, seconds, amplitude=0.2, seed=0):
    generator = np.random.default_rng(seed)
    time = np.arange(int(rate * seconds)) / rate
    chord = sum(np.sin(2 * np.pi * partial * time) for partial in (110.0, 220.0, 660.0))
    noise = generator.standard_normal(len(time)) * 0.1
    return ((chord / 3 + noise) * amplitude).astype(np.float32)


def _pad_with_kicks(rate, seconds, interval=0.5, amplitude=0.2, seed=0):
    samples = _ambient_pad(rate, seconds, amplitude, seed)
    time = np.arange(int(rate * 0.12)) / rate
    kick = (np.sin(2 * np.pi * 60 * time) * np.exp(-time / 0.03)).astype(np.float32)
    for onset in np.arange(0.4, seconds - 0.2, interval):
        start = int(onset * rate)
        samples[start : start + len(kick)] += kick
    return samples


def _pad_with_claps(rate, seconds, interval=1.0, amplitude=0.2, seed=3):
    samples = _ambient_pad(rate, seconds, amplitude, seed)
    generator = np.random.default_rng(seed)
    time = np.arange(int(rate * 0.2)) / rate
    body = np.sin(2 * np.pi * 200 * time) * 0.5
    clap = (body + generator.standard_normal(len(time)) * 0.8) * np.exp(-time / 0.035)
    for onset in np.arange(0.75, seconds - 0.3, interval):
        start = int(onset * rate)
        samples[start : start + len(clap)] += clap.astype(np.float32)
    return samples


def _pad_with_sixteenth_hats(rate, seconds, interval=0.125, amplitude=0.15, seed=4):
    samples = _ambient_pad(rate, seconds, amplitude, seed)
    generator = np.random.default_rng(seed)
    time = np.arange(int(rate * 0.04)) / rate
    noise = generator.standard_normal(len(time))
    noise[1:] -= noise[:-1]
    hat = (noise * np.exp(-time / 0.006) * 0.5).astype(np.float32)
    for onset in np.arange(0.4, seconds - 0.2, interval):
        start = int(onset * rate)
        samples[start : start + len(hat)] += hat
    return samples


def test_ambient_material_does_not_produce_beats():
    rate = 48_000
    analyzer = SpectralAnalyzer(rate)

    _feed(analyzer, _ambient_pad(rate, 6.0), rate)

    assert analyzer.features.beats == 0
    assert analyzer.features.percussiveness < 0.15


def test_a_kick_drum_produces_beats():
    rate = 48_000
    analyzer = SpectralAnalyzer(rate)

    _feed(analyzer, _pad_with_kicks(rate, 8.0), rate)

    features = analyzer.features
    assert features.beats >= 6
    assert features.percussiveness > 0.15
    assert features.bpm == pytest.approx(120.0, abs=15.0)


def test_a_backbeat_of_claps_produces_beats_without_any_kick():
    rate = 48_000
    analyzer = SpectralAnalyzer(rate)

    _feed(analyzer, _pad_with_claps(rate, 8.0), rate)

    features = analyzer.features
    assert features.beats >= 5
    assert features.percussiveness > 0.5
    assert features.bpm is not None


def test_the_first_kick_of_a_drop_already_counts_as_a_beat():
    rate, block = 48_000, 512
    breakdown_ends = 16.0
    samples = np.concatenate(
        (
            _pad_with_kicks(rate, 8.0),
            _ambient_pad(rate, 8.0, seed=1),
            _pad_with_kicks(rate, 6.0, seed=2),
        )
    )
    first_kick = int((breakdown_ends + 0.4) * rate)
    analyzer = SpectralAnalyzer(rate)

    _feed(analyzer, samples[:first_kick], rate)
    before = analyzer.features.beats
    _feed(analyzer, samples[first_kick : first_kick + 4 * block], rate)

    assert analyzer.features.beats == before + 1
    assert analyzer.features.percussiveness >= 0.45


def test_fast_hi_hats_do_not_drive_the_room_at_their_own_rate():
    rate = 48_000
    analyzer = SpectralAnalyzer(rate)

    _feed(analyzer, _pad_with_sixteenth_hats(rate, 8.0), rate)

    assert analyzer.features.beats <= 2
    assert analyzer.features.bpm is None


def test_a_quiet_passage_after_a_loud_one_stays_visible():
    rate = 48_000
    analyzer = SpectralAnalyzer(rate)
    _feed(analyzer, _ambient_pad(rate, 2.0, amplitude=0.3), rate)

    _feed(analyzer, _ambient_pad(rate, 0.4, amplitude=0.03), rate)

    assert analyzer.features.silent is False
    assert analyzer.features.level("low mid") > 0.4


def test_quiet_music_is_not_mistaken_for_silence():
    rate = 48_000
    analyzer = SpectralAnalyzer(rate)

    _feed(analyzer, _ambient_pad(rate, 1.0, amplitude=0.006), rate)

    assert analyzer.features.silent is False


def test_a_short_gap_in_the_music_does_not_count_as_silence():
    rate = 48_000
    analyzer = SpectralAnalyzer(rate)
    _feed(analyzer, _pad_with_kicks(rate, 3.0, amplitude=0.25), rate)

    _feed(analyzer, np.zeros(int(rate * 0.8), dtype=np.float32), rate)

    assert analyzer.features.silent is False


def test_sustained_silence_is_reported():
    rate = 48_000
    analyzer = SpectralAnalyzer(rate)
    _feed(analyzer, _pad_with_kicks(rate, 3.0, amplitude=0.25), rate)

    _feed(analyzer, np.zeros(int(rate * 3.0), dtype=np.float32), rate)

    assert analyzer.features.silent is True


def _clocked_analyzer(rate=48_000):
    elapsed = [0.0]
    analyzer = SpectralAnalyzer(rate, clock=lambda: elapsed[0])

    def feed(samples, block=512):
        for start in range(0, len(samples) - block, block):
            analyzer.feed(samples[start : start + block], delta=block / rate)
            elapsed[0] += block / rate

    return analyzer, feed


def test_analyzer_predicts_the_next_kick():
    analyzer, feed = _clocked_analyzer()

    feed(_pad_with_kicks(48_000, 10.0))

    features = analyzer.features
    assert features.bpm == pytest.approx(120.0, abs=0.5)
    assert features.beat_confidence > 0.8
    first_kick, kick_interval = 0.4, 0.5
    late = (features.next_beat_at - first_kick) % kick_interval
    assert min(late, kick_interval - late) < 0.015


@pytest.mark.parametrize("material", [_ambient_pad, _pad_with_sixteenth_hats])
def test_analyzer_schedules_no_beats_on_material_without_a_kick(material):
    analyzer, feed = _clocked_analyzer()

    feed(material(48_000, 10.0))

    assert analyzer.features.next_beat_at is None
    assert analyzer.features.bpm is None


def _kick_error(due, first_kick=0.4, interval=0.5):
    late = (due - first_kick) % interval
    return min(late, interval - late)


def _kicks_against_an_equally_loud_offbeat(rate, seconds):
    samples = np.random.default_rng(5).standard_normal(int(rate * seconds)) * 1e-4
    time = np.arange(int(rate * 0.2)) / rate
    kick = np.sin(2 * np.pi * 60 * time) * np.exp(-time / 0.08)
    kick += np.sin(2 * np.pi * 200 * time) * np.exp(-time / 0.02)
    bass = sum(np.sin(2 * np.pi * 55 * n * time) / n for n in range(1, 6)) * 0.3
    for onset in np.arange(0.4, seconds - 0.5, 0.5):
        for sound, at in ((kick, onset), (bass, onset + 0.25)):
            start = int(at * rate)
            samples[start : start + len(sound)] += sound
    return samples.astype(np.float32)


def test_kicks_that_land_on_the_grid_are_trusted_despite_a_loud_offbeat():
    analyzer, feed = _clocked_analyzer()

    feed(_kicks_against_an_equally_loud_offbeat(48_000, 10.0))

    assert analyzer.features.beat_confidence < 0.4
    assert _kick_error(analyzer.features.next_beat_at) < 0.03


def _crash_into_a_pad(rate, seconds):
    samples = _ambient_pad(rate, seconds, seed=1)
    decay = np.exp(-np.arange(rate) / rate / 0.4)
    crash = np.random.default_rng(1).standard_normal(rate) * decay * 0.5
    samples[:rate] += crash.astype(np.float32)
    return samples


@pytest.mark.parametrize(
    "breakdown",
    [
        _ambient_pad(48_000, 10.0, seed=1),
        _crash_into_a_pad(48_000, 10.0),
        np.zeros(5 * 48_000, dtype=np.float32),
    ],
    ids=["pad", "crash", "silence"],
)
def test_the_grid_outlasts_a_breakdown_so_the_drop_lands_on_it(breakdown):
    analyzer, feed = _clocked_analyzer()
    feed(_pad_with_kicks(48_000, 10.0))

    feed(breakdown)
    feed(_ambient_pad(48_000, 0.5, seed=2))

    assert analyzer.features.bpm == pytest.approx(120.0, abs=1.0)
    assert _kick_error(analyzer.features.next_beat_at) < 0.04


def test_the_grid_is_let_go_when_the_drums_stay_away():
    analyzer, feed = _clocked_analyzer()
    feed(_pad_with_kicks(48_000, 8.0))

    feed(_ambient_pad(48_000, 21.0, seed=1))

    assert analyzer.features.next_beat_at is None
