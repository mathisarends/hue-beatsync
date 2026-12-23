import json
from collections.abc import Mapping
from pathlib import Path
from typing import TypedDict

from .metrics import LARGER_IS_BETTER, Metrics, Score, summarize

_TABLE_METRICS = (
    "f_measure",
    "offset_ms",
    "spread_ms",
    "lock_s",
    "locked",
    "tempo_ratio",
    "onset_f",
    "false_per_min",
    "flicker",
    "contrast",
)
_VISIBLE_CHANGE = 1e-3


class ModeCard(TypedDict):
    summary: Metrics
    signals: dict[str, Metrics]


type Scorecard = dict[str, ModeCard]


def mode_card(scores: Mapping[str, Score]) -> ModeCard:
    signals = {name: item.as_dict() for name, item in scores.items()}
    return ModeCard(summary=summarize(scores.values()), signals=signals)


def read_card(path: Path) -> Scorecard:
    return json.loads(path.read_text(encoding="utf-8"))


def write_card(card: Scorecard, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(card, indent=2), encoding="utf-8")


def format_table(mode: str, card: ModeCard) -> str:
    rows = card["signals"] | {"MEAN": card["summary"]}
    width = max(len(name) for name in rows)
    heading = "".join(f"{key[:12]:>13}" for key in _TABLE_METRICS)
    lines = [mode, " " * width + heading]
    for name, metrics in rows.items():
        cells = "".join(_cell(metrics.get(key)) for key in _TABLE_METRICS)
        lines.append(f"{name:<{width}}{cells}")
    return "\n".join(lines)


def format_comparison(before: Scorecard, after: Scorecard) -> str:
    lines: list[str] = []
    for mode in before.keys() & after.keys():
        lines.append(f"{mode}: before -> after")
        lines.extend(_changes(before[mode]["summary"], after[mode]["summary"]))
        signals = before[mode]["signals"]
        for name, metrics in after[mode]["signals"].items():
            old, new = signals.get(name, {}).get("f_measure"), metrics["f_measure"]
            if old is not None and new is not None and old != new:
                lines.append(f"    f_measure {name}: {old} -> {new}")
    return "\n".join(lines)


def _changes(before: Metrics, after: Metrics) -> list[str]:
    lines: list[str] = []
    for key in LARGER_IS_BETTER:
        old, new = before.get(key), after.get(key)
        if old is not None and new is not None:
            verdict = _verdict(key, old, new)
            lines.append(f"  {key:>14} {old:>9.3f} -> {new:>9.3f}  {verdict}")
    return lines


def _verdict(key: str, old: float, new: float) -> str:
    gain = new - old if LARGER_IS_BETTER[key] else old - new
    if key == "tempo_ratio":
        gain = abs(1.0 - old) - abs(1.0 - new)
    if abs(gain) < _VISIBLE_CHANGE:
        return ""
    return "better" if gain > 0.0 else "WORSE"


def _cell(value: float | None) -> str:
    return f"{'-':>13}" if value is None else f"{value:>13.3g}"
