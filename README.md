# hue-beatsync

Philips Hue lights that dance to whatever your microphone hears. hue-beatsync
finds the beat in live audio and streams frames to a Hue entertainment area
over the low-latency entertainment API, built on
[hueify](https://github.com/mathisarends/hueify). Each flash fires slightly
ahead of the kick so it lands with it. Steady drums hit hard, while pads and
ambient material glide softly instead.

## Quick start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), a Hue
Bridge on your network and an Entertainment area from the Philips Hue app.

```powershell
git clone https://github.com/mathisarends/hue-beatsync.git
cd hue-beatsync
uvx --from "hueify[cli]" hueify setup      # press the bridge's link button
```

Copy `.env.example` to `.env`, uncomment the variables and fill in the values
setup printed. Then pick your area and start the show:

```powershell
uv run --extra sounddevice hue-beatsync --list-areas
uv run --extra sounddevice hue-beatsync --area "Your Entertainment Area" --mode pulse
```

Stop it with Ctrl+C. [Audio inputs, Windows and wheel install](docs/setup.md)

## Options

| Option | What it does |
| --- | --- |
| `--mode` | Light show: `spectrum`, `pulse` or `sweep` |
| `--device` | Audio input, by index or name from `--list-devices` |
| `--palette` | Which colors: `vivid`, `warm`, `sunset` or `ocean` |
| `--brightness` | Caps light output, 0–100 |
| `--intensity` | How strongly the lights react to the audio, 0–100 |
| `--lead` | Raise it if the lights trail the kick, lower it if they jump ahead |

Brightness and intensity work independently, so `--brightness 20` keeps the
full beat response for a late-night session. For dinner, try
`--palette warm --intensity 25`. `--help` lists every option.

## Server

```powershell
uv run --extra sounddevice python -m hue_beatsync.server
```

Open http://127.0.0.1:8765/docs for interactive controls. On Windows, run it
natively rather than in Docker so it can reach the host's audio inputs.

[Tuning the lights](docs/tuning.md) · [Using it from Python](docs/python.md) · [Server and Docker](hue_beatsync/server/README.md) · [Development](docs/development.md) · [Design notes](docs/design.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
