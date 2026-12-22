# Feedback lab

`hue_beatsync/lab/` replays audio through the real analysis and visuals on a
simulated clock, with no bridge and no lamps. It scores what the lamps would have
done against where the beats really are. Change the tracker or a visual, run it
again, and it says what got better and what got worse.

```powershell
uv sync --dev --all-extras

# Synthetic signals whose beats are known exactly
uv run python -m hue_beatsync.lab synth

# Real tracks: put audio into lab-tracks/ and write their reference beats once
uv run scripts/reference_beats.py lab-tracks
uv run python -m hue_beatsync.lab tracks --baseline lab-out/tracks.json

# One track as a picture, zoomed far enough to see single beats
uv run python -m hue_beatsync.lab tracks lab-tracks/song.mp3 --plot --window 60 72

# What the lights actually hear: a minute from the live input
uv run python -m hue_beatsync.lab record lab-tracks/living-room.wav --seconds 60
```

`--start` and `--seconds` replay only part of each track, which keeps a quick
check quick. Tune on one part and confirm on another. `--mode` is repeatable.

## Reference beats

They come from [beat_this](https://github.com/CPJKU/beat_this), an offline
tracker that reads a whole track at once, forwards and backwards. Our own tracker
cannot be its own judge, and it hears a beat only as it passes. The script pulls
in PyTorch, so it has its own environment instead of an extra of the package.

The references sit on a 20 ms grid. Offsets smaller than that mean nothing on
real tracks, but do on synthetic ones. A gap of more than four beats counts as a
stretch without a beat, and every flash in it as a false one.

## Scores

Light is taken to reach the room `--latency` seconds after its frame, `--lead` by
default. How long that takes in a given room is the one thing the lab cannot know.

| Score | Meaning |
| --- | --- |
| `f_measure` | Flashes within 70 ms of a beat, against missed beats and extra flashes |
| `offset_ms`, `spread_ms` | Median and deviation of light minus beat, positive when late |
| `lock_s` | Slowest start of four hits in a row, from where a beat section starts |
| `locked` | Share of the time flashes were fired ahead of the beat, not in reaction |
| `tempo_ratio` | Tracked over true tempo, 0.5 for half time |
| `onset_f`, `onset_lag_ms` | The onset detector on its own, before any prediction |
| `false_per_min` | Flashes in sections without a beat |
| `flicker` | How much brightness moves per second in those sections |
| `contrast` | How much darker the room gets between hits |

A score is empty where a signal has no section it applies to.

## Signals

Each covers one way to fail. `ambient_pad` and `hats_only` have no beat to follow,
so every flash is a false one. `breakdown_drop` takes the drums away for four bars,
`tempo_change` jumps from 120 to 140 BPM, and `breakbeat_174` may be followed at
half time.

`room_microphone` is the house track as a laptop hears it across a room, with
reverb, dull treble and a noise floor. The pad has seven detuned voices per note,
because fewer beat against each other and pump like a tremolo.
