# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["beat-this>=1.1", "numpy", "soundfile>=0.13"]
# ///
#
# Writes the beats of every audio file as a sidecar the lab scores against:
#
#   uv run scripts/reference_beats.py lab-tracks
#
# The lab's own tracker cannot be its own judge, and it hears a beat only as it
# passes. beat_this reads the whole track at once, forwards and backwards, so
# its beats are close enough to a human annotation to count as the truth. It
# pulls in PyTorch, which is why this is a standalone script with its own
# environment instead of an extra of the package.
import argparse
from pathlib import Path

import numpy as np
import soundfile
from beat_this.inference import Audio2Beats

AUDIO_SUFFIXES = (".wav", ".flac", ".ogg", ".mp3")
_CHECKPOINT = "final0"


def main() -> None:
    args = _parse_args()
    paths = _audio_files(args.paths)
    if not paths:
        raise SystemExit("No audio files found.")

    tracker = None
    for path in paths:
        target = path.with_suffix(".beats")
        if target.exists() and not args.force:
            print(f"{path.name}: kept {target.name}")
            continue
        if tracker is None:
            tracker = Audio2Beats(
                checkpoint_path=_CHECKPOINT, device=args.device, dbn=False
            )
        samples, samplerate = soundfile.read(path, dtype="float32", always_2d=True)
        beats, downbeats = tracker(samples, samplerate)
        _write(target, beats, downbeats)
        print(f"{path.name}: {len(beats)} beats, {_tempo(beats)}")


def _audio_files(paths: list[Path]) -> list[Path]:
    found: list[Path] = []
    for path in paths:
        if path.is_dir():
            found.extend(
                sorted(
                    item
                    for item in path.iterdir()
                    if item.suffix.lower() in AUDIO_SUFFIXES
                )
            )
        else:
            found.append(path)
    return found


def _write(path: Path, beats: np.ndarray, downbeats: np.ndarray) -> None:
    """One ``time<TAB>position in the bar`` line per beat, 1 on a downbeat."""
    lines = ["# beat_this " + _CHECKPOINT]
    position = 0
    for beat in beats:
        on_downbeat = bool(len(downbeats)) and np.abs(downbeats - beat).min() < 0.02
        position = 1 if on_downbeat else position + 1
        lines.append(f"{beat:.3f}\t{position}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _tempo(beats: np.ndarray) -> str:
    if len(beats) < 2:
        return "no tempo"
    # Beats come on a 20 ms grid, too coarse to read a tempo off one gap.
    span = min(8, len(beats) - 1)
    return f"{60.0 * span / float(np.median(beats[span:] - beats[:-span])):.1f} BPM"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Write reference beats next to audio files, as <name>.beats."
    )
    parser.add_argument("paths", type=Path, nargs="+", help="audio files or folders")
    parser.add_argument("--device", default="cpu", help="cpu or cuda")
    parser.add_argument(
        "--force", action="store_true", help="overwrite existing .beats files"
    )
    return parser.parse_args()


if __name__ == "__main__":
    main()
