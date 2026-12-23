import pytest

from hue_beatsync import cli
from hue_beatsync.areas import EntertainmentArea


@pytest.mark.parametrize(
    ("flags", "brightness", "intensity"),
    [
        ([], 100, 100),
        (["--brightness", "22.5"], 22.5, 100),
        (["--intensity", "0"], 100, 0),
        (["--brightness", "0", "--intensity", "75"], 0, 75),
    ],
)
def test_cli_passes_percentages_to_beatsync(mocker, flags, brightness, intensity):
    sync = mocker.patch.object(cli, "BeatSync", autospec=True)

    assert cli.main(["--area", "Music", *flags]) == 0

    assert sync.call_args.args == ("Music",)
    assert sync.call_args.kwargs["device"] is None
    options = sync.call_args.kwargs["visual_options"]
    assert options.brightness == brightness
    assert options.intensity == intensity


@pytest.mark.parametrize(
    ("flag", "value"),
    [
        ("--brightness", "101"),
        ("--intensity", "-1"),
        ("--intensity", "nan"),
        ("--brightness", "high"),
    ],
)
def test_cli_rejects_invalid_percentages(capsys, flag, value):
    with pytest.raises(SystemExit) as error:
        cli.main(["--area", "Music", flag, value])

    assert error.value.code == 2
    message = capsys.readouterr().err
    assert f"argument {flag}:" in message
    assert "between 0 and 100" in message


@pytest.mark.parametrize(
    ("flags", "palette"), [([], "vivid"), (["--palette", "warm"], "warm")]
)
def test_cli_passes_the_palette_to_beatsync(mocker, flags, palette):
    sync = mocker.patch.object(cli, "BeatSync", autospec=True)

    assert cli.main(["--area", "Music", *flags]) == 0

    assert sync.call_args.kwargs["visual_options"].palette == palette


def test_cli_lists_the_palettes_when_one_is_unknown(capsys):
    with pytest.raises(SystemExit) as error:
        cli.main(["--area", "Music", "--palette", "neon"])

    assert error.value.code == 2
    assert "sunset" in capsys.readouterr().err


def test_cli_discovers_areas_without_starting_a_stream(mocker, capsys):
    mocker.patch.object(
        cli,
        "list_areas",
        return_value=[EntertainmentArea("area-id", "Music", active=False, channels=2)],
    )
    sync = mocker.patch.object(cli, "BeatSync")

    assert cli.main(["--list-areas"]) == 0
    assert capsys.readouterr().out == "Music (area-id)\n"
    sync.assert_not_called()


def test_cli_requires_explicit_area_for_streaming(capsys):
    with pytest.raises(SystemExit) as error:
        cli.main([])

    assert error.value.code == 2
    assert "use --list-areas" in capsys.readouterr().err
