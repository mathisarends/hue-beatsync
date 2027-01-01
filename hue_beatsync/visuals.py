import math
from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import override

from hueify.clip.models import EntertainmentChannel
from hueify.entertainment import Frame, Tick

from .analysis import BAND_NAMES, AudioFeatures, SpectralAnalyzer
from .errors import InvalidSettingError
from .options import VisualOptions
from .palettes import Rgb, find_palette
from .smoothing import Envelope

_BAND_HUES = (0.0, 0.08, 0.30, 0.52, 0.75)
_GOLDEN_ANGLE = 0.381966
_FIRST_HUE = 0.08

_CALM_ENVELOPE = (0.12, 0.9)
_PUNCHY_ENVELOPE = (0.045, 0.35)
_FLASH_RELEASE = 0.22
_FLASH_GAIN = 0.85

_FULL_PUNCH_AT = 0.6
_PUNCH_STRETCH = 2.5
_PUNCH_SUSTAIN = 0.3
_PUNCH_FLOOR_DIP = 0.7

_HUE_TURNS_PER_SECOND = 0.35
_HUE_SNAP_PERCUSSIVENESS = 0.4

_RESTING_LEVEL = 0.6
_RESTING_SOFTNESS = 0.4

_PRESENCE_FADE = (0.15, 1.2)
_IDLE_PRESENCE = 0.65

_BOUNCE_GAP = 0.45
_CALM_WAVE = 0.4

_BAND_COUNT = len(BAND_NAMES)
_DEFAULT_OPTIONS = VisualOptions()


def channel_positions(channels: Iterable[EntertainmentChannel]) -> dict[int, float]:
    return {channel.channel_id: channel.position.x for channel in channels}


class Visual(ABC):
    """An audio-driven source of Hue frames."""

    def __init__(
        self,
        positions: Mapping[int, float],
        analyzer: SpectralAnalyzer,
        options: VisualOptions = _DEFAULT_OPTIONS,
    ) -> None:
        if not positions:
            raise InvalidSettingError("at least one channel position is required")
        self._brightness_limit = options.brightness / 100.0
        self._intensity = options.intensity / 100.0
        self._palette = find_palette(options.palette)
        self._positions = dict(positions)
        self._analyzer = analyzer
        self._gamma = options.gamma
        self._floor = options.floor
        self._presence = Envelope(*_PRESENCE_FADE)
        self._beats = _BeatTrigger(analyzer, options.lead)
        self._beat: float | None = None

    @property
    def beat(self) -> float | None:
        return self._beat

    def render(self, frame: Frame, tick: Tick) -> None:
        features = self._analyzer.features
        self._beat = self._beats.take(features, tick.delta)
        presence = _IDLE_PRESENCE if features.silent else 1.0
        self._presence.update(presence, tick.delta)
        self.paint(frame, tick, features, beat=self._beat)

    @abstractmethod
    def paint(
        self,
        frame: Frame,
        tick: Tick,
        features: AudioFeatures,
        *,
        beat: float | None,
    ) -> None:
        """Paint one frame. ``beat`` is the strength of a beat to show in it."""

    def _shape(self, level: float, punch: float = 0.0) -> float:
        shaped = min(max(level, 0.0), 1.0) ** self._gamma
        floor = self._floor * (1.0 - _PUNCH_FLOOR_DIP * punch)
        reactive = (floor + (1.0 - floor) * shaped) * self._presence.value
        level = _mix(_RESTING_LEVEL, reactive, self._intensity)
        return self._brightness_limit * level

    def _color(self, hue: float, whiteness: float = 0.0) -> Rgb:
        softness = _mix(_RESTING_SOFTNESS, whiteness, self._intensity)
        return self._palette.color(hue, softness=softness)

    def _pace(self, delta: float) -> float:
        return delta * self._intensity**2


class Spectrum(Visual):
    def __init__(
        self,
        positions: Mapping[int, float],
        analyzer: SpectralAnalyzer,
        options: VisualOptions = _DEFAULT_OPTIONS,
    ) -> None:
        super().__init__(positions, analyzer, options)
        ordered = sorted(self._positions, key=lambda channel: self._positions[channel])
        span = max(len(ordered) - 1, 1)
        self._slots = {
            channel: index / span * (_BAND_COUNT - 1)
            for index, channel in enumerate(ordered)
        }
        self._envelopes = {channel: Envelope(*_CALM_ENVELOPE) for channel in ordered}

    @override
    def paint(
        self,
        frame: Frame,
        tick: Tick,
        features: AudioFeatures,
        *,
        beat: float | None,
    ) -> None:
        for channel, slot in self._slots.items():
            lower = int(slot)
            upper = min(lower + 1, _BAND_COUNT - 1)
            blend = slot - lower

            level = _mix(features.levels[lower], features.levels[upper], blend)
            hue = _mix(_BAND_HUES[lower], _BAND_HUES[upper], blend)
            envelope = self._envelopes[channel]
            _tune(envelope, features.percussiveness)
            brightness = self._shape(
                envelope.update(level, tick.delta), _punch(features.percussiveness)
            )
            frame.set(channel, self._color(hue), brightness_fraction=brightness)


