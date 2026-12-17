"""
Small, silent moments for the Ambient and Showcase modes: a few seconds each,
and each puts the gauntlet back to its resting look when it's done.
"""

import random

from picofx import ease
from picofx.mono import FlickerFX, PulseFX, StaticFX

from fxos.effects import SequenceFX, delay
from board.scenes import _base


def stone_flare(stage):
    """One stone flares up and the backlight takes on its colour."""
    name = random.choice(_base.STONES)
    stage.set(rgb=StaticFX(0.6), tint=_base.COLOURS[name], curve={name: ease(0.8, 1.5)},
              **{name: StaticFX(1.0)})
    yield from stage.wait(random.uniform(3, 6))
    _base.restore(stage, (name,), rgb=True)
    yield from stage.wait(1.5)


def heartbeat(stage):
    """A stone beats twice, as if something stirred inside it."""
    name = random.choice(_base.STONES)
    beat = [(1.0, 0.12), (0.3, 0.15), (1.0, 0.12), (0.3, 0.9)]
    stage.set(curve={name: ease(0.08, 0.25)}, **{name: SequenceFX(beat * 2, then=StaticFX(_base.STONE))})
    yield from stage.wait(3)
    _base.restore(stage, (name,))


def ripple(stage):
    """A shimmer passes across the stones, one after another."""
    order = list(_base.ACROSS)
    if random.random() < 0.5:
        order.reverse()
    effects = {name: delay(i * 0.25, SequenceFX([(1.0, 0.3), (0.2, 0.3)], then=StaticFX(_base.STONE)))
               for i, name in enumerate(order)}
    stage.set(curve={name: ease(0.2, 0.3) for name in order}, **effects)
    yield from stage.wait(3)
    _base.restore(stage, order)


def unrest(stage):
    """All the stones flicker uneasily for a few seconds."""
    stage.set(curve={name: ease(0.1, 0.3) for name in _base.STONES},
              **{name: FlickerFX(dimness=0.5, bright_min=0.1, bright_max=0.4, dim_min=0.03, dim_max=0.08)
                 for name in _base.STONES})
    yield from stage.wait(random.uniform(3, 5))
    _base.restore(stage, _base.STONES)


def breath(stage):
    """The backlight breathes slowly, once or twice."""
    stage.set(rgb=PulseFX(speed=0.25, phase=0.75))
    yield from stage.wait(4 * random.randrange(1, 3))
    _base.restore(stage, rgb=True)


ALL = (("stone flare", stone_flare), ("heartbeat", heartbeat), ("ripple", ripple),
       ("unrest", unrest), ("breath", breath))


def any_one(stage):
    name, vignette = random.choice(ALL)
    print("vignette:", name)
    yield from vignette(stage)
