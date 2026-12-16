"""
Showcase: everything Ambient does, plus now and then (SHOWCASE_MINUTES) one of the
once scenes marked AUTO = True plays on its own - silently. Sound only ever comes
from scenes you trigger yourself.
"""

import random

from fxos import rest
from fxos.config import settings
from fxos.stage import RandomTimer

NAME = "Showcase"
MODE = "loop"
ICON = "mdi:theater"


def run(stage):
    stage.sound.cue(None, fade=2)
    rest.look(stage)
    small = RandomTimer(*settings["AMBIENT_MINUTES"])
    big = RandomTimer(*settings["SHOWCASE_MINUTES"])
    while True:
        yield
        if big.due():
            choices = stage.auto_scenes()
            if choices:
                yield from stage.play(random.choice(choices))
                rest.look(stage)           # fade back to rest afterwards
            big.reset()
            small.reset()                  # no flicker straight after a big scene
        elif small.due():
            yield from rest.vignette(stage)
            small.reset()
