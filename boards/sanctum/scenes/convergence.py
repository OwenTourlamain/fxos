"""Every fight at full tilt, a shockwave, then darkness - before the Sanctum comes back."""

from picofx import fade
from picofx.mono import FlashFX

from fxos.effects import BrownoutFX, SequenceFX, SpellFX, Tug, TugSideFX
from fxos.stage import OFF
from board.scenes._base import RepulsorFX

NAME = "Convergence"
MODE = "once"
AUTO = True                    # Showcase may play this on its own, silently
ICON = "mdi:atom-variant"


def run(stage):
    tug = Tug(speed=1.5, strength=1.0)
    spell = SpellFX(charge=0.5, burn=0.4, rest=0.2, rest_max=0.5)
    stage.sound.cue("scifi_teleporter.wav", level=0.3, fade=0.5)
    stage.scene(pink=TugSideFX(tug, +1, lead=True), blue=TugSideFX(tug, -1),
                hex_l=FlashFX(speed=2, flashes=2, window=0.4),
                hex_r=FlashFX(speed=2, flashes=2, window=0.4, phase=0.5),
                rgb=spell,
                house=BrownoutFX(spell, base=0.9, duck=0.4, dip=0.5, sag=0.0),
                blast=RepulsorFX(charge=0.3, fire=0.2, decay=0.3, rest=0.3, rest_max=1.0),
                curve=stage.all(None))

    def build(t, s):
        tug.speed = 1.5 + 2 * t
        stage.sound.level(0.3 + 0.7 * t)

    yield from stage.wait(9, during=build)

    # Shockwave: everything flashes, the sound cuts, the embers fade to black
    flash = SequenceFX([(1.0, 0.3)], then=OFF)
    stage.set(rgb=SequenceFX([(1.0, 0.3), (0.4, 0.15)], then=OFF), tint=(255, 255, 255), **stage.all(flash))
    stage.sound.cut()
    yield from stage.wait(0.5)

    stage.set(rgb=OFF, curve=stage.all(fade(1.5)), **stage.all(OFF))
    yield from stage.wait(3)
    # Ending here hands back to the mode, which fades the Sanctum back up
