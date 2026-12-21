"""Iron Man powers up and fires a repulsor blast at Wanda; her hands flare red as she takes it."""

from picofx import ease, fade
from picofx.mono import FlickerFX, StaticFX

from fxos.effects import RampFX, SequenceFX
from fxos.stage import OFF
from board.scenes import _base
from board.scenes._base import RepulsorFX

NAME = "Repulsor Blast"
MODE = "once"
AUTO = True                    # Showcase may play this on its own
ICON = "mdi:hand-front-right"

REPULSOR = (150, 200, 255)     # the wall lamps catch the blast's pale blue


def run(stage):
    stage.sound.cue("elec_arc_buzz.wav", level=0.1, fade=1)
    # 1. Powering up: the repulsor glow builds, the house dims, Wanda's hands stir
    stage.scene(house=StaticFX(_base.HOUSE * 0.5), blast=RampFX(2.5, then=FlickerFX(dimness=0.2), end=0.3),
                hex_l=FlickerFX(**_base.WANDA_FLICKER), hex_r=FlickerFX(**_base.WANDA_FLICKER),
                curve={"house": ease(1.0, 1.0), "blast": None,
                       "hex_l": _base.WANDA_SMOOTH, "hex_r": _base.WANDA_SMOOTH},
                level={"hex_l": 0.1, "hex_r": 0.1})

    def charge(t, s):
        stage.sound.level(0.1 + 0.5 * t)

    yield from stage.wait(2.5, during=charge)

    # 2. Three blasts; each lights the wall lamps blue and makes Wanda's hands flare
    blast = RepulsorFX(charge=0.25, fire=0.3, decay=0.5, rest=0.6, rest_max=1.2)
    flare = SequenceFX([(0.0, 0.25), (1.0, 0.3), (0.4, 0.5)])
    stage.set(blast=blast, rgb=lambda: blast(), tint=REPULSOR,     # the RGB follows it without ticking it twice
              hex_l=flare, hex_r=flare,
              curve={"hex_l": None, "hex_r": None}, level={"hex_l": 1.0, "hex_r": 1.0, "blast": 1.0})
    stage.sound.level(1.0, fade=0.2)
    shots = 0
    def watch(t, s):
        nonlocal shots
        if blast.shots != shots:
            shots = blast.shots
            stage.set(hex_l=SequenceFX([(1.0, 0.3), (0.4, 0.5)], then=FlickerFX(**_base.WANDA_FLICKER)),
                      hex_r=SequenceFX([(1.0, 0.3), (0.4, 0.5)], then=FlickerFX(**_base.WANDA_FLICKER)))

    yield from stage.wait(4.0, during=watch)      # about three blasts

    # 3. Smoke clears
    stage.sound.cue(None, fade=1.5)
    stage.set(blast=OFF, rgb=OFF, hex_l=OFF, hex_r=OFF,
              curve={"blast": fade(0.5), "hex_l": fade(1.5), "hex_r": fade(1.5)})
    _base.restore(stage, ("house",))
    yield from stage.wait(1.5)
