"""All six stones alive at once, each pulsing in its own time, the backlight drifting through their colours."""

from picofx import ease
from picofx.mono import PulseFX, StaticFX

from fxos.effects import ColourCycleFX
from board.scenes import _base

NAME = "Infinity"
MODE = "loop"
ICON = "mdi:infinity"


def run(stage):
    speeds = (0.13, 0.17, 0.11, 0.19, 0.15, 0.12)          # out of step, so it never repeats exactly
    stones = {name: PulseFX(speed=speed, phase=i / 6) for i, (name, speed) in enumerate(zip(_base.STONES, speeds))}
    glow = ColourCycleFX(StaticFX(0.5), colours=list(_base.COLOURS.values()), interval=6)
    stage.scene(rgb=glow, curve={name: ease(0.5, 0.5) for name in _base.STONES},
                level={name: 0.85 for name in _base.STONES}, **stones)
    yield from stage.forever()
