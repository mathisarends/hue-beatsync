# beatsync server

A small FastAPI server that owns one long-running `BeatSync`, so any HTTP client
can start and stop the lights.

From a checkout, run this in the directory containing `.env`:

```powershell
uv run --extra sounddevice python -m hue_beatsync.server
```

With the wheel installed, use `python -m hue_beatsync.server`. Open
http://127.0.0.1:8765/docs for interactive controls and every field.
`--port 9000` changes the port and `--reload` restarts on source changes. On
Linux and WSL, `./scripts/serve.sh -p 9000 -r` does the same. It keeps the WSL
environment in `.venv-wsl`. On Windows, start the server from PowerShell, because
WSL does not see the Windows audio inputs.

All requests share one stream in one process, so leave `WEB_CONCURRENCY` unset.
Logs go to stderr and mask both Hue keys. Restart the server after changing a
key. The `rid` in the logs is the start of the response header `X-Request-ID`.
The ASGI import path is `hue_beatsync.server.main:app`.

## Areas and devices

```bash
curl localhost:8765/areas
curl localhost:8765/devices
```

`area` takes an ID or name from `/areas`. `device` takes an index or part of a
name from `/devices`. The `exclusive` setting needs a device with
`supports_exclusive` (WASAPI) and is rejected on any other.

## Defaults

Every field of `POST /start` is optional. An omitted field falls back to your
saved default, then to the built-in one:

```yaml
audio:
  exclusive: false
  gain: 1.0
analysis:
  sensitivity: 1.2
  gamma: 1.0
  floor: 0.18
  max_frequency: 14000.0
visual:
  mode: pulse
  rate: 50
  lead: 0.1
  palette: vivid
  brightness: 100
  intensity: 100
```

`area` has no built-in default, so send it or save it. Without `audio.device` the
server uses the default system input. [Tuning the lights](../../docs/tuning.md)
explains the visual settings.

`PUT /defaults` saves settings to `beatsync.yml` in the directory where the server
was started. It changes only the fields you pass:

```bash
curl -X PUT localhost:8765/defaults -H 'content-type: application/json' \
  -d '{"area": "Living Room", "analysis": {"sensitivity": 1.5}}'
curl localhost:8765/defaults
curl -X POST localhost:8765/start -H 'content-type: application/json' \
  -d '{"visual": {"mode": "sweep"}}'
```

The last call keeps the saved area and sensitivity.

## Errors

A failed request returns problem details. Branch on `code`. `detail` has the reason:

| Status | `code` | Returned by |
| --- | --- | --- |
| 409 | `sync_already_running`, `sync_start_failed` | `POST /start` |
| 409 | `sync_not_running` | `POST /stop` |
| 422 | `area_required` | `POST /start` |
| 503 | `discovery_unavailable` | `GET /areas`, `GET /devices` |

Invalid values and unknown fields also return `422`, with FastAPI's list of errors
under `detail`. Unknown keys in `beatsync.yml` are ignored.

## Docker

Fill in `.env` as described in [Setup](../../docs/setup.md#credentials), then run:

```bash
docker compose up --build
```

This also serves on port 8765, so stop it with `docker compose down` before you
start a native server there. Saved defaults persist in the repository's
`beatsync.yml`.

A container has no sound hardware: `/devices` answers `503` and `/start` cannot
capture anything. On a Linux host, uncomment `devices:` and `group_add:` in
`compose.yml`. On Windows and macOS, run the server natively, because Docker's
Linux VM cannot reach the host's audio inputs.
