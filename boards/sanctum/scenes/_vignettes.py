"""
Small, silent moments for the Ambient and Showcase modes: a few seconds each,
and each puts its channels back to the resting look when it's done.
"""

import random

from picofx import ease
from picofx.mono import FlickerFX, PulseFX, RandomFX, StaticFX

from fxos.effects import RampFX, SequenceFX, delay
from board.scenes import _base


def lamp_stutter(stage):
    """The street lamp's old bulb gives out for a moment."""
    steps = [(0.0, 0.12), (_base.STREET, 0.2), (0.0, 0.08), (_base.STREET * 0.5, 0.1), (0.0, 0.4)]
    stage.set(street=SequenceFX(steps, then=StaticFX(_base.STREET)), curve={"street": None})
    yield from stage.wait(2)
    _base.restore(stage, ("street",))


def power_blip(stage):
    """A wobble on the mains: house and street lamp dip together, two or three times."""
    steps = []
    for _ in range(random.randrange(2, 4)):
        steps += [(0.15, random.uniform(0.05, 0.12)), (1.0, random.uniform(0.1, 0.3))]
    stage.set(house=SequenceFX(steps, then=StaticFX(1.0)), street=SequenceFX(steps, then=StaticFX(1.0)),
              curve={"house": None, "street": None},
              level={"house": _base.HOUSE, "street": _base.STREET})
    yield from stage.wait(2)
    _base.restore(stage, ("house", "street"))


def stray_pink(stage):
    """A faint flicker runs along Zombie Strange's line."""
    stage.set(pink=RampFX(1.5, then=FlickerFX(dimness=0.6)), level={"pink": 0.25},
              curve={"pink": ease(0.3, 1.2)})
    yield from stage.wait(random.uniform(4, 8))
    _base.restore(stage, ("pink",))


def blue_shimmer(stage):
    """Dark Strange's spiral shimmers faintly."""
    stage.set(blue=RandomFX(interval=0.15, brightness_min=0.2), level={"blue": 0.3},
              curve={"blue": ease(0.3, 1.2)})
    yield from stage.wait(random.uniform(4, 8))
    _base.restore(stage, ("blue",))


def wanda_smoulders(stage):
    """Wanda's hands glow and flicker, one then the other."""
    def hand():
        return RampFX(0.8, then=FlickerFX(**_base.WANDA_FLICKER))    # eases in, then flickers
    stage.set(hex_l=hand(), hex_r=delay(1.0, hand()),
              level={"hex_l": 0.2, "hex_r": 0.2},
              curve={"hex_l": _base.WANDA_SMOOTH, "hex_r": _base.WANDA_SMOOTH})
    yield from stage.wait(random.uniform(5, 9))
    stage.set(curve={"hex_l": ease(0.5, 1.5), "hex_r": ease(0.5, 1.5)})   # gentle fade out
    _base.restore(stage, ("hex_l", "hex_r"))


def ember_glow(stage):
    """A couple of slow, dim gold pulses from Strange's spell and the wall lamps."""
    stage.set(rgb=PulseFX(speed=0.4), tint=(90, 50, 0), level={"house": 0.5})   # house dims so it shows
    yield from stage.wait(5)
    _base.restore(stage, ("house",), rgb=True)


def whispered_tug(stage):
    """The noodles trade faint pulses, as if testing each other."""
    stage.set(pink=PulseFX(speed=0.5), blue=PulseFX(speed=0.5, phase=0.5),
              level={"pink": 0.2, "blue": 0.2},
              curve={"pink": ease(0.2, 0.4), "blue": ease(0.2, 0.4)})
    yield from stage.wait(random.uniform(6, 10))
    _base.restore(stage, ("pink", "blue"))


ALL = (("lamp stutter", lamp_stutter), ("power blip", power_blip), ("stray pink", stray_pink),
       ("blue shimmer", blue_shimmer), ("Wanda smoulders", wanda_smoulders), ("ember glow", ember_glow),
       ("whispered tug", whispered_tug))


def any_one(stage):
    name, vignette = random.choice(ALL)
    print("vignette:", name)
    yield from vignette(stage)
