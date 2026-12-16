"""
Colour: lights set to a colour HA asked for (e.g. "bedroom lights to blue"), holding
until HA changes or clears it. Silent. Runs on the "intent" layer.

params:
    rgb       (r, g, b) 0-255 for the RGB output, or None to leave it dark
    level     0-1, the RGB output's brightness
    channels  {"name": 0-1} mono channels to light (e.g. the blue noodle); the rest go dark
    fade      seconds to blend in
"""

from picofx import ease
from picofx.mono import StaticFX

from fxos.stage import OFF

NAME = "Colour"
MODE = "intent"
ICON = "mdi:palette"
PARAMS = {"rgb": None, "level": 1.0, "channels": {}, "fade": 1.0}


def run(stage, params):
    stage.sound.cue(None, fade=1)
    curve = ease(params["fade"], params["fade"])
    channels = {name: StaticFX(level) for name, level in params["channels"].items()
                if name in stage.channels}
    rgb = params["rgb"]
    stage.scene(rgb=StaticFX(params["level"]) if rgb else OFF,
                tint=tuple(rgb) if rgb else (255, 255, 255),
                curve={name: curve for name in channels}, **channels)
    yield from stage.forever()
