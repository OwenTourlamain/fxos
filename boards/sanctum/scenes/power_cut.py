"""The Sanctum's mains give out: the lights fight, fail, and only the magic glows in the dark until they stutter back."""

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
    # 1. The lights fight it, then fail one after the other
    stage.scene(house=SequenceFX([(1.0, 0.3), (0.2, 0.08), (0.9, 0.2), (0.1, 0.1), (0.7, 0.4), (0.0, 0.1)],
                                 then=OFF),
                street=SequenceFX([(1.0, 0.5), (0.0, 0.1), (0.8, 0.15), (0.0, 0.05), (0.6, 0.3), (0.0, 0.1)],
                                  then=OFF),
                curve={"house": None, "street": None},
                level={"house": _base.HOUSE, "street": _base.STREET})
    yield from stage.wait(1.4)
    stage.sound.cut()

    # 2. Darkness: only the noodles and Wanda's hands glow faintly
    stage.set(pink=PulseFX(speed=0.25), blue=PulseFX(speed=0.25, phase=0.5),
              hex_l=FlickerFX(**_base.WANDA_FLICKER), hex_r=FlickerFX(**_base.WANDA_FLICKER),
              curve={"pink": ease(2.0), "blue": ease(2.0), "hex_l": ease(2.0), "hex_r": ease(2.0)},
              level={"pink": 0.15, "blue": 0.15, "hex_l": 0.1, "hex_r": 0.1})
    yield from stage.wait(6)

    # 3. The power stutters back: street lamp first, then the house
    stage.sound.cue("elec_sparks.wav", level=0.3, fade=0.1)
    stage.set(street=SequenceFX([(0.0, 0.3), (1.0, 0.1), (0.0, 0.4), (0.6, 0.1), (0.0, 0.2), (1.0, 0.1)],
                                then=FlickerFX(dimness=0.2)),
              house=SequenceFX([(0.0, 1.2), (0.6, 0.1), (0.0, 0.3), (1.0, 0.1)], then=FlickerFX(dimness=0.1)),
              pink=OFF, blue=OFF, hex_l=OFF, hex_r=OFF,
              curve={"pink": fade(1.0), "blue": fade(1.0), "hex_l": fade(1.0), "hex_r": fade(1.0)})
    yield from stage.wait(2.0)
    stage.sound.cue(None, fade=1.0)
    _base.restore(stage, ("house", "street"))
    yield from stage.wait(1.5)
