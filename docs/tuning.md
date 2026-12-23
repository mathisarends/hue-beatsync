# Tuning the lights

## Brightness and intensity

`--brightness` caps light output and `--intensity` sets how strongly the
lights react to the audio. Both work in any mode, take values from 0 to 100
and default to 100. For a late-night session with the full beat response,
use `--brightness 20 --intensity 100`.

Less intensity means smaller swings, softer colors and slower color changes. The
lights settle around 60 % of the cap, about as bright as `pulse` is on average at
full intensity. At zero intensity they hold a steady color.

## Palette

`--palette` picks the colors, in any mode:

| Palette | Colors |
| --- | --- |
| `vivid` | The whole color wheel, the default |
| `warm` | Amber, ember and candlelight |
| `sunset` | Orange, coral, pink and violet |
| `ocean` | Turquoise, azure and indigo |

For dinner, try `--palette warm --intensity 25`, and lower `--brightness` to
taste.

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

## Lead

Reacting to a kick always lands late: the microphone, the bridge and the lamps
add up to about a tenth of a second. So once a steady beat has played for
about three seconds, hue-beatsync follows its tempo and fires each flash
`lead` seconds before the kick is due. It counts on through a breakdown, so the
drop lands on the beat, and goes back to reacting after 15 seconds without drums.

The right `lead` depends on the room. Watch a track with a plain kick: raise
`lead` if the lights trail the kick, lower it if they jump ahead.
