# The Sanctum Sanctorum diorama (bedroom). Overrides fxos/defaults.py and config/secrets.py.

DEVICE_NAME = "Sanctum Diorama"

# "light" says what each output is, so HA colour commands know what to light.
CHANNELS = {
    "street": {"out": 1, "light": "cool"},                # street lamp, back right
    "pink": {"out": 2, "light": "fixed", "hue": 330},     # pink noodle, Zombie -> Dark Strange
    "blue": {"out": 3, "light": "fixed", "hue": 225},     # blue noodle spiral + dish strip, Dark -> Zombie
    "hex_l": {"out": 4, "light": "fixed", "hue": 0, "min_sat": 50},     # Wanda's left hand -> Mordo
    "hex_r": {"out": 5, "light": "fixed", "hue": 0, "min_sat": 50},     # Wanda's right hand -> Wong
    "house": {"out": 6, "light": "warm"},                 # house interior
}
# The RGB output (wall lamps + Strange's spell) is always "rgb"

DEFAULT_SCENE = "static"      # the resting look is board/scenes/_base.py's look()

AMBIENT_MINUTES = (3, 30)     # vignettes every 3-30 minutes
SHOWCASE_MINUTES = (15, 45)
CHANNEL_GAIN = {"hex_l": 3, "hex_r": 3}
