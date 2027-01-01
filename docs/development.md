# Development

```powershell
uv sync --dev --all-extras
uv run smelt style sync --check --active
uv run ruff check --no-fix --no-fix-only
uv run ruff format --check
uv run smelt check
uv run fastapi-canon check
uv run pytest
```

CI runs the same checks. Canon checks that every router and feature in
`hue_beatsync.server` is installed, that each route declares the errors it can
raise, and that the server follows Canon's conventions.

`.env.example` is generated from `HueSettings`. After changing those settings,
delete it and create it again:

```powershell
uv run fastapi-canon settings export hue_beatsync.server.main:composition --output .env.example
```

The [project settings](../smelt.yml) extend Smelt's House Style for code, tests
and Markdown. They check two import boundaries: modules form no cycles, and the
library, command and server load without the optional extras. Local checks, CI
and hooks use the locked Smelt and Ruff versions.

`.smelt/style.yml` is a copy of the House Style. Do not edit it: put deviations in
`smelt.yml`. After an upgrade of Smelt, run `uv run smelt style sync` and
`uv run smelt extensions sync`. `.smelt/ruff.toml` holds the project's own Ruff
settings.

Install the pre-commit hooks with `uv run pre-commit install`. They run Ruff on
staged files, Smelt on staged changes and the Canon structure and error checks.
`uv run smelt explain RULE` describes a finding.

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
