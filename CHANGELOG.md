# Changelog

## Unreleased

### Breaking

The server module, shell script and Docker image now start one process through
FastAPI Canon. Previously, `WEB_CONCURRENCY=2` could start two independent
stream managers. Now the server rejects multiple workers at startup. Unset
`WEB_CONCURRENCY` or set it to `1`.

The server reports failed requests as problem details with the content type
`application/problem+json`. The status codes and `detail` stay the same. Match on
the new `code` instead of the text:

```python
# before
{"detail": "no sync is running"}

# after
{
    "type": "urn:fastapi-canon:problem/sync_not_running",
    "title": "Sync not running",
    "status": 409,
    "detail": "no sync is running",
    "code": "sync_not_running",
}
```

`POST /start` and `PUT /defaults` reject unknown fields with `422`. They used to
ignore them, so a typo had no effect. Correct or remove such fields. Unknown keys in
`beatsync.yml` are still ignored.

```python
# before: 200, and the brightness stayed the same
{"visual": {"brightnes": 20}}

# after: 422 for "brightnes", so send
{"visual": {"brightness": 20}}
```

Settings that fail validation still return FastAPI's `application/json` body with a
list under `detail`. In the OpenAPI schema, one problem schema per code replaces
`ErrorDetail`, so regenerate generated clients.

`BeatSync` takes its analysis and visual settings as two objects:

```python
# before
BeatSync("Studio", sensitivity=1.5, max_frequency=1600, floor=0.12, brightness=80)

# after
BeatSync(
    "Studio",
    analysis_options=AnalysisOptions(sensitivity=1.5, max_frequency=1600),
    visual_options=VisualOptions(floor=0.12, brightness=80),
)
```

- `sensitivity` and `max_frequency` moved to `AnalysisOptions`.
- `gamma`, `floor`, `lead`, `brightness` and `intensity` moved to `VisualOptions`.
- `BeatSync` still uses `floor=0.12` when you pass no `visual_options`.
  `VisualOptions()` itself defaults to `floor=0.18`, like the visuals always did.
  Pass `floor=0.12` along with your other options to keep the former look.
- The attributes `BeatSync.brightness`, `intensity`, `gamma`, `floor` and `lead`
  are now fields of `BeatSync.visual_options`.
- Invalid visual settings now fail when `VisualOptions` is created instead of
  when the stream opens.

`create_visual`, `Spectrum`, `Pulse` and `Sweep` take the same object:

```python
# before
create_visual("pulse", positions, analyzer, gamma=1.2, lead=0.05)
Pulse(positions, analyzer, 1.2, brightness=80)
Sweep(positions, analyzer, 1.0, 0.18, 0.1, 0.7, 0.25)

# after
create_visual("pulse", positions, analyzer, options=VisualOptions(gamma=1.2, lead=0.05))
Pulse(positions, analyzer, VisualOptions(gamma=1.2, brightness=80))
Sweep(positions, analyzer, travel=0.7, width=0.25)
```

`Visual` is an abstract base class, and `paint` receives `beat` by keyword:

```python
# before
def paint(self, frame, tick, features, beat): ...


# after
def paint(self, frame, tick, features, *, beat): ...
```

Errors share the base class `BeatSyncError` and no longer derive from
`ValueError` or `RuntimeError`:

| Before | After | Raised when |
| --- | --- | --- |
| `ValueError` | `InvalidSettingError` | a setting or argument is rejected |
| `RuntimeError` | `AudioInputError` | no input matches or the `sounddevice` extra is missing |
| the original exception | `AudioInputError` with the original as `__cause__` | processing captured audio fails while `BeatSync.run()` is active |
| `RuntimeError` | `AreaBusyError` | the area is already streaming |
| `RuntimeError` | `SyncStateError` | a `BeatSync` is opened or run twice, or run before it is open |
| `AreaNotFoundError(ValueError)` | `AreaNotFoundError(BeatSyncError)` | `stop_area` finds no match |
| `SyncAlreadyRunning`, `SyncNotRunning`, `DiscoveryUnavailable` (`RuntimeError`) | same names, based on `BeatSyncError` | the server rejects a request |

```python
# before
except (ValueError, RuntimeError): ...

# after
except BeatSyncError: ...
```

Errors that hueify raises itself are unchanged.

`diagnose_audio` and its report name their unit:

```python
# before
report = await diagnose_audio(duration=5.0, interval=0.1)
report.duration

# after
report = await diagnose_audio(duration_seconds=5.0, interval_seconds=0.1)
report.duration_seconds
```

`SoundDeviceCapture` takes `exclusive` and `gain` by keyword only:

```python
# before
SoundDeviceCapture(device, analyzer.feed, 512, True, 2.0)

# after
SoundDeviceCapture(device, analyzer.feed, 512, exclusive=True, gain=2.0)
```

`SpectralAnalyzer.bands` returns `FrequencyBand(low_hz, high_hz)` named tuples.
Unpacking and indexing still work.

### Added

- The feedback lab, `python -m hue_beatsync.lab`, replays audio offline and scores
  the lights against the true beats, see `docs/lab.md`.
- `lead` can be set through the server and in `beatsync.yml`, under `visual`.
- `palette` limits the lights to one range of colors: `vivid`, `warm`, `sunset` or
  `ocean`. `vivid` is the default and looks like before. It is available as
  `--palette`, in `VisualOptions` and through the server. `palette_names()` lists
  the choices.

### Changed

- The lights hold on to a beat once they have found it, also through a breakdown.
  On ten test tracks they now fire ahead of the beat more than 80 % of the time,
  up from about a third, and more than twice as many flashes land on it.
- A flash fires in the frame closest to its time, 10 ms earlier on average. Lower
  `lead` slightly if you tuned it by eye and the lights now jump ahead.
- Colors drift in calm passages instead of stepping as far as on a hard beat.
- Less `intensity` now also means softer colors and slower color changes. It used
  to make the lights brighter and more saturated. They now settle around 60 % of
  `brightness` instead of 100 %, so raise `brightness` if you run a low intensity
  in a bright room. At 100, the default, nothing changes.
- Apart from the new `lead` and `palette`, the error format and the rejected unknown
  fields, the HTTP API, the command line and the format of `beatsync.yml` are
  unchanged.
- The server writes all logs to stderr, including the requests that used to go to
  stdout. Startup and shutdown appear as `service.started` and `service.stopped`.
- Development checks use Smelt 0.43.0 with its House Style and Ruff, locked as
  development dependencies. The style is checked in as `.smelt/style.yml`, the
  Ruff settings as `.smelt/ruff.toml`. `docs/development.md` lists the commands.
- Import checks cover module cycles and the optional extras. Smelt no longer
  enforces layers, allowed libraries per module or package entry points.
- Smelt also checks the Markdown files: each guide needs a word budget in `smelt.yml`.
- Smelt reports sibling modules that share a filename prefix and module names with
  more than three underscore-separated parts.
- Smelt reports string enums with identical members, boolean parameters that
  exclude each other, repeated inline `Annotated` parameters and mutable
  collections on frozen Pydantic models.
- Smelt reports tests that import another test module and methods that return
  their own instance without `Self`.
- Smelt reports nested classes, and local functions in production code, that use
  nothing from the enclosing scope.

### Fixed

- The server log masks the Hue keys inside error messages and tracebacks too. It used
  to mask them only next to a known name such as `HUE_APP_KEY`.
- `BeatSync.run()` raises a `TimeoutError` from the stream. It used to return as if
  the requested `seconds` had passed.
