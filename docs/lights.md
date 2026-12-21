# Lights and colour requests

Home Assistant sees each diorama as **one colour light** (named after the device, e.g.
"Sanctum Diorama", entity `light.sanctum_diorama_display`). HA never needs to know what a
diorama has: it sends an ordinary colour, colour temperature or effect, and the board maps
that onto its own outputs. Because it's a normal light in an area, "turn the bedroom lights
blue" reaches it like any other bedroom light.

## What the light does

| HA sends | Board does |
|---|---|
| on with a colour (hs) or a colour temperature | plays it as a colour request (the runtime's intent layer) |
| on with an effect | effects are the loop scenes: drops any colour, switches to that scene |
| on with effect "Solid colour" | brings back the last colour |
| on with effect "Vibe" (and usually a colour) | the colour, plus the board's `VIBE` lights always taking part (boards with `VIBE` set only) |
| brightness only | one brightness for scenes and colours alike |
| plain on | drops any colour, resumes the scene |
| off | dark and silent, colour cleared |

A once scene (scene buttons) still plays over a colour and then hands back to it.
The Mode select stays, for dashboards. The prototype's separate "Colour override" light is
removed from HA on first announce.

## Telling the board what it has

Each output in `board/config.py` says what kind of light it is:

```python
CHANNELS = {
    "house":  {"out": 6, "light": "warm"},
    "street": {"out": 1, "light": "cool"},
    "pink":   {"out": 2, "light": "fixed", "hue": 330},
    "blue":   {"out": 3, "light": "fixed", "hue": 225},
    "hex_l":  {"out": 4, "light": "fixed", "hue": 0, "min_sat": 50},
    "glow":   {"out": 5, "light": "effect"},      # scenes only
}
RGB_LIGHT = True    # the RGB output takes part in colour requests
```

Kinds: `warm`, `cool`, `white` (neutral), `fixed` (one colour: `hue` 0-360, optional
`tolerance` in degrees, default 25, and `min_sat` in %), `effect` (colour requests leave it
dark). The old `{"name": 3}` form means `effect`.

Add `"dimmable": False` to a light that's only ever fully on or off. Its output snaps to on
at half level and up, and ignores the light's brightness. When none of a board's lights can
dim and `RGB_LIGHT = False`, HA gets a plain on/off light (colour mode `onoff`: no brightness,
no colour, effects are still the loop scenes). The test board (63, `boards/test/`) is one:

```python
DEVICE_NAME = "test board"
CHANNELS = {"led": {"out": 2, "light": "cool", "dimmable": False}}
RGB_LIGHT = False
REST_LOOK = {"led": 1.0}     # Static, the default mode: LED on
```

The board publishes a summary on `fxos/<uid>/capabilities`, shown as the light's attributes.

## Vibe

`VIBE = ["pink", "blue"]` in `board/config.py` adds a "Vibe" effect. With it, the RGB takes
HA's colour exactly, and the `VIBE` light nearest that colour always comes on. Any other
`VIBE` light within 60° joins it, so a purple between pink and blue lights both. The bedroom's
vibe mode uses it, so the Sanctum's noodles light whatever colour the vibe lamps happen to be.

## The mapping (`fxos/intents.py`)

- **Colour:** every fixed light within its tolerance of the hue (and above its `min_sat`)
  comes on; the RGB takes the exact colour; whites stay off.
- **Colour temperature:** 2700 K or below lights warm whites, 5000 K or above cool whites,
  and in between they blend. The RGB gets a matching white tint.
- **Near white** (saturation under 15%): both whites.

On the Sanctum: blue -> blue noodle + RGB blue; pink or hot pink -> pink noodle; red ->
Wanda's hands; light blue or cyan -> Iron Man's blast; green -> RGB only; 2000 K -> house;
6500 K -> RGB only (no cool white since Dec 2026).
Cases are in `tests/test_intents.py`; the light's behaviour is in `tests/test_ha.py`.
