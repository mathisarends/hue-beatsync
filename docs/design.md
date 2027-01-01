# Design notes

Why the code does what it does, for anyone who tunes its constants.

## Audio capture

- `exclusive` requests direct WASAPI hardware access. It is the only lever this
  library has for skipping Windows' own effects chain, where noise suppression,
  automatic gain control and some echo cancellers run. It only applies to a
  device's WASAPI entry, and fails if another application holds the device open.
- Automatic gain control runs in that same chain, so an exclusive stream is raw
  hardware output, often 30 to 50 dB quieter than the shared one. `gain`
  compensates. Measure the device and pick one that clears the silence threshold
  without clipping loud music.
- `latency` estimates the seconds between a sound and the arrival of its block.
  `dropouts` counts input overflows, a sign that the analysis is too slow.
- PortAudio cannot propagate an error out of its callback. The capture stores it
  in `failure`, and `BeatSync.run()` polls for it, raising
  `AudioInputError`.

## Analysis

- The five bands are spaced evenly on a log scale, which is how hearing works. A
  speakerphone is limited to speech and carries nothing above roughly 1600 Hz,
  so its top two bands would stay at zero and their lamps dark. Lowering
  `max_frequency` squeezes all five bands into what the device hears.
- `PeakFollower` maps the ratio to a decaying peak onto a decibel window. With a
  plain ratio, an ordinary quiet passage 20 dB down lands at 0.1 and its lamp
  reads as off. The decibel window tracks how loud a passage sounds.
- The silence gate needs 1.5 s below the threshold, so a breakdown, fade or quiet
  bar does not darken the room. Coming back takes only a small margin above the
  gate, because an expensive return would strand a quiet input below it. The
  stream starts settled, so one that opens on silence does not amplify the noise
  floor into a full light show.
- `beats` is a cumulative counter, so slower consumers miss no onset.
  `next_beat_at` is on the analyzer's clock (`now()`, `time.monotonic` by
  default). It is set together with `bpm`, only while the beat grid is trusted.

### Onset detection

Thresholding spectral flux at its recent mean plus a few standard deviations
fires constantly on ambient music, where little variance lets every ripple
through. Three things fix that:

- The spectrum is folded into 24 log-spaced bands before it is differenced. Raw
  bins add up a thousand independent noise fluctuations and bury the drum.
- The rise is measured on log magnitudes, so a band doubling counts the same in
  loud and quiet tracks. Bands far below the loudest one are floored, since they
  hold only noise whose log swings wildly.
- The crest of the flux, how peaked it is, becomes `percussiveness`. It suppresses
  beats on material that has none and lets the visuals slow down.

`percussiveness` rises quickly, so the first kicks of a drop already hit, and
falls slowly, so a fill does not calm the room. The crest needs a few hits before
it believes in a beat, so one hit far above the threshold counts as evidence on
its own. Otherwise a breakdown would cost the drop its first bar.

The onset weights favour the drum body around 200 Hz and the crack around 2 kHz,
which separate a snare or clap from cymbal noise, with a smaller lobe for the
kick around 70 Hz. Other frequencies weigh very little, so sixteenth-note hi-hats
do not drive the lights.

## Tempo

- Reacting to an onset is always late: by the time a kick is detected and the
  bridge has passed the frame on, the lamps trail by a tenth of a second.
  `BeatTracker` follows the beat grid so a beat can be scheduled ahead of time.
- The period comes from the autocorrelation of the onset envelope, weighted
  toward 120 BPM so a kick is not mistaken for its half or double time. A period
  that is not a whole number of hops puts onsets alternately one hop short and
  one long, so each onset is blurred over its neighbours and the lag is refined
  between samples.
- The phase comes from a comb over the recent beats, the latest counting most.
  The best offset is the beat, and the one half a period away is its offbeat.
- The grid is pulled toward each estimate and jumps only after three in a row
  disagree with it, so a fill or a missing kick does not throw it off.
- Confidence is how far the beat stands out from both its offbeat and the
  average, since noise has a best offset too. A lone steady kick scores near one,
  but a full house mix only 0.3 to 0.6, because its snares, hats and bass fill the
  gaps.
