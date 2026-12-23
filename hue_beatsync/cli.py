import argparse
import asyncio
import math
import sys
from collections.abc import Sequence

from hueify.errors import HueifyError

from . import (
    AnalysisOptions,
    BeatSync,
    BeatSyncError,
    VisualOptions,
    input_devices,
    palette_names,
    visual_names,
)
from .areas import list_areas

_DEFAULT_SENSITIVITY = 1.2
_DEFAULT_GAMMA = 1.0
_DEFAULT_FLOOR = 0.12
_DEFAULT_LEAD = 0.1
_DEFAULT_MAX_FREQUENCY = 14_000.0


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        asyncio.run(_run(args))
    except KeyboardInterrupt:
        return 130
    except (
        BeatSyncError,
        HueifyError,
        OSError,
        RuntimeError,
        ValueError,
    ) as error:
        print(f"hue-beatsync: {error}", file=sys.stderr)
        return 1
    return 0


async def _run(args: argparse.Namespace) -> None:
    if args.list_devices:
        for device in input_devices():
            print(device)
        return
    if args.list_areas:
        for area in await list_areas():
            print(f"{area.name} ({area.id})")
        return

    sync = BeatSync(
        args.area,
        device=args.device,
        mode=args.mode,
        rate=args.rate,
        exclusive=args.exclusive,
        gain=args.gain,
        analysis_options=AnalysisOptions(
            sensitivity=args.sensitivity,
            max_frequency=args.max_freq,
        ),
        visual_options=VisualOptions(
            gamma=args.gamma,
            floor=args.floor,
            lead=args.lead,
            palette=args.palette,
            brightness=args.brightness,
            intensity=args.intensity,
        ),
    )
    async with sync:
        await sync.run(args.seconds)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Stream audio-driven visuals to a Hue entertainment area."
    )
    parser.add_argument("--area", help="entertainment area name or ID")
    parser.add_argument(
        "--mode",
        default="pulse",
        choices=visual_names(),
        help="which light show to run",
    )
    parser.add_argument(
        "--device",
        help="input device index or part of its name (default: system input)",
    )
    parser.add_argument(
        "--palette",
        default="vivid",
        choices=palette_names(),
        help="which colors the lights use",
    )
    parser.add_argument("--seconds", type=float, help="stop after this long")
    parser.add_argument(
        "--brightness",
        type=_percentage,
        default=100.0,
        metavar="PERCENT",
        help="maximum light output, from 0 (dark) to 100 (default)",
    )
    parser.add_argument(
        "--intensity",
        type=_percentage,
        default=100.0,
        metavar="PERCENT",
        help="how strongly the lights react, from 0 (steady) to 100 (default)",
    )
    parser.add_argument(
        "--sensitivity",
        type=float,
        default=_DEFAULT_SENSITIVITY,
        help="beat threshold in standard deviations, lower finds more beats",
    )
    parser.add_argument(
        "--gamma",
        type=float,
        default=_DEFAULT_GAMMA,
        help="brightness contrast, above 1 darkens the quiet parts",
    )
    parser.add_argument(
        "--floor",
        type=float,
        default=_DEFAULT_FLOOR,
        help="minimum ambient level before intensity and brightness are applied",
    )
    parser.add_argument(
        "--lead",
        type=float,
        default=_DEFAULT_LEAD,
        help="seconds to fire ahead of a predicted beat, raise if the lights lag",
    )
    parser.add_argument(
        "--max-freq",
        type=float,
        default=_DEFAULT_MAX_FREQUENCY,
        help="squeeze the bands below this, for a mic that cannot hear higher",
    )
    parser.add_argument(
        "--exclusive",
        action="store_true",
        help="WASAPI direct hardware access, skipping Windows' effects chain",
    )
    parser.add_argument(
        "--gain",
        type=float,
        default=1.0,
        help="multiply the signal, exclusive mode is often much quieter",
    )
    parser.add_argument("--rate", type=int, default=50, help="frames per second")
    discovery = parser.add_mutually_exclusive_group()
    discovery.add_argument(
        "--list-devices",
        "--list",
        action="store_true",
        help="show audio inputs and exit",
    )
    discovery.add_argument(
        "--list-areas",
        action="store_true",
        help="show Hue entertainment areas and exit",
    )
    args = parser.parse_args(argv)
    if not (args.list_devices or args.list_areas) and not args.area:
        parser.error("--area is required to stream; use --list-areas to find it")
    if args.seconds is not None and (
        not math.isfinite(args.seconds) or args.seconds < 0
    ):
        parser.error("--seconds must be a finite, non-negative number")
    return args


def _percentage(value: str) -> float:
    try:
        percent = float(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            "must be a number between 0 and 100"
        ) from error
    if not 0.0 <= percent <= 100.0:
        raise argparse.ArgumentTypeError("must be between 0 and 100")
    return percent


if __name__ == "__main__":
    raise SystemExit(main())