class Pulse(Visual):
    def __init__(
        self,
        positions: Mapping[int, float],
        analyzer: SpectralAnalyzer,
        options: VisualOptions = _DEFAULT_OPTIONS,
    ) -> None:
        super().__init__(positions, analyzer, options)
        self._brightness = Envelope(*_CALM_ENVELOPE)
        self._flash = Envelope(attack=0.0, release=_FLASH_RELEASE)
        self._spacing = _BeatSpacing()
        self._hue = _HueDrift()

    @override
    def paint(
        self,
        frame: Frame,
        tick: Tick,
        features: AudioFeatures,
        *,
        beat: float | None,
    ) -> None:
        self._spacing.advance(tick.delta)
        self._flash.update(0.0, tick.delta)
        punch = _punch(features.percussiveness)
        if beat is not None:
            self._change_hue(features.percussiveness)
            self._flash.hit((0.5 + 0.5 * beat) * punch * self._spacing.take())
        flash = self._flash.value

        _tune(self._brightness, features.percussiveness)
        bass = max(features.level("bass"), features.level("low mid") * 0.6)
        stretch = _mix(1.0, _PUNCH_STRETCH, punch)
        level = self._brightness.update(_stretch(bass, stretch), tick.delta)

        sustain = _mix(0.95, _PUNCH_SUSTAIN, punch)
        brightness = self._shape(min(level * sustain + flash * _FLASH_GAIN, 1.0), punch)

        hue = self._hue.advance(self._pace(tick.delta))
        whiteness = 0.25 * features.centroid
        for channel, x in self._positions.items():
            frame.set(
                channel,
                self._color(hue + x * 0.05, whiteness),
                brightness_fraction=brightness,
            )

    def _change_hue(self, percussiveness: float) -> None:
        step = _GOLDEN_ANGLE * self._intensity * _punch(percussiveness)
        if percussiveness * self._intensity >= _HUE_SNAP_PERCUSSIVENESS:
            self._hue.jump(step)
        else:
            self._hue.turn(step)


class Sweep(Visual):
    def __init__(
        self,
        positions: Mapping[int, float],
        analyzer: SpectralAnalyzer,
        options: VisualOptions = _DEFAULT_OPTIONS,
        *,
        travel: float = 0.7,
        width: float = 0.25,
    ) -> None:
        super().__init__(positions, analyzer, options)
        _validate_wave_motion(travel, width)
        span = self._positions.values()
        self._width = max((max(span) - min(span)) * width, 0.05)
        self._start = min(span) - self._width
        self._end = max(span) + self._width
        self._speed = (self._end - self._start) / travel
        self._waves: list[_Wave] = []
        self._hue = _FIRST_HUE
        self._background = _HueDrift()
        self._spacing = _BeatSpacing()
        self._ambient = Envelope(*_CALM_ENVELOPE)

    @override
    def paint(
        self,
        frame: Frame,
        tick: Tick,
        features: AudioFeatures,
        *,
        beat: float | None,
    ) -> None:
        self._spacing.advance(tick.delta)
        if beat is not None:
            punch = _punch(features.percussiveness)
            if self._background.turn(_GOLDEN_ANGLE * self._intensity * punch):
                self._hue = self._background.target
            strength = (0.55 + 0.45 * beat) * self._spacing.take()
            strength *= _mix(_CALM_WAVE, 1.0, punch)
            self._waves.append(_Wave(self._hue, strength, self._start))

        self._advance(tick.delta)

        glow = _mix(0.75, 0.15, features.percussiveness)
        _tune(self._ambient, features.percussiveness)
        ambient = self._ambient.update(features.energy * glow, tick.delta)
        base_hue = self._background.advance(self._pace(tick.delta))
        base_hue += 0.5 * self._intensity
        whiteness = 0.2 * features.centroid

        for channel, x in self._positions.items():
            hue, level = base_hue, ambient
            for wave in self._waves:
                contribution = wave.strength * _falloff(x - wave.position, self._width)
                if contribution > level:
                    contrast = _turns_between(base_hue, wave.hue) * self._intensity
                    hue, level = base_hue + contrast, contribution
            frame.set(
                channel,
                self._color(hue, whiteness),
                brightness_fraction=self._shape(level, _punch(features.percussiveness)),
            )

    def _advance(self, delta: float) -> None:
        step = self._speed * delta
        moved = [replace(wave, position=wave.position + step) for wave in self._waves]
        self._waves = [wave for wave in moved if wave.position <= self._end]


