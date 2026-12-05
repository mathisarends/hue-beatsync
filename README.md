# hue-beatsync

Philips Hue lights that dance to whatever your microphone hears. hue-beatsync
listens to live audio, finds the beat, and streams frames to a Hue
entertainment area over the low-latency DTLS entertainment API, built on
[hueify](https://github.com/mathisarends/hueify).

- **On the beat.** A beat tracker follows tempo and phase, so each flash fires
  slightly *ahead* of the kick and lands with it, instead of trailing it by the
  tenth of a second the microphone, bridge and lamps add up to.
- **Disco or ambient, by track.** Steady drums hit hard: the room goes dark
  between kicks and the color cuts with each one. Pads and ambient material
  glide softly instead.
- **Three light shows:** `spectrum`, `pulse` and `sweep`.

## Quick start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), a Hue
Bridge on your network, and an Entertainment area created in the Philips Hue
app. Run the following in PowerShell:

```powershell
git clone https://github.com/mathisarends/hue-beatsync.git
cd hue-beatsync
```

If you still need credentials, run `uvx --from "hueify[cli]" hueify setup`
and press the bridge's link button when prompted. Copy `.env.example` to
`.env` and fill in the `HUE_BRIDGE_IP`, `HUE_APP_KEY`, and `HUE_CLIENT_KEY`
values returned by setup. Existing credentials can go directly into `.env`.

```powershell
uv run --extra sounddevice hue-beatsync --list-areas
uv run --extra sounddevice hue-beatsync --list-devices
uv run --extra sounddevice hue-beatsync --area "Your Entertainment Area" --mode pulse --brightness 25 --seconds 20
```

Replace the example area with a name or ID from `--list-areas`. The test uses
the default audio input. Pass `--device` with an index or name from
`--list-devices` to choose another input. On Windows, use a microphone for
sound in the room. To capture playback, select a system mix or virtual loopback
if Windows exposes it as an input.

Omit `--seconds` for a continuous show and stop it with Ctrl+C. `--brightness`
caps light output and `--intensity` sets how strongly it reacts to the audio.
Both take values from 0 to 100 and default to 100. At zero intensity the
lights hold a steady color. Add `--help` to the command to see all options.

When installing a built wheel, include the `sounddevice` extra with
`python -m pip install "path/to/hue_beatsync-0.1.0-py3-none-any.whl[sounddevice]"`.
The installed `hue-beatsync` command reads `.env` from the directory you run it in.

## Layout

One flat package, `hue_beatsync/`:

- `analysis.py` extracts normalized bands, energy, beats, tempo, and how
  percussive the material is at all, which lets the visuals stay calm on music
  that has no beat to follow.
- `tempo.py` follows the beat grid so a beat can be acted on before it lands.
- `audio/ports.py` defines the capture contract implemented by interchangeable
  backends without depending on a particular input library.
- `audio/sounddevice.py` discovers system inputs and streams mono blocks from them.
- `visuals.py` maps the latest analysis snapshot onto Hue frames.
- `smoothing.py` contains the time-based filters used by analysis and visuals.
- `beatsync.py` ties it all together: capture, analysis, visuals and the Hue
  stream behind one context manager.
- `server/` is a small FastAPI server that owns one running `BeatSync` and
  exposes it as `start` / `stop` / `status` over HTTP, see the
  [server README](hue_beatsync/server/README.md).

## Using it from Python

```python
import asyncio

from hue_beatsync import BeatSync


async def main() -> None:
    async with BeatSync("Musikbereich") as beatsync:
        await beatsync.run()


asyncio.run(main())
```

Pass `device`, `mode`, `rate`, `brightness`, `intensity`, `sensitivity`, `gamma`,
`floor`, `lead`, or `max_frequency` only when their defaults need changing.
`BeatSync` creates and closes the Hue client, entertainment stream, and audio
capture inside its context manager. The system-audio backend is an optional extra:

```powershell
python -m pip install ".[sounddevice]"
```

Audio capture, spectral analysis and visual rendering are also available on
their own:

```python
from hue_beatsync import SoundDeviceCapture, SpectralAnalyzer, resolve_device

device = resolve_device("Microphone")
analyzer = SpectralAnalyzer(device.samplerate)

with SoundDeviceCapture(device, analyzer.feed):
    features = analyzer.features
```

Available visual names are returned by `visual_names()`. Construct them through
`create_visual()` so applications do not depend on internal registries.

## How the lights react

`floor` sets the minimum level for ambient passages before intensity and
brightness are applied. Silence settles into a dimmer glow. `gamma` above 1
restores contrast if the result looks too flat.

How hard the lights hit follows how percussive the music is. On a steady beat
the floor drops, the room goes dark between kicks, each flash lands at full
strength in the frame its beat arrives in, and the color cuts with it. On
ambient material the lights glide between colors and none of that applies.
On Windows the stream also asks for a 1 ms system timer while it runs, so
frames leave on time instead of up to 17 ms late.

Reacting to a kick always lands late: the microphone, the bridge and the lamps
add up to about a tenth of a second. So once a steady beat has played for
about three seconds, hue-beatsync follows its tempo and fires each flash
`lead` seconds before the kick is due, falling back to reacting whenever the
beat gets lost. The right `lead` depends on the room. Watch a track with a
plain kick: raise `lead` if the lights trail the kick, lower it if they jump
ahead.

## Running the server

```powershell
uv run --extra sounddevice python -m hue_beatsync.server
```

Open http://127.0.0.1:8765/docs for interactive controls. Run the server directly
on Windows so it can access the host's audio inputs. See the
[server README](hue_beatsync/server/README.md) for API examples and Docker setup.

## Development

```powershell
uv sync --dev --all-extras
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

The [Smelt policy](smelt.yml) checks Python import boundaries, package conventions,
and test quality. Install the pre-commit hooks with `uv run pre-commit install`.
The Smelt hook checks staged changes. Run the same full check as CI with:

```powershell
uvx --python 3.14 --from smelt-cli==0.22.0 smelt check --strict-coverage --fail-on warning
```

Keep the Smelt version in `.pre-commit-config.yaml` and the CI workflow in sync.

## License

[MIT](LICENSE)
