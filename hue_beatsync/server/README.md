# beatsync server

Minimal FastAPI server that owns a single long-running `BeatSync` instance
and exposes it as `start` / `stop` / `status` over HTTP, so any HTTP
client can drive it without holding the process itself.

From a checkout, run this from the directory containing `.env`:

```powershell
uv run --extra sounddevice python -m hue_beatsync.server
```

With the wheel installed, use `python -m hue_beatsync.server`. Both serve on
http://127.0.0.1:8765, with interactive API controls at `/docs`. For a custom
port or reload, run `uv run --extra sounddevice python -m hue_beatsync.server
--port 9000 --reload` from a checkout. On Linux and
WSL, `./scripts/serve.sh -p 9000 -r` provides the same options.

The module starts FastAPI Canon with a single Uvicorn process so every request
shares the same stream. Leave `WEB_CONCURRENCY` unset. Logs go to stderr. Their
`rid` is the start of the response header `X-Request-ID`. The ASGI import path
remains `hue_beatsync.server.main:app`.

If the Docker container is already using port 8765, stop it with
`docker compose down` or choose a different port for the native server.

On Windows, run from PowerShell to see Windows audio inputs. System playback
requires a system mix or virtual loopback exposed as an input. WSL uses its own
audio backend. `serve.sh` keeps the WSL Python environment in `.venv-wsl`.

## Discovery

`area` and `device` are free-form — an area name or id, a device index or a
fragment of its name. Two read-only routes list the valid choices so a client
can offer a picker instead of guessing:

```bash
curl localhost:8765/areas
curl localhost:8765/devices
```

`/areas` asks the Hue bridge; each entry has `id`, `name`, `channels` and
`active` (already streaming). `/devices` queries the audio backend; each entry
has `index`, `name`, `samplerate`, `channels`, `host_api`, `is_default` (what
you get when `device` is unset) and `supports_exclusive` — the `exclusive`
setting needs a WASAPI device and is rejected on anything else.

Both return `503` with the underlying reason when the bridge or the audio
backend is unreachable.

## Defaults

Settings are grouped by what they affect: `audio` (where the sound comes from),
`analysis` (how it is turned into levels), and `visual` (how those are painted
onto the lights). `area` sits on its own at the top.

`POST /start` accepts every field optional. Any field you omit falls back to a
configured default, then to the built-in default:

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

`PUT /defaults` persists your settings to `beatsync.yml` in the directory where
the server was started. `POST /start` requires an `area` unless you saved one
in that file. Leaving `audio.device` unset uses the default system input.

`visual.brightness` caps the light output and `visual.intensity` sets how
strongly the lights react to the music. Both are percentages from 0 to 100.
`visual.palette` is `vivid`, `warm`, `sunset` or `ocean`.
`visual.lead` is how many seconds a flash fires ahead of its beat, see
[Tuning the lights](../../docs/tuning.md#lead).

Only the fields you pass are updated, group by group — everything else is left
as-is:

```bash
curl -X PUT localhost:8765/defaults -H 'content-type: application/json' \
  -d '{"area": "Living Room", "analysis": {"sensitivity": 1.5}}'
curl localhost:8765/defaults
curl -X POST localhost:8765/start -H 'content-type: application/json' \
  -d '{"visual": {"mode": "sweep"}}'
```

The second call keeps the stored area and sensitivity and only swaps the
visual — setting one field of a group never clears the rest of it.

## Errors

A failed request returns problem details. Branch on `code`. `detail` has the reason:

| Status | `code` | Returned by |
| --- | --- | --- |
| 409 | `sync_already_running`, `sync_start_failed` | `POST /start` |
| 409 | `sync_not_running` | `POST /stop` |
| 422 | `area_required` | `POST /start` |
| 503 | `discovery_unavailable` | `GET /areas`, `GET /devices` |

Invalid settings also return `422`, with FastAPI's list of errors under `detail`.

## Docker

```bash
docker compose up --build
```

Builds the `Dockerfile` in the repo root and serves on `localhost:8765`. The
repo-root `beatsync.yml` is bind-mounted into the container, so defaults
you set via `PUT /defaults` persist back to that file on the host.

### Bridge credentials

The container needs the same Hue credentials as a native run. Copy
`.env.example` to `.env` in the repo root and fill it in:

```
HUE_BRIDGE_IP=192.168.1.42
HUE_APP_KEY=...
HUE_CLIENT_KEY=...
```

`compose.yml` passes that file to the container via `env_file`, which
lands the values in the container's environment - hueify reads environment
variables before any `.env` file, so nothing needs to be mounted or copied into
the image (`.env` is in `.dockerignore`).

Logs mask both keys. Restart the server after changing them.

### Audio in the container

The image ships PortAudio, but a container has no sound hardware of its own.
Without one, PortAudio comes up reporting ALSA with zero devices: `/devices`
answers `503` and `/start` has nothing to capture.

On a **Linux host**, hand the host's sound devices to the container by
uncommenting the `devices:` and `group_add:` lines in `compose.yml`.

On **Windows and macOS**, run the server natively to use the host's audio
inputs. Docker's Linux VM cannot pass those devices through as `/dev/snd`.
