# The Nano Gauntlet (LEGO 76223): one Infinity Stone on each output, the RGB output lights
# five LEDs behind and under the gauntlet. Overrides fxos/defaults.py.

DEVICE_NAME = "Nano Gauntlet"

SPEAKER = False             # no speaker: no sounds, no volume controls in HA

# Stone positions as on the set: Time on the thumb, Mind in the big setting on the back
# of the hand, Power, Space, Reality and Soul across the knuckles, index to little finger.
# Each lights for its own colour from HA.
CHANNELS = {
    "time": {"out": 1, "light": "fixed", "hue": 120},       # green, thumb
    "power": {"out": 2, "light": "fixed", "hue": 285},      # purple, index-finger knuckle
    "space": {"out": 3, "light": "fixed", "hue": 225},      # blue, middle-finger knuckle
    "reality": {"out": 4, "light": "fixed", "hue": 0},      # red, ring-finger knuckle
    "soul": {"out": 5, "light": "fixed", "hue": 30},        # orange, little-finger knuckle
    "mind": {"out": 6, "light": "fixed", "hue": 55},        # yellow, back of the hand
}
# The RGB output (the back/underlighting) is always "rgb" and takes HA colours too

DEFAULT_SCENE = "static"      # the resting look is board/scenes/_base.py's look()

AMBIENT_MINUTES = (3, 20)
SHOWCASE_MINUTES = (15, 45)
