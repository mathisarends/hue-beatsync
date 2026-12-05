# Development

```powershell
uv sync --dev --all-extras
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

The [Smelt policy](../smelt.yml) checks Python import boundaries, package
conventions, and test quality. Install the pre-commit hooks with
`uv run pre-commit install`. The Smelt hook checks staged changes. Run the same
full check as CI with:

```powershell
uvx --python 3.14 --from smelt-cli==0.22.0 smelt check --strict-coverage --fail-on warning
```

Keep the Smelt version in `.pre-commit-config.yaml` and the CI workflow in sync.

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
- `cli.py` is the `hue-beatsync` command.
- `server/` is a small FastAPI server that owns one running `BeatSync` and
  exposes it as `start` / `stop` / `status` over HTTP, see the
  [server README](../hue_beatsync/server/README.md).
