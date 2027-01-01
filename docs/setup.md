# Setup

## Credentials

hue-beatsync reads `HUE_BRIDGE_IP`, `HUE_APP_KEY` and `HUE_CLIENT_KEY` from
`.env` in the directory you run it in. If you still need credentials, run
`uvx --from "hueify[cli]" hueify setup` and press the bridge's link button when
prompted. Copy `.env.example` to `.env`, uncomment the variables and fill in the
values setup returns.
Existing credentials can go directly into `.env`.

## Areas and audio inputs

```powershell
uv run --extra sounddevice hue-beatsync --list-areas
uv run --extra sounddevice hue-beatsync --list-devices
uv run --extra sounddevice hue-beatsync --area "Your Entertainment Area" --mode pulse --brightness 25 --seconds 20
```

Pass `--area` a name or ID from `--list-areas`. Without `--device` the show
uses the default audio input. Pass `--device` with an index or name from
`--list-devices` to choose another one. `--seconds` stops the show after that
long. Without it the show runs until you press Ctrl+C.

On Windows, use a microphone for sound in the room. To capture playback, select
a system mix or virtual loopback if Windows exposes it as an input.

## Installing the wheel

When installing a built wheel, include the `sounddevice` extra:

```powershell
python -m pip install "path/to/hue_beatsync-0.1.0-py3-none-any.whl[sounddevice]"
```

The installed `hue-beatsync` command reads `.env` from the directory you run it in.
