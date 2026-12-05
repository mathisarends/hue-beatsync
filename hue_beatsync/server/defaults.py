from pathlib import Path
from typing import Any, Protocol

import yaml

from .schemas import ResolvedSettings, SyncSettings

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
    """DefaultsStore backed by a YAML file on disk."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = (path if path is not None else _DEFAULTS_PATH).absolute()
        self._defaults = self._load()

    @property
    def current(self) -> SyncSettings:
        return self._defaults

    def update(self, changes: SyncSettings) -> SyncSettings:
        defaults = SyncSettings.model_validate(
            _layer(_provided(self._defaults), _provided(changes))
        )
        self._save(defaults)
        self._defaults = defaults
        return defaults

    def resolve(self, request: SyncSettings) -> ResolvedSettings:
        return ResolvedSettings.model_validate(
            _layer(_provided(self._defaults), _provided(request))
        )

    def _load(self) -> SyncSettings:
        if not self._path.exists():
            return SyncSettings()
        data = yaml.safe_load(self._path.read_text(encoding="utf-8")) or {}
        return SyncSettings.model_validate(data)

    def _save(self, defaults: SyncSettings) -> None:
        path = self._path
        path.parent.mkdir(parents=True, exist_ok=True)
        data = _provided(defaults)
        path.write_text(
            yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8"
        )


def _provided(settings: SyncSettings) -> dict[str, Any]:
    # Empty groups carry no override and would otherwise erase stored values.
    data = settings.model_dump(exclude_none=True)
    return {key: value for key, value in data.items() if value != {}}


def _layer(base: dict[str, Any], top: dict[str, Any]) -> dict[str, Any]:
    # Merge groups recursively so a partial override keeps its sibling fields.
    merged = base | top
    for key, value in top.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            merged[key] = _layer(base[key], value)
    return merged
