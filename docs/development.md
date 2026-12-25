# Development

```powershell
uv sync --dev --all-extras
uv run smelt verify
uv run pytest
```

`smelt verify` runs Ruff, the format check and Smelt. The
[project settings](../smelt.yml) extend the shared Smelt Policy and check import
boundaries, package conventions, code style, and test quality. Smelt and Ruff are
locked development dependencies, so `uv run smelt` is the same version locally, in
CI, and in the hook.

`.smelt/base.yml` and `.smelt/ruff.toml` are copies of the shared settings. Do not
edit them: put deviations in `smelt.yml` or `pyproject.toml`. After an upgrade of
Smelt, run `uv run smelt policy sync`.

Install the pre-commit hooks with `uv run pre-commit install`. They run Ruff on
staged files and Smelt on staged changes. `uv run smelt explain RULE` describes a finding.

Code carries no comments, and only protocols and abstract classes have
docstrings. Record a reason that a name cannot express in the
[design notes](design.md).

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
- `options.py` holds the settings that callers pass around, and `errors.py` the
  exceptions they can catch.
- `smoothing.py` contains the time-based filters used by analysis and visuals.
- `beatsync.py` ties it all together: capture, analysis, visuals and the Hue
  stream behind one context manager.
- `areas.py` lists and releases entertainment areas. `diagnostics.py` measures an
  audio input, and `timing.py` keeps the frame loop on time on Windows.
- `cli.py` is the `hue-beatsync` command.
- `server/` is a small FastAPI server that owns one running `BeatSync` and
  exposes it as `start` / `stop` / `status` over HTTP, see the
  [server README](../hue_beatsync/server/README.md).
- `lab/` replays audio offline and scores the lights against the true beats, see
  the [feedback lab](lab.md).
