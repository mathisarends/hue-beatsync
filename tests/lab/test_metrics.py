import numpy as np
import pytest

from hue_beatsync import InvalidSettingError
from hue_beatsync.lab.metrics import Score, score, summarize
from hue_beatsync.lab.recording import Recording, Section
from hue_beatsync.lab.replay import Replay, ReplaySettings

RATE = 50
LATENCY = 0.1


def shown(flashes, *, seconds, bpm=np.nan, brightness=0.5):
    count = seconds * RATE
    beats = np.full(count, np.nan)
    for flash in flashes:
        beats[round(flash * RATE)] = 1.0
    return Replay(
        settings=ReplaySettings(),
        channels=(1,),
        times=np.arange(count) / RATE,
        colors=np.broadcast_to(np.reshape(brightness, (-1, 1, 1)), (count, 1, 3)),
        beats=beats,
        bpm=np.full(count, bpm),
        percussiveness=np.zeros(count),
        confidence=np.zeros(count),
        onsets=np.array([]),
    )


def heard(beats, *sections):
    return Recording(np.zeros(1), RATE, np.array(beats), sections)


BEATS = 1.0 + np.arange(16) * 0.5
STEADY = heard(BEATS, Section(1.0, 9.0, 120.0))


def test_a_flash_fired_its_latency_ahead_of_every_beat_is_perfect():
    result = shown(BEATS - LATENCY, seconds=10, bpm=120.0)

    item = score(result, STEADY, latency=LATENCY)

    assert item.f_measure == 1.0
    assert item.offset_ms == pytest.approx(0.0, abs=1e-6)
    assert item.lock_s == 0.0
    assert item.locked == 1.0
    assert item.tempo_ratio == 1.0
    assert item.false_per_min is None


def test_a_flash_that_only_reacts_lands_too_late_to_count():
    result = shown(BEATS, seconds=10)

    item = score(result, STEADY, latency=LATENCY)

    assert item.f_measure == 0.0
    assert item.locked == 0.0
    assert item.lock_s == 8.0


def test_the_lock_waits_for_four_hits_in_a_row():
    missed = 3
    result = shown(np.delete(BEATS, missed) - LATENCY, seconds=10)

    item = score(result, STEADY, latency=LATENCY)

    assert item.lock_s == pytest.approx((missed + 1) * 0.5)
    assert item.precision == 1.0
    assert item.recall == pytest.approx(15 / 16)


def test_flashes_without_a_beat_are_false_ones():
    calm = heard([], Section(0.0, 10.0))
    pumping = np.resize([0.2, 0.4], 10 * RATE)

    item = score(shown([1.0, 2.0], seconds=10, brightness=pumping), calm)

    assert item.false_per_min == pytest.approx(12.0)
    assert item.flicker == pytest.approx(0.2 * RATE, rel=0.01)
    assert item.f_measure is None


def test_a_recording_without_reference_beats_cannot_be_scored():
    with pytest.raises(InvalidSettingError, match="reference beats"):
        score(shown([], seconds=1), Recording(np.zeros(1), RATE))


def test_the_summary_averages_what_applies_and_ignores_the_sign_of_an_offset():
    early, late = Score(offset_ms=-20.0, f_measure=0.5), Score(offset_ms=10.0)

    summary = summarize([early, late])

    assert summary["offset_ms"] == 15.0
    assert summary["f_measure"] == 0.5
    assert summary["flicker"] is None
