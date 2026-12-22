import json

import numpy as np
import pytest

from hue_beatsync import AudioDevice
from hue_beatsync.lab import cli
from hue_beatsync.lab.files import load_track, save_wav
from hue_beatsync.lab.signals import make_signal

SECONDS = 8.0


@pytest.fixture
def tracks(tmp_path):
    recording = make_signal("dry_drums")
    folder = tmp_path / "tracks"
    samples = recording.samples[: round(SECONDS * recording.samplerate)]
    path = save_wav(folder / "house.wav", samples, recording.samplerate)
    lines = [f"{beat:.4f}" for beat in recording.beats if beat < SECONDS]
    path.with_suffix(".beats").write_text("\n".join(lines), encoding="utf-8")
    return folder


def test_tracks_are_scored_drawn_and_compared_with_a_baseline(tracks, tmp_path, capsys):
    save_wav(tracks / "unknown.wav", np.zeros(100), 8_000)
    out = tmp_path / "out"
    command = ["tracks", str(tracks), "--jobs", "1", "--out", str(out)]

    assert cli.main([*command, "--plot", "--window", "2", "4"]) == 0
    card = out / "tracks.json"
    assert cli.main([*command, "--baseline", str(card), "--lead", "0.3"]) == 0

    assert (out / "pulse" / "house.png").stat().st_size > 0
    scored = json.loads(card.read_text(encoding="utf-8"))["pulse"]
    assert scored["signals"].keys() == {"house"}
    assert scored["summary"]["onset_f"] > 0.5
    output = capsys.readouterr().out
    assert "skipped unknown.wav" in output
    assert "before -> after" in output


def test_a_folder_without_reference_beats_explains_how_to_get_them(tmp_path, capsys):
    assert cli.main(["tracks", str(tmp_path)]) == 1

    assert "reference_beats.py" in capsys.readouterr().err


def test_a_comparison_says_what_got_better_and_what_got_worse(tmp_path, capsys):
    def card(name, **metrics):
        path = tmp_path / name
        scores = {"summary": metrics, "signals": {"house": metrics}}
        path.write_text(json.dumps({"pulse": scores}), encoding="utf-8")
        return str(path)

    before = card("before.json", f_measure=0.2, spread_ms=5.0, tempo_ratio=2.0)
    after = card("after.json", f_measure=0.9, spread_ms=9.0, tempo_ratio=1.0)

    assert cli.main(["compare", before, after]) == 0

    lines = capsys.readouterr().out.splitlines()
    verdicts = {line.split()[0]: line.split()[-1] for line in lines[1:4]}
    assert verdicts == {
        "f_measure": "better",
        "spread_ms": "WORSE",
        "tempo_ratio": "better",
    }
    assert lines[-1].split() == ["f_measure", "house:", "0.2", "->", "0.9"]


class LoudInput:
    failure = None
    dropouts = 0

    def __init__(self, _device, listener, gain):
        self._listener = listener
        self._gain = gain

    def __enter__(self):
        for _ in range(3):
            self._listener(np.full(512, 0.1 * self._gain, dtype=np.float32), 0.01)
        return self

    def __exit__(self, *_):
        return None


def test_record_writes_what_the_input_delivered(tmp_path, monkeypatch, capsys):
    device = AudioDevice(3, "Loopback", 48_000, 2, "WASAPI")
    monkeypatch.setattr(cli, "resolve_device", lambda _wanted: device)
    monkeypatch.setattr(cli, "SoundDeviceCapture", LoudInput)
    path = tmp_path / "take.wav"

    assert cli.main(["record", str(path), "--seconds", "0", "--gain", "2"]) == 0

    recording = load_track(path)
    assert recording.samplerate == 48_000
    assert recording.samples == pytest.approx(np.full(3 * 512, 0.2), abs=1e-3)
    assert "-14 dBFS" in capsys.readouterr().out
