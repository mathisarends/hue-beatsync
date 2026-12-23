# Using it from Python

```python
import asyncio

from hue_beatsync import BeatSync


async def main() -> None:
    async with BeatSync("Musikbereich") as beatsync:
        await beatsync.run()


asyncio.run(main())
```

Pass `device`, `mode`, `rate`, `exclusive`, or `gain` only when their defaults
need changing. The remaining settings come in two groups (see
[Tuning the lights](tuning.md)):

```python
from hue_beatsync import AnalysisOptions, BeatSync, VisualOptions

beatsync = BeatSync(
    "Musikbereich",
    mode="sweep",
    analysis_options=AnalysisOptions(sensitivity=1.5, max_frequency=8_000),
    visual_options=VisualOptions(floor=0.12, brightness=60),
)
```

`VisualOptions` also takes `palette`, `intensity`, `gamma`, and `lead`. Its `floor`
defaults to 0.18, while a `BeatSync` without `visual_options` uses 0.12.
`palette_names()` returns the palettes.

`BeatSync` creates and closes the Hue client, entertainment stream, and audio
capture inside its context manager. Every error it raises itself derives from
`BeatSyncError`. Errors from the bridge derive from hueify's `HueifyError`.
The system-audio backend is an optional extra:

```powershell
python -m pip install ".[sounddevice]"
```

## The parts on their own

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
`create_visual()` so applications do not depend on internal registries. The
visual classes and `create_visual()` accept `VisualOptions`.

`analyzer.features` is an immutable snapshot of the latest analysis. `beats` only
ever counts up, and `next_beat_at` is a time on the clock that `analyzer.now()`
reads. [Design notes](design.md) explain every value.

## Areas and diagnostics

```python
from hue_beatsync.areas import stop_area
from hue_beatsync.diagnostics import diagnose_audio

await stop_area("Musikbereich")
report = await diagnose_audio("Microphone", duration_seconds=5.0)
```

`stop_area` releases an area that a crashed stream left active. `diagnose_audio`
samples an input and reports its loudness, beats, latency, and dropouts, which
helps to choose `gain`.
