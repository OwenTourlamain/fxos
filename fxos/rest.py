"""
fxos.rest - a board's resting look and its little moments, for the standard
Static / Ambient / Showcase modes.

    look(stage)                 board/scenes/_base.py's look(stage) if it has one,
                                else REST_LOOK from the settings ({"name": level})
    yield from vignette(stage)  board/scenes/_vignettes.py's any_one(stage) if it has one,
                                else nothing happens
"""

import sys

from picofx import ease
from picofx.mono import StaticFX

from fxos.config import settings

REST_CURVE = ease(1.0, 1.0)


def _board_helper(name, attr):
    module = "board.scenes." + name
    try:
        __import__(module)
    except ImportError:
        return None
    return getattr(sys.modules[module], attr, None)


def look(stage):
    custom = _board_helper("_base", "look")
    if custom is not None:
        return custom(stage)
    rest = settings["REST_LOOK"]
    stage.scene(**{name: StaticFX(level) for name, level in rest.items()},
                curve={name: REST_CURVE for name in rest})


def vignette(stage):
    custom = _board_helper("_vignettes", "any_one")
    if custom is not None:
        yield from custom(stage)
