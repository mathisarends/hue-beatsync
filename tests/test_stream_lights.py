import sys

import pytest

from examples import stream_lights


@pytest.mark.parametrize(
    ("flags", "brightness", "intensity"),
    [
        ([], 100, 100),
        (["--brightness", "22.5"], 22.5, 100),
        (["--intensity", "0"], 100, 0),
        (["--brightness", "0", "--intensity", "75"], 0, 75),
    ],
)
async def test_cli_passes_percentages_to_beatsync(
    monkeypatch, mocker, flags, brightness, intensity
):
    monkeypatch.setattr(sys, "argv", ["stream_lights", *flags])
    sync = mocker.patch.object(stream_lights, "BeatSync", autospec=True)

    await stream_lights.main()

    assert sync.call_args.kwargs["brightness"] == brightness
    assert sync.call_args.kwargs["intensity"] == intensity


@pytest.mark.parametrize(
    ("flag", "value"),
    [
        ("--brightness", "101"),
        ("--intensity", "-1"),
        ("--intensity", "nan"),
        ("--brightness", "high"),
    ],
)
async def test_cli_rejects_invalid_percentages(monkeypatch, capsys, flag, value):
    monkeypatch.setattr(sys, "argv", ["stream_lights", flag, value])

    with pytest.raises(SystemExit) as error:
        await stream_lights.main()

    assert error.value.code == 2
    message = capsys.readouterr().err
    assert f"argument {flag}:" in message
    assert "between 0 and 100" in message
