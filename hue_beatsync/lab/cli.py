import argparse
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from functools import partial
from pathlib import Path

import numpy as np

from hue_beatsync.audio import SoundDeviceCapture, resolve_device
from hue_beatsync.errors import BeatSyncError
from hue_beatsync.visuals import visual_names

from .files import BEATS_SUFFIX, LabFileError, load_track, save_wav, track_files
from .jobs import ReplayJob, run_jobs
from .recording import Recording
from .replay import ReplaySettings
from .scorecard import (
    Scorecard,
    format_comparison,
    format_table,
    mode_card,
    read_card,
    write_card,
)
from .signals import make_signal, signal_names
from .timeline import Window

_DEFAULT_OUT = Path("lab-out")
_DEFAULT_TRACKS = Path("lab-tracks")
_REFERENCE_HINT = "uv run scripts/reference_beats.py"


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        args.command(args)
    except BeatSyncError as error:
        print(f"lab: {error}", file=sys.stderr)
        return 1
    return 0


def _run_signals(args: argparse.Namespace) -> None:
    names = args.signal or signal_names()
    sources = {name: partial(make_signal, name) for name in names}
    _score(args, sources, card_name="scorecard.json")


def _run_tracks(args: argparse.Namespace) -> None:
    sources: dict[str, Callable[[], Recording]] = {}
    for path in track_files(args.paths):
        beats = path.with_suffix(BEATS_SUFFIX)
        if beats.exists():
            sources[path.stem] = partial(
                load_track, path, beats, start=args.start, seconds=args.seconds
            )
        else:
            print(f"skipped {path.name}: no {BEATS_SUFFIX} file next to it")
    if not sources:
        raise LabFileError(
            "no tracks with reference beats, write them with: "
            f"{_REFERENCE_HINT} {args.paths[0]}"
        )
    _score(args, sources, card_name="tracks.json")


def _score(
    args: argparse.Namespace,
    sources: Mapping[str, Callable[[], Recording]],
    *,
    card_name: str,
) -> None:
    baseline = None if args.baseline is None else read_card(args.baseline)
    card: Scorecard = {}
    for mode in args.mode:
        settings = _settings(args, mode)
        jobs = [
            ReplayJob(
                name=name,
                load=load,
                settings=settings,
                latency=settings.visual.lead if args.latency is None else args.latency,
                plots=args.out / mode if args.plot else None,
                window=_window(args),
            )
            for name, load in sources.items()
        ]
        scores = run_jobs(jobs, workers=args.jobs)
        named = dict(zip(sources, scores, strict=True))
        card[mode] = mode_card(named)
        print(format_table(mode, card[mode]))

    write_card(card, args.out / card_name)
    print(f"\nScorecard written to {args.out / card_name}")
    if baseline is not None:
        print(format_comparison(baseline, card))


def _run_record(args: argparse.Namespace) -> None:
    device = resolve_device(args.device)
    blocks: list[np.ndarray] = []
    capture = SoundDeviceCapture(
        device, lambda block, _delta: blocks.append(block), gain=args.gain
    )
    print(f"Recording {args.seconds:g} s from {device}")
    with capture:
        time.sleep(args.seconds)
    if capture.failure is not None:
        raise capture.failure

    samples = np.concatenate(blocks)
    path = save_wav(args.path, samples, device.samplerate)
    level = 20 * np.log10(max(float(np.sqrt(np.mean(samples**2))), 1e-9))
    print(f"{path}: {level:.0f} dBFS RMS, {capture.dropouts} dropouts")
    print(f"Reference beats: {_REFERENCE_HINT} {path}")


def _run_compare(args: argparse.Namespace) -> None:
    print(format_comparison(read_card(args.before), read_card(args.after)))


def _settings(args: argparse.Namespace, mode: str) -> ReplaySettings:
    settings = ReplaySettings(mode=mode)
    return replace(
        settings,
        rate=args.rate,
        analysis=replace(settings.analysis, sensitivity=args.sensitivity),
        visual=replace(
            settings.visual, gamma=args.gamma, floor=args.floor, lead=args.lead
        ),
    )


def _window(args: argparse.Namespace) -> Window | None:
    return None if args.window is None else Window(*args.window)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m hue_beatsync.lab",
        description="Replay audio through the light show offline and score it.",
    )
    commands = parser.add_subparsers(required=True)

    signals = commands.add_parser("synth", help="score synthetic signals")
    signals.add_argument("--signal", action="append", choices=signal_names())
    signals.set_defaults(command=_run_signals)

    tracks = commands.add_parser("tracks", help="score tracks with reference beats")
    tracks.add_argument("paths", type=Path, nargs="*", default=[_DEFAULT_TRACKS])
    tracks.add_argument("--start", type=float, default=0.0, help="skip seconds")
    tracks.add_argument("--seconds", type=float, help="replay only this long")
    tracks.set_defaults(command=_run_tracks)

    for command in (signals, tracks):
        _add_replay_options(command)

    record = commands.add_parser("record", help="record what the lights hear")
    record.add_argument("path", type=Path, help="WAV file to write")
    record.add_argument("--seconds", type=float, default=60.0)
    record.add_argument("--device", help="input device index or part of its name")
    record.add_argument("--gain", type=float, default=1.0)
    record.set_defaults(command=_run_record)

    compare = commands.add_parser("compare", help="diff two scorecards")
    compare.add_argument("before", type=Path)
    compare.add_argument("after", type=Path)
    compare.set_defaults(command=_run_compare)

    args = parser.parse_args(argv)
    if "mode" in args and args.mode is None:
        args.mode = [ReplaySettings().mode]
    return args


def _add_replay_options(command: argparse.ArgumentParser) -> None:
    defaults = ReplaySettings()
    command.add_argument(
        "--mode", action="append", choices=visual_names(), help="repeatable"
    )
    command.add_argument("--baseline", type=Path, help="scorecard to compare against")
    command.add_argument("--plot", action="store_true", help="draw every replay")
    command.add_argument(
        "--window",
        type=float,
        nargs=2,
        metavar=("START", "END"),
        help="draw only these seconds",
    )
    command.add_argument("--jobs", type=int, help="replays to run at once")
    command.add_argument("--out", type=Path, default=_DEFAULT_OUT)
    command.add_argument("--rate", type=int, default=defaults.rate)
    command.add_argument(
        "--sensitivity", type=float, default=defaults.analysis.sensitivity
    )
    command.add_argument("--gamma", type=float, default=defaults.visual.gamma)
    command.add_argument("--floor", type=float, default=defaults.visual.floor)
    command.add_argument("--lead", type=float, default=defaults.visual.lead)
    command.add_argument(
        "--latency", type=float, help="seconds from frame to light, --lead by default"
    )
