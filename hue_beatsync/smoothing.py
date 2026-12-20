import math

from .errors import InvalidSettingError

_DEFAULT_HALF_LIFE = 6.0
_DEFAULT_RANGE_DB = 42.0
_QUIETEST = 1e-9


class Envelope:
    __slots__ = ("attack", "release", "value")

    def __init__(
        self, attack: float = 0.01, release: float = 0.25, value: float = 0.0
    ) -> None:
        self.attack = attack
        self.release = release
        self.value = value

    def update(self, target: float, delta: float) -> float:
        constant = self.attack if target > self.value else self.release
        self.value += (target - self.value) * _weight(constant, delta)
        return self.value

    def hit(self, value: float = 1.0) -> None:
        self.value = max(self.value, value)


class PeakFollower:
    __slots__ = ("_floor", "_half_life", "_range_db", "peak")

    def __init__(
        self,
        half_life: float = _DEFAULT_HALF_LIFE,
        floor: float = 1e-4,
        range_db: float = _DEFAULT_RANGE_DB,
    ) -> None:
        _validate_decibel_scale(half_life, range_db)
        self._half_life = half_life
        self._floor = floor
        self._range_db = range_db
        self.peak = floor

    def normalize(self, value: float, delta: float) -> float:
        decayed = self.peak * 0.5 ** (delta / self._half_life)
        self.peak = max(value, decayed, self._floor)
        if value <= 0.0:
            return 0.0
        decibels = 20.0 * math.log10(max(value / self.peak, _QUIETEST))
        return min(max(1.0 + decibels / self._range_db, 0.0), 1.0)


def _validate_decibel_scale(half_life: float, range_db: float) -> None:
    if half_life <= 0.0:
        raise InvalidSettingError("half_life must be positive")
    if range_db <= 0.0:
        raise InvalidSettingError("range_db must be positive")


def _weight(constant: float, delta: float) -> float:
    if constant <= 0.0:
        return 1.0
    return 1.0 - math.exp(-delta / constant)
