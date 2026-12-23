import numpy as np
import pytest

from hue_beatsync import InvalidSettingError
from hue_beatsync.lab.acoustics import through_a_room
from hue_beatsync.lab.signals import make_signal


def test_drums_come_with_the_beats_they_were_written_on():
    recording = make_signal("tempo_change")

    slow, fast = recording.sections
    assert (slow.bpm, fast.bpm) == (120.0, 140.0)
    assert slow.end == fast.start == 16.0
    assert len(recording.beats) == (8 + 10) * 4
    assert np.diff(recording.beats)[0] == pytest.approx(0.5)
    assert np.diff(recording.beats)[-1] == pytest.approx(60.0 / 140.0)


def test_a_signal_is_the_same_every_time():
    first, second = make_signal("dry_drums"), make_signal("dry_drums")

    assert np.array_equal(first.samples, second.samples)


def test_a_room_makes_the_music_quiet_and_dull():
    generator = np.random.default_rng(0)
    bright = generator.normal(0.0, 0.2, 48_000).astype(np.float32)

    heard = through_a_room(bright, 48_000, seed=1)

    def treble_share(samples):
        power = np.abs(np.fft.rfft(samples)) ** 2
        return power[len(power) // 2 :].sum() / power.sum()

    assert np.sqrt(np.mean(heard**2)) == pytest.approx(0.02, rel=0.05)
    assert treble_share(heard) < 0.1 * treble_share(bright)


def test_an_unknown_signal_lists_the_known_ones():
    with pytest.raises(InvalidSettingError, match="dry_drums"):
        make_signal("polka")
