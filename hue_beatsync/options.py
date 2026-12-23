from dataclasses import dataclass

from .errors import InvalidSettingError
from .palettes import find_palette


@dataclass(frozen=True, slots=True, kw_only=True)
class AnalysisOptions:
    sensitivity: float = 1.2
    max_frequency: float = 14_000.0


@dataclass(frozen=True, slots=True, kw_only=True)
class VisualOptions:
    gamma: float = 1.0
    floor: float = 0.18
    lead: float = 0.1
    palette: str = "vivid"
    brightness: float = 100.0
    intensity: float = 100.0

    def __post_init__(self) -> None:
        _validate_tone_curve(self.gamma, self.floor)
        _validate_lead(self.lead)
        find_palette(self.palette)
        _validate_percentage(self.brightness, name="brightness")
        _validate_percentage(self.intensity, name="intensity")


def _validate_tone_curve(gamma: float, floor: float) -> None:
    if gamma <= 0:
        raise InvalidSettingError("gamma must be positive")
    if not 0.0 <= floor < 1.0:
        raise InvalidSettingError("floor must be at least 0 and below 1")


def _validate_lead(lead: float) -> None:
    if lead < 0.0:
        raise InvalidSettingError("lead must not be negative")


def _validate_percentage(value: float, *, name: str) -> None:
    if not 0.0 <= value <= 100.0:
        raise InvalidSettingError(f"{name} must be between 0 and 100")
