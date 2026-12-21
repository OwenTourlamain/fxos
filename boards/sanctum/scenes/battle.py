"""Every fight simmering away at once - a livelier mode to rest in."""

from picofx import ease
from picofx.mono import BlinkFX

from fxos.effects import BrownoutFX, SpellFX, Tug, TugSideFX
from board.scenes._base import RepulsorFX

NAME = "Battle"
MODE = "loop"
ICON = "mdi:sword-cross"


def run(stage):
    tug = Tug(speed=0.4, strength=0.6)
    spell = SpellFX(charge=1.5, burn=0.8, rest=2.0, rest_max=5.0)    # Strange fires every few seconds
    stage.sound.cue("elec_tesla_coil.wav", level=0.3, fade=2)
    stage.scene(
        blast=RepulsorFX(rest=3.0, rest_max=8.0),                           # Iron Man takes shots at Wanda
        house=BrownoutFX(spell, base=0.85, duck=0.4, dip=0.6, sag=0.0),    # steps back while Strange casts
        pink=TugSideFX(tug, +1, floor=0.15, lead=True), blue=TugSideFX(tug, -1, floor=0.15),
        hex_l=BlinkFX(speed=0.4, duty=0.35), hex_r=BlinkFX(speed=0.4, duty=0.35, phase=0.5),
        rgb=spell,
        curve={"house": None, "blast": None, "pink": ease(0.1, 0.3), "blue": ease(0.1, 0.3),
               "hex_l": ease(0.1, 0.6), "hex_r": ease(0.1, 0.6)},
        level={"hex_l": 0.6, "hex_r": 0.6})

    def follow(t, s):
        tug.bias = 0.3 if (s % 20) < 10 else -0.3                     # the upper hand changes every 10s
        stage.sound.level(0.6 if spell.stage in ("fire", "burn") else 0.3, fade=0.3)

    while True:
        yield from stage.wait(20, during=follow)
