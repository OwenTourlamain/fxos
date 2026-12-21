# The Sanctum Sanctorum diorama (bedroom). Overrides fxos/defaults.py and config/secrets.py.

DEVICE_NAME = "Sanctum Diorama"

# "light" says what each output is, so HA colour commands know what to light.
CHANNELS = {
    "blast": {"out": 1, "light": "fixed", "hue": 200},    # Iron Man's repulsor blast, pale blue, aimed up at Wanda
    "pink": {"out": 2, "light": "fixed", "hue": 330},     # pink noodle, Zombie -> Dark Strange
    "blue": {"out": 3, "light": "fixed", "hue": 235, "tolerance": 30},  # blue noodle spiral + dish strip, Dark -> Zombie; 205-265, so violet-blues count
    "hex_l": {"out": 4, "light": "fixed", "hue": 0, "min_sat": 50},     # Wanda's left hand -> Mordo
    "hex_r": {"out": 5, "light": "fixed", "hue": 0, "min_sat": 50},     # Wanda's right hand -> Wong
    "house": {"out": 6, "light": "warm"},                 # house interior
}
# The bedroom's vibe mode: the RGB follows the vibe lamps, and one or both noodles always light
VIBE = ["pink", "blue"]

# The RGB output (wall lamps + Strange's spell) is always "rgb"

DEFAULT_SCENE = "static"      # the resting look is board/scenes/_base.py's look()

AMBIENT_MINUTES = (3, 30)     # vignettes every 3-30 minutes
SHOWCASE_MINUTES = (15, 45)
CHANNEL_GAIN = {"hex_l": 3, "hex_r": 3}

SPEAKER = False               # the speaker was taken out (Dec 2026): no sounds, no volume controls in HA
