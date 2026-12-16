"""Ambient: the resting look, plus a small silent moment every so often (AMBIENT_MINUTES)."""

from fxos import rest
from fxos.config import settings
from fxos.stage import RandomTimer

NAME = "Ambient"
MODE = "loop"
ICON = "mdi:candle"


def run(stage):
    stage.sound.cue(None, fade=2)
    rest.look(stage)
    timer = RandomTimer(*settings["AMBIENT_MINUTES"])
    while True:
        yield
        if timer.due():
            yield from rest.vignette(stage)
            timer.reset()
