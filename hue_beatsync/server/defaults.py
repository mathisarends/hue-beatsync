from pathlib import Path
from typing import Protocol

import yaml

from .schemas import (
    AnalysisSettings,
    AudioSettings,
    ResolvedSettings,
    SyncSettings,
    VisualSettings,
)

_DEFAULTS_PATH = Path("beatsync.yml")


class DefaultsStore(Protocol):
    @property
    def current(self) -> SyncSettings:
        """Return the saved overrides before built-in defaults are applied."""

    def update(self, changes: SyncSettings) -> SyncSettings:
        """Merge and persist the supplied fields, leaving omitted fields alone."""

    def resolve(self, request: SyncSettings) -> ResolvedSettings:
        """Resolve one request without changing the saved defaults."""


class YmlDefaultsStore(DefaultsStore):
    def __init__(self, path: Path | None = None) -> None:
        self._path = (path if path is not None else _DEFAULTS_PATH).absolute()
        self._defaults = self._load()

    @property
    def current(self) -> SyncSettings:
        return self._defaults

    def update(self, changes: SyncSettings) -> SyncSettings:
        defaults = _layer(self._defaults, changes)
        self._save(defaults)
        self._defaults = defaults
        return defaults

    def resolve(self, request: SyncSettings) -> ResolvedSettings:
        layered = _layer(self._defaults, request)
        return ResolvedSettings.model_validate(layered.model_dump(exclude_none=True))

    def _load(self) -> SyncSettings:
        if not self._path.exists():
            return SyncSettings()
        data = yaml.safe_load(self._path.read_text(encoding="utf-8")) or {}
        return SyncSettings.model_validate(data)

    def _save(self, defaults: SyncSettings) -> None:
        path = self._path
        path.parent.mkdir(parents=True, exist_ok=True)
        settings = defaults.model_dump(exclude_none=True)
        without_empty_groups = {
            name: value for name, value in settings.items() if value != {}
        }
        document = yaml.safe_dump(
            without_empty_groups, sort_keys=False, allow_unicode=True
        )
        path.write_text(document, encoding="utf-8")


def _layer(base: SyncSettings, top: SyncSettings) -> SyncSettings:
    return SyncSettings(
        area=base.area if top.area is None else top.area,
        audio=_layer_group(base.audio, top.audio),
        analysis=_layer_group(base.analysis, top.analysis),
        visual=_layer_group(base.visual, top.visual),
    )


def _layer_group[GroupT: (AudioSettings, AnalysisSettings, VisualSettings)](
    base: GroupT, top: GroupT
) -> GroupT:
    return base.model_copy(update=top.model_dump(exclude_none=True))
