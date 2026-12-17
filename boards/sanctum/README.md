# Sanctum Sanctorum (board 1)

The Doctor Strange diorama in the bedroom: a Pimoroni Tiny FX W.

| Channel | Out | What | Colour commands treat it as |
|---|---|---|---|
| street | 1 | street lamp, back right | cool white |
| pink | 2 | pink noodle, Zombie -> Dark Strange | pink (hue 330) |
| blue | 3 | blue noodle spiral + dish strip, Dark -> Zombie | blue (hue 225) |
| hex_l | 4 | Wanda's left hand -> Mordo | red (hue 0) |
| hex_r | 5 | Wanda's right hand -> Wong | red (hue 0) |
| house | 6 | house interior | warm white |
| rgb | - | wall lamps + Strange's spell | any colour |

## Modes (HA Mode select)

| Mode | What |
|---|---|
| Static | house + street lamp on, silent (the default) |
| Ambient | Static + a small silent vignette every 3-30 minutes |
| Showcase | Ambient + one of the animations below every 15-45 minutes, at the Showcase volume |
| Battle | every fight simmering at once, Tesla coil |

## Animations (HA buttons; Showcase picks from all of them)

| Button | Length | Sound | What |
|---|---|---|---|
| Strange's Volley | 14 s | sparks | spell volley; each shot browns out the house and street lamp |
| Convergence | 13 s | teleporter | every fight at full tilt, a shockwave, darkness |
| Wanda's Hex | 13 s | arc buzz | hands smoulder then blaze, the Sanctum bleeds red, then goes dark |
| Noodle Duel | 17 s | Tesla coil | pink vs blue tug of war builds until one breaks through |
| Power Cut | 11 s | sparks | lights fight and fail, magic glows in the dark, power stutters back |
| Sling Ring Portal | 10 s | teleporter | golden sparks whirl up on the RGB, hold, snap shut |

## Colour commands

The diorama's light follows HA like any colour light (see docs/lights.md): blue lights the blue
noodle and the RGB, red lights Wanda's hands, warm temperatures the house, cool the street lamp.
Pressing a button during a colour plays the animation, then hands back to the colour.
