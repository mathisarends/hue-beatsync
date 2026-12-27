import runpy
import sys

import pytest
from fastapi_canon import cli


def test_module_serves_the_existing_app_and_propagates_the_exit_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arguments: list[str] = []

    def serve(argv: list[str]) -> int:
        arguments.extend(argv)
        return 3

    monkeypatch.setattr(cli, "main", serve)
    monkeypatch.setattr(sys, "argv", ["hue_beatsync.server", "--reload"])

    with pytest.raises(SystemExit) as stopped:
        runpy.run_module("hue_beatsync.server", run_name="__main__")

    assert stopped.value.code == 3
    assert arguments == [
        "serve",
        "--host",
        "127.0.0.1",
        "--port",
        "8765",
        "--reload",
        "--app",
        "hue_beatsync.server.main:app",
    ]
