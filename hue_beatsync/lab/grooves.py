from .arrangement import BEATS_PER_BAR, Arrangement, Bar

_SWING = 0.04


def four_on_the_floor(track: Arrangement, bar: Bar) -> None:
    note = 55.0 if bar.index % 2 else 49.0
    for beat in range(BEATS_PER_BAR):
        offbeat = bar.at(beat + 0.5)
        track.kick(bar.at(beat))
        track.hat(offbeat, 0.35)
        track.bass(offbeat, bar.period / 2, note)
    track.snare(bar.at(1), 0.5)
    track.snare(bar.at(3), 0.5)


def two_step(track: Arrangement, bar: Bar) -> None:
    track.kick(bar.at(0))
    track.kick(bar.at(2.5), 0.9)
    track.snare(bar.at(1), 0.9)
    track.snare(bar.at(3), 0.9)
    for eighth in range(2 * BEATS_PER_BAR):
        track.hat(bar.at(eighth / 2), 0.25)
    track.bass(bar.start, 2 * bar.period, 41.2)


def swung_hiphop(track: Arrangement, bar: Bar) -> None:
    track.kick(bar.at(0))
    track.kick(bar.at(1.75), 0.8)
    track.kick(bar.at(2.5))
    track.snare(bar.at(1))
    track.snare(bar.at(3))
    for eighth in range(2 * BEATS_PER_BAR):
        track.hat(bar.at(eighth / 2), 0.3)
        track.hat(bar.at(eighth / 2 + 0.25 + _SWING), 0.2)


def sixteenth_hats(track: Arrangement, bar: Bar) -> None:
    for sixteenth in range(4 * BEATS_PER_BAR):
        track.hat(bar.at(sixteenth / 4), 0.5 if sixteenth % 4 == 0 else 0.3)
