"""Wanda gathers chaos magic: her hands smoulder, then blaze red, the Sanctum bleeds red, and Iron Man fires back."""

from picofx import ease, fade
from picofx.mono import FlickerFX, PulseFX, StaticFX

from fxos.effects import BrownoutFX, RampFX, SequenceFX, SpellFX
from fxos.stage import OFF
from board.scenes import _base
from board.scenes._base import RepulsorFX

NAME = "Wanda's Hex"
MODE = "once"
AUTO = True                    # Showcase may play this on its own
ICON = "mdi:hand-wave"

HEX_RED = (255, 0, 20)


def run(stage):
    stage.sound.cue("elec_arc_buzz.wav", level=0.15, fade=1.5)
    # 1. Gathering: the hands smoulder, the house sinks away from her, Iron Man starts to charge
    stage.scene(hex_l=FlickerFX(**_base.WANDA_FLICKER), hex_r=FlickerFX(**_base.WANDA_FLICKER),
                house=StaticFX(_base.HOUSE * 0.4), blast=RampFX(5, end=0.2),
                rgb=RampFX(4, then=PulseFX(speed=1.2), end=0.6), tint=HEX_RED,
                curve={"hex_l": _base.WANDA_SMOOTH, "hex_r": _base.WANDA_SMOOTH,
                       "house": ease(2.0, 1.0), "blast": None},
                level={"hex_l": 0.15, "hex_r": 0.15})

    def gather(t, s):
        stage.set(level={"hex_l": 0.15 + 0.85 * t, "hex_r": 0.15 + 0.85 * t})
        stage.sound.level(0.15 + 0.6 * t)

    yield from stage.wait(5, during=gather)

    # 2. The hex: hands blaze, the wall lamps flare red, the house browns out on every pulse,
    #    and Iron Man fires repulsor blasts at her
    spell = SpellFX(charge=0.4, burn=0.5, rest=0.2, rest_max=0.6,
                    ember=(60, 0, 4), gold=(255, 20, 30), flash=(255, 90, 90), fire=(200, 0, 10))
    stage.set(hex_l=StaticFX(1.0), hex_r=StaticFX(1.0), rgb=spell,
              house=BrownoutFX(spell, base=_base.HOUSE * 0.4, dip=0.1, sag=0.0),
              blast=RepulsorFX(charge=0.3, fire=0.25, decay=0.4, rest=0.4, rest_max=1.0),
              pink=SequenceFX([(0.6, 0.1), (0.0, 0.2)] * 6, then=OFF),
              blue=SequenceFX([(0.0, 0.15), (0.6, 0.1), (0.0, 0.15)] * 5, then=OFF),
              curve={"hex_l": None, "hex_r": None, "house": None, "blast": None, "pink": None, "blue": None},
              level={"pink": 1.0, "blue": 1.0})
    stage.sound.level(1.0, fade=0.3)
    yield from stage.wait(4)

    # 3. Spent: everything but her hands goes dark, then the hands die away too
    stage.set(rgb=OFF, house=OFF, blast=OFF, pink=OFF, blue=OFF,
              curve={"house": fade(0.8), "blast": fade(0.4), "pink": fade(0.5), "blue": fade(0.5)})
    stage.sound.cue(None, fade=2.5)
    yield from stage.wait(1.0)
    stage.set(hex_l=OFF, hex_r=OFF, curve={"hex_l": fade(2.5), "hex_r": fade(2.5)})
    yield from stage.wait(3)
