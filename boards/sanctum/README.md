# Sanctum Sanctorum (board 1)

The Doctor Strange diorama in the bedroom: a Pimoroni Tiny FX W. No speaker since Dec 2026
(`SPEAKER = False`): the scenes still name their sounds, so putting one back only needs the WAVs
(see git history for `sounds/`) and `SPEAKER = True`.

| Channel | Out | What | Colour commands treat it as |
|---|---|---|---|
| blast | 1 | Iron Man's repulsor blast, pale blue, aimed up at Wanda (was the street lamp until Dec 2026) | pale blue (hue 200): light blue and cyan |
| pink | 2 | pink noodle, Zombie -> Dark Strange | pink (hue 330) |
| blue | 3 | blue noodle spiral + dish strip, Dark -> Zombie | blue (hue 235 ± 30, so violet-blues count) |
| hex_l | 4 | Wanda's left hand -> Mordo | red (hue 0) |
| hex_r | 5 | Wanda's right hand -> Wong | red (hue 0) |
| house | 6 | house interior | warm white |
| rgb | - | wall lamps + Strange's spell | any colour |

## Modes (HA Mode select)

| Mode | What |
|---|---|
| Static | house lit, everything else dark (the default) |
| Ambient | Static + a small silent vignette every 3-30 minutes |
| Showcase | Ambient + one of the animations below every 15-45 minutes |
| Battle | every fight simmering at once; Iron Man takes a shot at Wanda every few seconds |

## Animations (HA buttons; Showcase picks from all of them)

| Button | Length | What |
|---|---|---|
| Strange's Volley | 14 s | spell volley; each shot browns out the house |
| Convergence | 13 s | every fight at full tilt, Iron Man firing fast, a shockwave, darkness |
| Wanda's Hex | 13 s | hands smoulder then blaze, the Sanctum bleeds red, Iron Man fires back, then dark |
| Repulsor Blast | 8 s | Iron Man powers up and fires at Wanda; the wall lamps flash pale blue, her hands flare |
| Noodle Duel | 17 s | pink vs blue tug of war builds until one breaks through |
| Power Cut | 11 s | the house fights and fails, the magic glows in the dark, power stutters back |
| Sling Ring Portal | 10 s | golden sparks whirl up on the RGB, hold, snap shut |

## Colour commands

The diorama's light follows HA like any colour light (see docs/lights.md): blue lights the blue
noodle and the RGB, light blue and cyan Iron Man's blast, red Wanda's hands, warm whites the house.
Cool whites only tint the RGB, since the street lamp went.
Pressing a button during a colour plays the animation, then hands back to the colour.
