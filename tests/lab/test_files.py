import sys

import numpy as np
import pytest

from hue_beatsync.lab.files import LabFileError, load_track, save_wav, track_files

RATE = 8_000


@pytest.fixture
def load_with_beats(tmp_path):
    def load(beats, *, length, **cut):
        audio = save_wav(tmp_path / "track.wav", np.zeros(round(length * RATE)), RATE)
        sidecar = audio.with_suffix(".beats")
        lines = [f"{beat:.4f}" for beat in beats]
        sidecar.write_text("\n".join(lines), encoding="utf-8")
        return load_track(audio, sidecar, **cut)

    return load


def test_beats_are_the_first_number_of_every_line(tmp_path):
    audio = save_wav(tmp_path / "track.wav", np.zeros(4 * RATE), RATE)
    sidecar = tmp_path / "track.beats"
    sidecar.write_text(
        "# beat_this final0\n1.5\t2\n1.0\t1\n\n2.0,3\n", encoding="utf-8"
    )

    assert load_track(audio, sidecar).beats == pytest.approx([1.0, 1.5, 2.0])


def test_the_tempo_sees_through_beats_snapped_to_a_grid(load_with_beats):
    exact = np.arange(40) * 60.0 / 128.0
    snapped = np.round(exact / 0.02) * 0.02

    (section,) = load_with_beats(snapped, length=19.0).sections

    assert section.bpm == pytest.approx(128.0, rel=0.01)


def test_steady_beats_form_one_section(load_with_beats):
    beats = 1.0 + np.arange(20) * 0.5

    recording = load_with_beats(beats, length=11.0)

    (section,) = recording.sections
    assert recording.beats == pytest.approx(beats)
    assert (section.start, section.end) == pytest.approx((1.0, 11.0))
    assert section.bpm == pytest.approx(120.0)


def test_a_gap_in_the_beats_is_a_section_without_one(load_with_beats):
    bars = np.arange(16) * 0.5

    recording = load_with_beats(np.concatenate((bars, 20.0 + bars)), length=40.0)

    assert len(recording.beats) == 32
    has_beat = [section.bpm is not None for section in recording.sections]
    assert has_beat == [True, False, True, False]
    calm = recording.sections[1]
    assert (calm.start, calm.end) == pytest.approx((8.0, 20.0))
    assert recording.sections[-1].end == 40.0


def test_a_lone_beat_is_dropped(load_with_beats):
    beats = [*np.arange(16) * 0.5, 20.0]

    recording = load_with_beats(beats, length=30.0)

    assert recording.beats.max() == pytest.approx(7.5)
    assert [section.bpm is None for section in recording.sections] == [False, True]


def test_a_track_without_beats_is_calm_throughout(load_with_beats):
    recording = load_with_beats([], length=12.0)

    (section,) = recording.sections
    assert len(recording.beats) == 0
    assert (section.start, section.end, section.bpm) == (0.0, 12.0, None)


def test_a_cut_moves_the_beats_along(load_with_beats):
    recording = load_with_beats(
        np.arange(20) * 0.5, length=10.0, start=2.25, seconds=4.0
    )

    assert len(recording.samples) == 4 * RATE
    assert recording.beats == pytest.approx(0.25 + np.arange(8) * 0.5)


def test_a_track_without_a_beats_file_has_nothing_to_score(tmp_path):
    audio = save_wav(tmp_path / "track.wav", np.zeros(RATE), RATE)

    recording = load_track(audio)

    assert recording.beats is None
    assert recording.sections == ()


def test_track_files_finds_audio_in_folders_and_keeps_named_files(tmp_path):
    for name in ("b.mp3", "a.WAV", "a.beats", "notes.txt"):
        (tmp_path / name).touch()
    single = tmp_path / "elsewhere.flac"

    found = track_files([tmp_path, single])

    assert [path.name for path in found] == ["a.WAV", "b.mp3", "elsewhere.flac"]


def test_a_missing_audio_reader_has_an_install_hint(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "soundfile", None)

    with pytest.raises(LabFileError, match="--extra lab"):
        load_track(tmp_path / "track.wav")
