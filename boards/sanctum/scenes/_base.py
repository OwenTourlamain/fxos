"""
The Sanctum's resting look, shared by the Static, Ambient and Showcase modes.
(Files starting with _ aren't scenes; the manager skips them.)
"""

import random

from picofx import Updateable, ease
from picofx.mono import StaticFX

from fxos.stage import DEFAULT_CURVE, OFF

HOUSE = 0.9

# Wanda's smouldering hands: deep, short dips with only light smoothing, so the flicker reads
WANDA_FLICKER = dict(dimness=0.9, bright_min=0.2, bright_max=0.8, dim_min=0.04, dim_max=0.08)
WANDA_SMOOTH = ease(0.1, 0.1)

# channel: (makes its resting effect, its curve). Iron Man's blast is an attack, so it rests dark
BASE = {
    "house": (lambda: StaticFX(HOUSE), ease(1.5, 1.0)),
}


class RepulsorFX(Updateable):
    """
    Iron Man's repulsor, for the blast channel: dark, a faint charge glow, a full-power shot
    that dies away, then dark again for rest..rest_max seconds. Loops (once=True: one shot, then dark).
    `shots` counts up on every shot, and `stage` is public, so other effects can react.
    """

    def __init__(self, charge=0.6, fire=0.25, decay=0.5, rest=2.0, rest_max=None, glow=0.25, once=False):
        self.lengths = {"charge": charge, "fire": fire, "decay": decay}
        self.rest, self.rest_max, self.glow, self.once = rest, rest_max, glow, once
        self.shots = 0
        self.stage = "charge"
        self.progress = 0.0
        self.__time = 0
        self.__length = int(charge * 1000)
        self.__shimmer = 1.0

    def __rest(self):
        top = self.rest_max if self.rest_max is not None else self.rest
        return int(random.uniform(self.rest, top) * 1000)

    def tick(self, delta_ms):
        self.__time += delta_ms
        while self.__time >= self.__length and self.stage != "done":
            self.__time -= self.__length
            self.stage = {"rest": "charge", "charge": "fire", "fire": "decay",
                          "decay": "done" if self.once else "rest"}[self.stage]
            if self.stage == "fire":
                self.shots += 1
            self.__length = max(1, self.__rest() if self.stage == "rest" else
                                int(self.lengths.get(self.stage, 0) * 1000))
        self.progress = min(1.0, self.__time / self.__length)
        self.__shimmer = random.uniform(0.85, 1.0)

    def __call__(self):
        if self.stage == "charge":
            return self.glow * self.progress * self.__shimmer
        if self.stage == "fire":
            return self.__shimmer
        if self.stage == "decay":
            return (1 - self.progress) ** 2 * self.__shimmer
        return 0.0


def look(stage):
    """Set the whole resting look: the house lit, everything else dark."""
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
