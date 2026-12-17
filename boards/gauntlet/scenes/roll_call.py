"""Each stone takes its turn in the spotlight, the backlight in its colour, while the others wait dimly."""

from picofx import ease
from picofx.mono import StaticFX

from board.scenes import _base

NAME = "Roll Call"
MODE = "once"
AUTO = True                    # Showcase may play this on its own
ICON = "mdi:diamond-stone"

DIM = 0.12


def run(stage):
    stage.scene(rgb=StaticFX(0.1), tint=_base.GOLD,
                curve={name: ease(0.6, 0.6) for name in _base.STONES},
                **{name: StaticFX(DIM) for name in _base.STONES})
    yield from stage.wait(1.5)
    for name in _base.STONES:
        stage.set(rgb=StaticFX(0.8), tint=_base.COLOURS[name], **{name: StaticFX(1.0)})
        yield from stage.wait(2.5)
        stage.set(**{name: StaticFX(DIM)})
    yield from stage.wait(1)
