"""The snap: the stones charge one by one, the gauntlet blazes, a flash - and everything turns to dust."""

from picofx import fade
from picofx.mono import FlickerFX, StaticFX

from fxos.effects import ColourCycleFX, SequenceFX
from fxos.stage import OFF
from board.scenes import _base

NAME = "Snap"
MODE = "once"
AUTO = True                    # Showcase may play this on its own
ICON = "mdi:hand-back-right"


def run(stage):
    # Everything dims, then the stones wake one at a time, the backlight following each
    stage.scene(rgb=StaticFX(0.15), tint=_base.GOLD, curve=stage.all(fade(1.0)))
    yield from stage.wait(1.5)
    for name in _base.STONES:
        stage.set(rgb=StaticFX(0.7), tint=_base.COLOURS[name], curve={name: fade(0.4)},
                  **{name: StaticFX(1.0)})
        yield from stage.wait(0.9)

    # The power runs through the whole gauntlet
    surge = FlickerFX(dimness=0.4, bright_min=0.05, bright_max=0.15, dim_min=0.02, dim_max=0.05)
    stage.set(rgb=ColourCycleFX(StaticFX(1.0), colours=list(_base.COLOURS.values()), order="random",
                                interval=0.08, interval_max=0.2),
              curve=stage.all(None), **stage.all(surge))
    yield from stage.wait(3)

    # Snap
    flash = SequenceFX([(1.0, 0.25)], then=OFF)
    stage.set(rgb=SequenceFX([(1.0, 0.25), (0.5, 0.15)], then=OFF), tint=(255, 255, 255), **stage.all(flash))
    yield from stage.wait(0.5)

    # Dust: the stones die away one by one, then darkness for a moment
    stage.set(rgb=OFF, curve=stage.all(fade(2.5)), **stage.all(StaticFX(0.4)))
    yield from stage.wait(0.5)
    for name in reversed(_base.STONES):
        stage.set(curve={name: fade(1.5)}, **{name: OFF})
        yield from stage.wait(0.4)
    yield from stage.wait(3)
    # Ending here hands back to the mode, which fades the gauntlet back up
