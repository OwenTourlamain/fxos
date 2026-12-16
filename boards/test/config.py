# Test board: the simplest possible diorama, for trying out FXOS and OTA on real hardware.
# One cool white LED on output 1, only ever fully on or off. Overrides fxos/defaults.py.

DEVICE_NAME = "test board"

CHANNELS = {
    "led": {"out": 1, "light": "cool", "dimmable": False},
}
RGB_LIGHT = False       # nothing on the RGB output

# Static (the default mode) shows this: the LED on
REST_LOOK = {"led": 1.0}
