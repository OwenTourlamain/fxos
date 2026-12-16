"""Static: the board's resting look, nothing else, nothing happens."""

from fxos import rest

NAME = "Static"
MODE = "loop"
ICON = "mdi:lightbulb-on-outline"


def run(stage):
    stage.sound.cue(None, fade=2)
    rest.look(stage)
    yield from stage.forever()
