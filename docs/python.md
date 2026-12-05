# Using it from Python

```python
import asyncio

from hue_beatsync import BeatSync


async def main() -> None:
    async with BeatSync("Musikbereich") as beatsync:
        await beatsync.run()


asyncio.run(main())
```

Pass `device`, `mode`, `rate`, `brightness`, `intensity`, `sensitivity`, `gamma`,
`floor`, `lead`, or `max_frequency` only when their defaults need changing
(see [Tuning the lights](tuning.md)). `BeatSync` creates and closes the Hue
client, entertainment stream, and audio capture inside its context manager.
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
`create_visual()` so applications do not depend on internal registries.