_VISUAL_NAMES = ("spectrum", "pulse", "sweep")


def create_visual(
    name: str,
    positions: Mapping[int, float],
    analyzer: SpectralAnalyzer,
    *,
    options: VisualOptions = _DEFAULT_OPTIONS,
) -> Visual:
    match name:
        case "spectrum":
            return Spectrum(positions, analyzer, options)
        case "pulse":
            return Pulse(positions, analyzer, options)
        case "sweep":
            return Sweep(positions, analyzer, options)
    choices = ", ".join(visual_names())
    raise InvalidSettingError(f"unknown visual {name!r}; choose from {choices}")


def visual_names() -> tuple[str, ...]:
    return _VISUAL_NAMES


@dataclass(frozen=True, slots=True)
class _Wave:
    hue: float
    strength: float
    position: float


class _BeatTrigger:
    __slots__ = ("_analyzer", "_lead", "_seen", "_shown")

    def __init__(self, analyzer: SpectralAnalyzer, lead: float) -> None:
        self._analyzer = analyzer
        self._lead = lead
        self._seen = analyzer.features.beats
        self._shown = -math.inf

    def take(self, features: AudioFeatures, delta: float) -> float | None:
        detected = features.beats != self._seen
        self._seen = features.beats
        now = self._analyzer.now()

        due = features.next_beat_at
        if due is None or features.bpm is None:
            if not detected:
                return None
            self._shown = now
            return features.beat_strength

        is_early = now + delta / 2 < due - self._lead
        if is_early or due - self._shown < 30.0 / features.bpm:
            return None
        self._shown = due
        return features.beat_confidence


class _BeatSpacing:
    __slots__ = ("_elapsed",)

    def __init__(self) -> None:
        self._elapsed = _BOUNCE_GAP

    def advance(self, delta: float) -> None:
        self._elapsed += delta

    def take(self) -> float:
        room = min(self._elapsed / _BOUNCE_GAP, 1.0)
        self._elapsed = 0.0
        return room


class _HueDrift:
    __slots__ = ("_rate", "target", "value")

    def __init__(self, rate: float = _HUE_TURNS_PER_SECOND) -> None:
        if rate <= 0:
            raise InvalidSettingError("rate must be positive")
        self._rate = rate
        self.value = _FIRST_HUE
        self.target = _FIRST_HUE

    def turn(self, amount: float) -> bool:
        if self.value != self.target:
            return False
        self.target = (self.target + amount) % 1.0
        return True

    def jump(self, amount: float) -> None:
        self.target = (self.target + amount) % 1.0
        self.value = self.target

    def advance(self, delta: float) -> float:
        distance = _turns_between(self.value, self.target)
        step = self._rate * delta
        if abs(distance) <= step:
            self.value = self.target
        else:
            self.value = (self.value + math.copysign(step, distance)) % 1.0
        return self.value


def _validate_wave_motion(travel: float, width: float) -> None:
    if travel <= 0:
        raise InvalidSettingError("travel must be positive")
    if width <= 0:
        raise InvalidSettingError("width must be positive")


def _tune(envelope: Envelope, percussiveness: float) -> None:
    calm_attack, calm_release = _CALM_ENVELOPE
    punchy_attack, punchy_release = _PUNCHY_ENVELOPE
    envelope.attack = _mix(calm_attack, punchy_attack, percussiveness)
    envelope.release = _mix(calm_release, punchy_release, percussiveness)


def _turns_between(first: float, second: float) -> float:
    return (second - first + 0.5) % 1.0 - 0.5


def _punch(percussiveness: float) -> float:
    return min(percussiveness / _FULL_PUNCH_AT, 1.0)


def _stretch(level: float, factor: float) -> float:
    return max(1.0 - (1.0 - level) * factor, 0.0)


def _mix(first: float, second: float, blend: float) -> float:
    return first + (second - first) * blend


def _falloff(distance: float, width: float) -> float:
    ratio = distance / width
    return max(1.0 - ratio * ratio, 0.0)