- The grid is trusted once four beats were detected within five seconds, and either
  the confidence reaches 0.4 or all four lie on the grid. Dry drums need the latter:
  an offbeat bass as loud as the kick keeps their confidence near 0.1. Pads and
  most hi-hats have a grid too, but never get four beats together.
- Losing it takes longer: four seconds below 0.2, or 15 seconds without a detected
  beat. A shaky grid still beats reacting. Demanding 0.6 throughout threw a correct
  tempo away 70 % of the time on real tracks.
- While the onsets stay below half of their recent strength, the tracker counts on
  at its last tempo. A pad would otherwise pull the grid to wherever its noise
  peaks, up to half a beat off at the drop. The strength is a median over three
  seconds, so a lone crash is no beat.

## Visuals

- A Hue lamp stops being interesting well before zero: a quiet passage at 0.05
  reads as off. `floor` lifts the whole range. Percussive music lowers the floor
  again, because a hit only reads as one when the room goes dark between hits.
- Silence settles at a reduced presence instead of black, which would look as if
  the stream had stopped.
- `intensity` mixes the reaction with a steady 60 %, `Pulse`'s average at full
  intensity. Mixing with full brightness made calm settings the most glaring. The
  colors slow down with its square, since a linear 25 % crossed the wheel every 20
  seconds.
- A palette is a loop of colors that soften into its own white. A neutral white
  would turn candlelight into office light.
- Attack and release follow the percussiveness. A short attack makes a kick land,
  but turns spectral noise into flicker on ambient material.
- A plain four-on-the-floor kick measures only about 0.55 percussive, so the full
  club look is reached at 0.6 and not at a value real music seldom gets to.
- Levels span 42 dB, which flattens a pump: a kick 6 dB above the bars between
  moves its level by a seventh. Stretching by 2.5 maps only the top 17 dB onto
  the lamp, so the same kick moves it by a third.
- The lamps smooth changes on their own and the bridge already lags the music, so
  a `Pulse` flash lands at full strength in the frame of its beat and only its
  decay is smoothed. With a beat to follow, the flash carries the kick and the
  sustained level steps back, since a bassline keeps it up between kicks. Without
  one, the sustained level is the whole show.
- On a beat that hits, the hue cuts to the next color together with the flash. On
  calm material it glides at a bounded rate, the short way around the wheel,
  because jumping on every beat of a fast passage looks like a strobe.
- A beat's strength scales with the gap before it. A kick every half second hits
  fully, while sixteenth-note hi-hats only ripple.
- The step in hue and the strength of a wave scale with the punch, so a breakdown
  drifts instead of cycling the wheel.
- `Sweep` brightens its background on calm material, where no wave contrasts with
  it.
- While the beat grid is trusted, a beat fires in the frame closest to `lead`
  seconds before it is due, since the next one would be half a frame late on
  average. Otherwise it fires when it is detected. Predictions wobble, so a beat
  counts as shown when one fired less than half a period away.

## Frame timing

Windows wakes sleeping threads on a 15.6 ms tick. The frame loop sleeps until the
next 20 ms deadline, so frames left up to a whole tick late: 8.5 ms median and
17 ms worst case, visible as stutter against the beat. `fine_timer()` requests a
1 ms period, which brings that to about 1 ms. The request is process-wide, is
undone on exit, and does nothing on other platforms, whose sleep is precise.

## Server

- A request is layered over the saved defaults group by group, so a partial
  override keeps its sibling fields. Empty groups are not saved.
- PortAudio loads without any sound hardware behind it, as in a container, and
  then reports no devices. An empty list would look like a valid answer, so
  `/devices` reports the backend as unavailable.
- Both device queries hit the blocking audio backend, so they share one thread.
- `supports_exclusive` mirrors the WASAPI check in `SoundDeviceCapture`.
- Stopping cancels playback and not its cleanup, so a stop request cannot
  interrupt the release of the bridge. A stream that fails after its start
  request has returned is logged.
