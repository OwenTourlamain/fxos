"""
The Sanctum's resting look, shared by the Static, Ambient and Showcase modes.
(Files starting with _ aren't scenes; the manager skips them.)
"""

from picofx import ease
from picofx.mono import StaticFX

from fxos.stage import DEFAULT_CURVE, OFF

HOUSE = 0.9
STREET = 0.8

# Wanda's smouldering hands: deep, short dips with only light smoothing, so the flicker reads
WANDA_FLICKER = dict(dimness=0.9, bright_min=0.2, bright_max=0.8, dim_min=0.04, dim_max=0.08)
WANDA_SMOOTH = ease(0.1, 0.1)

# channel: (makes its resting effect, its curve)
BASE = {
    "house": (lambda: StaticFX(HOUSE), ease(1.5, 1.0)),
    "street": (lambda: StaticFX(STREET), ease(1.0, 1.0)),
}


def look(stage):
    """Set the whole resting look: house and street lamp on, everything else off."""
    stage.scene(**{name: make() for name, (make, _) in BASE.items()},
                curve={name: curve for name, (_, curve) in BASE.items()})


def restore(stage, names=(), rgb=False):
    """Put just these channels back to how they rest (and the RGB too, if rgb=True)."""
    effects, curves, levels = {}, {}, {}
    for name in names:
        make, curve = BASE.get(name, (lambda: OFF, DEFAULT_CURVE))
        effects[name] = make()
        curves[name] = curve
        levels[name] = 1.0
    stage.set(rgb=OFF if rgb else None, curve=curves, level=levels, **effects)
