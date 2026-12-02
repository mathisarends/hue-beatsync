import argparse
import asyncio
import contextlib

from hue_beatsync import BeatSync, input_devices, visual_names

_DEFAULT_AREA = "Musikbereich"
_DEFAULT_SENSITIVITY = 1.2
_DEFAULT_GAMMA = 1.0
_DEFAULT_FLOOR = 0.12
_DEFAULT_LEAD = 0.1
_DEFAULT_MAX_FREQUENCY = 14_000.0


async def main() -> None:
    args = _parse_args()

    if args.list:
        for device in input_devices():
            print(device)
        return

    sync = BeatSync(
        args.area,
        device=args.device,
        mode=args.mode,
        rate=args.rate,
        brightness=args.brightness,
        intensity=args.intensity,
        sensitivity=args.sensitivity,
        gamma=args.gamma,
        floor=args.floor,
        lead=args.lead,
        max_frequency=args.max_freq,
        exclusive=args.exclusive,
        gain=args.gain,
    )
    async with sync:
        await sync.run(args.seconds)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Stream microphone-driven visuals to a Hue entertainment area."
    )
    parser.add_argument("--area", default=_DEFAULT_AREA, help="entertainment area name")
    parser.add_argument(
        "--mode",
        default="pulse",
        choices=visual_names(),
        help="which light show to run",
    )
    parser.add_argument("--device", help="input device index or part of its name")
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
    parser.add_argument(
        "--list", action="store_true", help="show the input devices and exit"
    )
    return parser.parse_args()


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
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())
