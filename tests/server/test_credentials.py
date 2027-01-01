from pathlib import Path

import pytest
import structlog
from fastapi_canon import cli
from fastapi_canon.testing import running

from hue_beatsync.server.credentials import HueSettings
from hue_beatsync.server.main import composition

logger = structlog.get_logger(__name__)


async def _log_failure(secret: str) -> None:
    async with running(composition.build()):
        try:
            raise RuntimeError(f"handshake with {secret} failed")
        except RuntimeError:
            logger.exception("sync.stream_failed", identity=secret)


@pytest.mark.parametrize("name", ["HUE_APP_KEY", "HUE_CLIENT_KEY"])
async def test_server_masks_keys_from_the_env_file(
    name: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    secret = f"env-file-{name}-0123456789"
    monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text(
        f"# Bühne “Süd”\nHUE_BRIDGE_IP=192.168.1.42\n{name}={secret}\n",
        encoding="utf-8",
    )

    await _log_failure(secret)

    output = capfd.readouterr().err
    assert "handshake with [REDACTED] failed" in output
    assert secret not in output


@pytest.mark.parametrize("name", ["HUE_APP_KEY", "HUE_CLIENT_KEY"])
async def test_server_masks_keys_from_the_environment(
    name: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    secret = f"environment-{name}-0123456789"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(name, secret)

    await _log_failure(secret)

    output = capfd.readouterr().err
    assert "handshake with [REDACTED] failed" in output
    assert secret not in output


async def test_server_starts_without_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("HUE_BRIDGE_IP", raising=False)
    monkeypatch.delenv("HUE_APP_KEY", raising=False)
    monkeypatch.delenv("HUE_CLIENT_KEY", raising=False)

    async with running(composition.build()) as services:
        settings = await services.get(HueSettings)

    assert settings.model_dump() == {
        "hue_bridge_ip": None,
        "hue_app_key": None,
        "hue_client_key": None,
    }


def test_env_example_matches_the_settings(capsys: pytest.CaptureFixture[str]) -> None:
    status = cli.main(["settings", "export", "hue_beatsync.server.main:composition"])

    template = Path(".env.example").read_text(encoding="utf-8")
    assert status == 0
    assert capsys.readouterr().out == template
