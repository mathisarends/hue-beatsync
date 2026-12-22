from collections.abc import Callable
from dataclasses import replace

from hue_beatsync.errors import InvalidSettingError

from . import grooves
from .acoustics import through_a_room
from .arrangement import BEATS_PER_BAR, Arrangement
from .recording import Recording

_SAMPLERATE = 48_000


def make_signal(name: str) -> Recording:
    try:
        build = _SIGNALS[name]
    except KeyError as error:
        choices = ", ".join(signal_names())
        raise InvalidSettingError(
            f"unknown signal {name!r}; choose from {choices}"
        ) from error
    return build()


def signal_names() -> tuple[str, ...]:
    return tuple(_SIGNALS)


def _room_microphone() -> Recording:
    clean = _house()
    samples = through_a_room(clean.samples, clean.samplerate, seed=9)
    return replace(clean, samples=samples)


def _house() -> Recording:
    track = Arrangement(_SAMPLERATE, seed=1)
    track.play(grooves.four_on_the_floor, bpm=128.0, bars=16)
    track.pad(0.0, track.length, 0.1)
    return track.render()


def _breakbeat() -> Recording:
    track = Arrangement(_SAMPLERATE, seed=2)
    track.play(grooves.two_step, bpm=174.0, bars=20)
    return track.render()


def _swung_hiphop() -> Recording:
    track = Arrangement(_SAMPLERATE, seed=3)
    track.play(grooves.swung_hiphop, bpm=90.0, bars=10)
    track.pad(0.0, track.length, 0.12)
    return track.render()


def _tempo_change() -> Recording:
    track = Arrangement(_SAMPLERATE, seed=4)
    track.play(grooves.four_on_the_floor, bpm=120.0, bars=8)
    track.play(grooves.four_on_the_floor, bpm=140.0, bars=10)
    return track.render()


def _breakdown_drop() -> Recording:
    bpm = 126.0
    track = Arrangement(_SAMPLERATE, seed=6)
    track.play(grooves.four_on_the_floor, bpm=bpm, bars=8)
    breakdown = track.length
    track.rest(4 * BEATS_PER_BAR * 60.0 / bpm)
    track.pad(breakdown, track.length, 0.5)
    track.play(grooves.four_on_the_floor, bpm=bpm, bars=8)
    track.pad(0.0, track.length, 0.1)
    return track.render()


def _late_start() -> Recording:
    track = Arrangement(_SAMPLERATE, seed=8)
    track.rest(5.0)
    track.play(grooves.four_on_the_floor, bpm=128.0, bars=12)
    track.pad(5.0, track.length, 0.1)
    return track.render()


def _dry_drums() -> Recording:
    track = Arrangement(_SAMPLERATE, seed=10)
    track.play(grooves.four_on_the_floor, bpm=128.0, bars=16)
    return track.render()


def _ambient_pad() -> Recording:
    track = Arrangement(_SAMPLERATE, seed=5)
    track.rest(30.0)
    track.pad(0.0, track.length, 0.6)
    return track.render()


def _hats_only() -> Recording:
    track = Arrangement(_SAMPLERATE, seed=7)
    track.play(grooves.sixteenth_hats, bpm=120.0, bars=10, has_beat=False)
    track.pad(0.0, track.length, 0.3)
    return track.render()


_SIGNALS: dict[str, Callable[[], Recording]] = {
    "four_on_the_floor": _house,
    "breakbeat_174": _breakbeat,
    "swung_hiphop_90": _swung_hiphop,
    "tempo_change": _tempo_change,
    "breakdown_drop": _breakdown_drop,
    "late_start": _late_start,
    "dry_drums": _dry_drums,
    "room_microphone": _room_microphone,
    "ambient_pad": _ambient_pad,
    "hats_only": _hats_only,
}
