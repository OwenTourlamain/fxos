"""
fxos.catalog - finds the scenes on this board.

Scenes come from two places, standard first:
    /fxos/scenes/<key>.py     standard scenes, the same on every board
    /board/scenes/<key>.py    this board's own scenes; same key = replaces the standard one
Files starting with _ are helpers, not scenes.

A scene module has:
    NAME = "Strange's Volley"   # optional, shown in HA (defaults to the key, title-cased)
    MODE = "once"               # "loop" (a mode to rest in), "once" (plays, then hands back)
                                # or "intent" (driven by HA commands, e.g. a solid colour; never listed as a mode)
    ICON = "mdi:auto-fix"       # optional
    AUTO = True                 # optional, once scenes only: loop scenes may play it, silently
    PARAMS = {...}              # optional: run() then takes (stage, params), params merged over these defaults
    def run(stage[, params]):   # a generator: each yield is one frame
"""

import os
import sys

MODES = ("loop", "once", "intent")
SOURCES = (("fxos/scenes", "fxos.scenes"), ("board/scenes", "board.scenes"))


def title_case(key):
    """strange_volley -> Strange Volley (MicroPython's str has no .title())."""
    return " ".join(word[:1].upper() + word[1:] for word in key.split("_"))


class Scene:
    def __init__(self, key, module, source="board"):
        self.key = key
        self.source = source                       # "fxos" or "board"
        self.name = getattr(module, "NAME", None) or title_case(key)
        self.mode = getattr(module, "MODE", "once")
        self.icon = getattr(module, "ICON", None)
        self.auto = getattr(module, "AUTO", False)
        self.defaults = getattr(module, "PARAMS", None)
        self.__run = module.run
        if self.mode not in MODES:
            raise ValueError("MODE must be one of {}, not {!r}".format(MODES, self.mode))

    def start(self, stage, params=None):
        """A fresh generator for this scene."""
        if self.defaults is None:
            return self.__run(stage)
        merged = dict(self.defaults)
        if params:
            merged.update(params)
        return self.__run(stage, merged)

    def __repr__(self):
        return "<Scene {} ({}, {})>".format(self.key, self.mode, self.source)


def _import(package, key):
    name = package + "." + key
    if name in sys.modules:                         # a reload after OTA starts from scratch
        del sys.modules[name]
    __import__(name)
    return sys.modules[name]


def load(sources=SOURCES, log=print):
    """{key: Scene}. One broken scene is logged and skipped; it never stops the board."""
    scenes = {}
    errors = {}
    for folder, package in sources:
        try:
            files = sorted(os.listdir(folder))
        except OSError:
            continue
        source = package.split(".")[0]
        for file in files:
            if not file.endswith(".py") or file.startswith("_"):
                continue
            key = file[:-3]
            try:
                scene = Scene(key, _import(package, key), source)
            except Exception as e:
                log("scenes: couldn't load {}/{}: {!r}".format(folder, file, e))
                errors[key] = repr(e)
                continue
            if key in scenes:
                log("scenes: {} replaces the standard {}".format(folder + "/" + file, key))
            scenes[key] = scene
    log("scenes: " + ", ".join("{}({})".format(k, s.mode[0]) for k, s in sorted(scenes.items())))
    return scenes, errors
