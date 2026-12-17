# The Nano Gauntlet (LEGO 76223): one Infinity Stone on each output, the RGB output lights
# five LEDs behind and under the gauntlet. No speaker. Overrides fxos/defaults.py.

DEVICE_NAME = "Nano Gauntlet"

# Stone positions as on the set: four on the knuckles, Mind on the thumb, Time in the
# big setting on the back of the hand. Each lights for its own colour from HA.
CHANNELS = {
    "time": {"out": 1, "light": "fixed", "hue": 120},       # green, back of the hand
    "power": {"out": 2, "light": "fixed", "hue": 285},      # purple, ring-finger knuckle
    "space": {"out": 3, "light": "fixed", "hue": 225},      # blue, index-finger knuckle
    "reality": {"out": 4, "light": "fixed", "hue": 0},      # red, middle-finger knuckle
    "soul": {"out": 5, "light": "fixed", "hue": 30},        # orange, little-finger knuckle
    "mind": {"out": 6, "light": "fixed", "hue": 55},        # yellow, thumb
}
# The RGB output (the back/underlighting) is always "rgb" and takes HA colours too

DEFAULT_SCENE = "static"      # the resting look is board/scenes/_base.py's look()

AMBIENT_MINUTES = (3, 20)
SHOWCASE_MINUTES = (15, 45)
