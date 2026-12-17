"""Zombie Strange and Dark Strange duel along the noodles: the struggle builds until one breaks through."""

import random

from picofx import ease, fade
from picofx.mono import FlashFX, StaticFX

from fxos.effects import BrownoutFX, SequenceFX, SpellFX, Tug, TugSideFX
from fxos.stage import OFF
from board.scenes import _base

NAME = "Noodle Duel"
MODE = "once"
AUTO = True                    # Showcase may play this on its own
ICON = "mdi:vector-line"

PINK = (255, 40, 120)
BLUE = (30, 60, 255)


def run(stage):
    tug = Tug(speed=0.5, strength=0.5)
    spell = SpellFX(charge=0.8, burn=0.5, rest=0.8, rest_max=1.6)
    stage.sound.cue("elec_tesla_coil.wav", level=0.2, fade=1)
    stage.scene(pink=TugSideFX(tug, +1, floor=0.1, lead=True), blue=TugSideFX(tug, -1, floor=0.1),
                house=BrownoutFX(spell, base=_base.HOUSE, duck=0.5, dip=0.5, sag=0.0),
                street=BrownoutFX(spell, base=_base.STREET, dip=0.1, sag=0.4),
                rgb=spell,
                curve={"pink": ease(0.05, 0.2), "blue": ease(0.05, 0.2), "house": None, "street": None})

    def struggle(t, s):
        tug.speed = 0.5 + 2.5 * t
        tug.strength = 0.5 + 0.5 * t
        stage.sound.level(0.2 + 0.8 * t)

    yield from stage.wait(12, during=struggle)

    # One side breaks through: the winner blazes, the loser is snuffed out, the spell flares its colour
    winner, loser, colour = random.choice((("pink", "blue", PINK), ("blue", "pink", BLUE)))
    print("noodle duel:", winner, "wins")
    stage.set(rgb=FlashFX(speed=3, flashes=3, window=0.6), tint=colour,
              curve={winner: None, loser: fade(0.4)},
              **{winner: SequenceFX([(1.0, 1.2)], then=StaticFX(0.6)), loser: OFF})
    stage.sound.cut()
    yield from stage.wait(2.5)
    stage.set(rgb=OFF, curve={winner: fade(2.0)}, **{winner: OFF})
    yield from stage.wait(2)
