"""
The gauntlet's resting look, shared by the Static, Ambient and Showcase modes, and the
stones' colours for scenes that tint the backlight to match a stone.
(Files starting with _ aren't scenes; the runtime skips them.)
"""

from picofx import ease
from picofx.mono import StaticFX

STONE = 0.7                   # each stone's resting glow
GLOW = 0.35                   # the backlight's resting level
GOLD = (255, 140, 20)         # the backlight at rest: the gauntlet's gold

# Backlight colour for each stone, in the order the stones were gathered in the film
COLOURS = {
    "power": (150, 0, 255),
    "space": (0, 60, 255),
    "reality": (255, 0, 0),
    "soul": (255, 70, 0),
    "time": (0, 255, 20),
    "mind": (255, 190, 0),
}
STONES = tuple(COLOURS)

# Where they sit, from the thumb across the knuckles to the back of the hand
ACROSS = ("time", "power", "space", "reality", "soul", "mind")

REST_CURVE = ease(1.0, 1.0)


def look(stage):
    """All six stones glowing, the gauntlet lit gold from behind."""
    stage.scene(rgb=StaticFX(GLOW), tint=GOLD,
                curve={name: REST_CURVE for name in STONES},
                **{name: StaticFX(STONE) for name in STONES})


def restore(stage, names=(), rgb=False):
    """Put just these stones back to their resting glow (and the backlight too, if rgb=True)."""
    stage.set(rgb=StaticFX(GLOW) if rgb else None, tint=GOLD if rgb else None,
              curve={name: REST_CURVE for name in names},
              level={name: 1.0 for name in names},
              **{name: StaticFX(STONE) for name in names})
