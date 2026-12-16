"""Strange looses a volley at the monster: every shot browns out the house and the street lamp."""

from picofx.mono import FlickerFX, PulseFX

from fxos.effects import BrownoutFX, SpellFX
from board.scenes import _base

NAME = "Strange's Volley"
MODE = "once"
AUTO = True                    # Showcase may play this on its own, silently
ICON = "mdi:auto-fix"


def run(stage):
    spell = SpellFX(charge=1.2, burn=0.7, rest=0.6, rest_max=1.4)
    stage.sound.cue("elec_sparks.wav", level=0.2)
    stage.scene(rgb=spell,
                # The house steps back while Strange fights, so his spell stands out...
                house=BrownoutFX(spell, base=0.9, duck=0.35, dip=0.6, sag=0.0, release=2.0),
                # ...and the street lamp, on the same mains, shows the brownouts
                street=BrownoutFX(spell, base=0.8, dip=0.0, sag=0.5, recover=1.0),
                hex_l=FlickerFX(**_base.WANDA_FLICKER), hex_r=FlickerFX(**_base.WANDA_FLICKER),
                pink=PulseFX(speed=0.3), blue=PulseFX(speed=0.3, phase=0.5),
                curve={"house": None, "street": None,
                       "hex_l": _base.WANDA_SMOOTH, "hex_r": _base.WANDA_SMOOTH},
                level={"hex_l": 0.1, "hex_r": 0.1, "pink": 0.15, "blue": 0.15})

    def follow(t, s):
        if spell.stage == "charge":
            stage.sound.level(0.2 + 0.5 * spell.progress)
        elif spell.stage == "fire":
            stage.sound.level(1.0)
        elif spell.stage == "burn":
            stage.sound.level(0.2 + 0.8 * (1 - spell.progress))
        else:
            stage.sound.level(0.2, fade=0.3)

    yield from stage.wait(14, during=follow)
