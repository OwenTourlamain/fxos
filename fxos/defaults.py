# Every setting fxos knows about, with its default.
# Don't edit per board: override in config/secrets.py (house-wide, local) or board/config.py (this diorama, OTA'd).

# ---- Network (usually config/secrets.py) ----------------------------------
WIFI_SSID = ""
WIFI_PASSWORD = ""

# MQTT broker Home Assistant uses (the Mosquitto add-on). Use an IP: .local names don't resolve.
# Leave MQTT_HOST empty to run without HA.
MQTT_HOST = ""
MQTT_USER = ""
MQTT_PASSWORD = ""

# Where OTA updates come from (read by the boot loader, fxboot)
OTA_URL = ""
OTA_KEY = ""
OTA_TOKEN = ""
OTA_CHANNEL = ""

# Time zone, for anything that shows or schedules by time, such as "uk"
TIME_ZONE = "uk"

# ---- This diorama (usually board/config.py) ---------------------------------
# Which board this is, 1-63 (set in config/device.py, which never changes with updates;
# boards.json in the repo maps it to a boards/<name> folder)
BOARD_ID = 0

# How this board appears in Home Assistant
DEVICE_NAME = "tinyfx"

# Names for the outputs, as scenes use them: {"name": output number 1-6}, or
# {"name": {"out": 1-6, "light": kind, ...}} to say what the light is, for colour commands:
# kind is "warm", "cool", "white", "fixed" (with "hue": 0-360) or "effect" (scenes only).
# Add "dimmable": False for a light that's only ever fully on or off (its output snaps to on at
# half level and up). If no light can dim and RGB_LIGHT is False, HA gets a plain on/off light
CHANNELS = {"out1": 1, "out2": 2, "out3": 3, "out4": 4, "out5": 5, "out6": 6}

# Does the RGB output take part in colour commands from HA?
RGB_LIGHT = True

# Fixed-colour lights for HA's "Vibe" effect, e.g. ["pink", "blue"]: with it, the RGB takes
# HA's colour and the palette light nearest that colour always comes on (both, if the colour
# is between them). Empty: no Vibe effect
VIBE = []

# Boost channels whose parts look dimmer than the rest: {"name": gain}. A scene's level for
# that channel is multiplied by the gain (capped at full), so dim moments become brighter
# while full-brightness moments are unchanged
CHANNEL_GAIN = {}

# The loop scene the diorama rests in (a scene key: a file in fxos/scenes or board/scenes, without .py)
DEFAULT_SCENE = "static"

# The resting look the standard Static / Ambient / Showcase modes use, {"name": level 0-1}.
# A board can instead give board/scenes/_base.py a look(stage) function for a fancier one.
REST_LOOK = {}

# What tapping Boot does: "toggle" switches the display on/off,
# or give a scene name to play it
BOOT_BUTTON = "toggle"

# Does this board have a speaker? False: no sound is played and HA gets no volume controls
SPEAKER = True

# Where the WAV files are, with a trailing slash ("" for the root). A board's sounds/ folder
# lands in /board/sounds/
SOUND_DIR = "board/sounds/"

# Master volume at start-up, 0.0-1.0. HA's Volume changes it, and HA keeps the last value it
# set, so it comes back after a restart
VOLUME = 1.0

# How loud the scenes Showcase plays on its own are, as a share of the master volume, 0.0-1.0
# (0 = silent, as before). HA's Showcase volume changes it
SHOWCASE_VOLUME = 0.5

# Ambient and showcase modes: random gaps between events, as (min, max) minutes
AMBIENT_MINUTES = (15, 60)      # little flickers and blinks
SHOWCASE_MINUTES = (30, 90)     # full scenes, at SHOWCASE_VOLUME

# ---- Runtime ----------------------------------------------------------------
# Frames a second for scene logic and sound fades (the lights themselves update at 100)
FPS = 25

# Reset the board if the main loop ever stalls for 8 s. Turn off while developing in
# Thonny: once on, stopping the program resets the board a few seconds later
WATCHDOG = True

# Seconds the runtime must run cleanly before a fresh update is kept (see fxboot)
HEALTHY_AFTER = 60
