"""The Sanctum's mains give out: the house fights, fails, and only the magic glows in the dark until it stutters back."""

from picofx import ease, fade
from picofx.mono import FlickerFX, PulseFX

from fxos.effects import SequenceFX
from fxos.stage import OFF
from board.scenes import _base

NAME = "Power Cut"
MODE = "once"
AUTO = True                    # Showcase may play this on its own
ICON = "mdi:flash-off"


def run(stage):
    stage.sound.cue("elec_sparks.wav", level=0.6, fade=0.2)
    # 1. The house lights fight it, then fail
    stage.scene(house=SequenceFX([(1.0, 0.3), (0.2, 0.08), (0.9, 0.2), (0.1, 0.1), (0.7, 0.4), (0.0, 0.1)],
                                 then=OFF),
                curve={"house": None}, level={"house": _base.HOUSE})
    yield from stage.wait(1.4)
    stage.sound.cut()

    # 2. Darkness: only the noodles, Wanda's hands and Iron Man's repulsor glow faintly
    stage.set(pink=PulseFX(speed=0.25), blue=PulseFX(speed=0.25, phase=0.5),
              hex_l=FlickerFX(**_base.WANDA_FLICKER), hex_r=FlickerFX(**_base.WANDA_FLICKER),
              blast=FlickerFX(dimness=0.3),
              curve={"pink": ease(2.0), "blue": ease(2.0), "hex_l": ease(2.0), "hex_r": ease(2.0),
                     "blast": ease(3.0)},
              level={"pink": 0.15, "blue": 0.15, "hex_l": 0.1, "hex_r": 0.1, "blast": 0.1})
    yield from stage.wait(6)

    # 3. The power stutters back
    stage.sound.cue("elec_sparks.wav", level=0.3, fade=0.1)
    stage.set(house=SequenceFX([(0.0, 0.5), (0.6, 0.1), (0.0, 0.3), (1.0, 0.1), (0.0, 0.2), (1.0, 0.1)],
                               then=FlickerFX(dimness=0.1)),
              pink=OFF, blue=OFF, hex_l=OFF, hex_r=OFF, blast=OFF,
              curve={"pink": fade(1.0), "blue": fade(1.0), "hex_l": fade(1.0), "hex_r": fade(1.0),
                     "blast": fade(0.6)})
    yield from stage.wait(2.0)
    stage.sound.cue(None, fade=1.0)
    _base.restore(stage, ("house",))
    yield from stage.wait(1.5)
