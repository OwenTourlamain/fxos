"""Wong opens a sling-ring portal: golden sparks whirl up, the portal holds, then snaps shut."""

from picofx import ease, fade
from picofx.mono import FlickerFX, RandomFX, StaticFX

from fxos.effects import ColourCycleFX, RampFX, SequenceFX
from fxos.stage import OFF
from board.scenes import _base

NAME = "Sling Ring Portal"
MODE = "once"
AUTO = True                    # Showcase may play this on its own
ICON = "mdi:circle-double"

SPARKS = [(255, 140, 0), (255, 90, 0), (255, 190, 40), (255, 60, 0)]


def run(stage):
    stage.sound.cue("scifi_teleporter.wav", level=0.2, fade=1.5)
    sparks = ColourCycleFX(RandomFX(interval=0.04, brightness_min=0.3), colours=SPARKS, order="random",
                           interval=0.05, interval_max=0.15)
    # The house dims so the portal's glow carries; the street lamp flickers in its draught
    stage.scene(rgb=sparks, house=StaticFX(_base.HOUSE * 0.35), street=FlickerFX(dimness=0.3),
                hex_r=RampFX(3, end=0.5),          # Wanda's right hand points at Wong: it catches the light
                curve={"house": ease(1.5, 1.0), "street": ease(1.0, 1.0), "hex_r": None},
                level={"street": _base.STREET})

    def open_up(t, s):
        stage.sound.level(0.2 + 0.6 * t)

    yield from stage.wait(3, during=open_up)

    # The portal holds: a steady, crackling ring
    stage.set(rgb=ColourCycleFX(FlickerFX(dimness=0.3), colours=SPARKS, order="random", interval=0.2))
    yield from stage.wait(5)

    # Snap shut: one bright flash, then gone
    stage.set(rgb=SequenceFX([(1.0, 0.15)], then=OFF), tint=(255, 220, 160),
              hex_r=OFF, curve={"hex_r": fade(0.3)})
    stage.sound.cut()
    yield from stage.wait(0.4)
    stage.set(rgb=OFF)
    _base.restore(stage, ("house", "street"))
    yield from stage.wait(1.5)
