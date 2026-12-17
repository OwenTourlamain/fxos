"""
fxos.runtime - decides which scene plays, and plays it. The same on every board.

What plays is decided by layers, highest priority first:

    once     a one-off scene (MODE "once"): plays to its end, then the layer clears
    intent   a scene HA drives with parameters, e.g. "solid blue" (MODE "intent" or "loop")
    mode     the loop scene the diorama rests in (MODE "loop"); never empty while there is one

    request(layer, key, params)   put a scene on a layer (replaces what was there)
    clear(layer)                  empty a layer ("mode" can't be cleared: use power)
    power(False)                  dark and silent; clears once + intent. A once or intent
                                  requested while off still plays, then it goes dark again.

Whenever the top non-empty layer changes, its scene starts from the beginning. A layer
below that changes waits its turn (e.g. a new mode chosen during a once scene starts
when the once scene ends).

Crashes: a scene that raises is logged and its layer cleared (a crashing mode falls
back to the default mode). A scene that crashes CRASH_LIMIT times is benched until
reboot (skipped wherever it sits). If the default mode itself is benched, the board goes dark.

This module touches no hardware: the stage is passed in, so it runs on a desktop too.
"""

import sys

LAYERS = ("once", "intent", "mode")
ACCEPTS = {"once": ("once",), "intent": ("intent", "loop"), "mode": ("loop",)}
CRASH_LIMIT = 3


def _print_exception(e):
    try:
        sys.print_exception(e)          # MicroPython
    except AttributeError:
        import traceback
        traceback.print_exception(type(e), e, e.__traceback__)


class Runtime:
    def __init__(self, scenes, stage, default=None, log=print):
        self.scenes = scenes
        self.stage = stage
        self.log = log
        stage.scenes = scenes                       # so loop scenes can stage.play() others
        self.on = True
        self.brightness = 255
        self.crashes = {}                           # key: count this boot
        self.benched = set()
        self.last_error = None                      # (key, "repr") for diagnostics
        self.default = self.__pick_default(default)
        self.layers = {"once": None, "intent": None, "mode": None}
        if self.default:
            self.layers["mode"] = (self.default, None)
        self.current = None                         # (layer, key) playing now, or None when dark
        self.listeners = []                         # fn(runtime) after any change worth reporting
        self.__run = None
        self.__dirty = True

    # ---- commands --------------------------------------------------------
    def request(self, layer, key, params=None):
        """Put scene `key` on `layer`. Returns True if accepted."""
        if layer not in self.layers:
            self.log("runtime: no layer {!r}".format(layer))
            return False
        scene = self.scenes.get(key)
        if scene is None or scene.mode not in ACCEPTS[layer]:
            self.log("runtime: no {} scene {!r}".format("/".join(ACCEPTS[layer]), key))
            return False
        if key in self.benched:
            self.log("runtime: {} is benched after crashing".format(key))
            return False
        old = self.layers[layer]
        self.layers[layer] = (key, params)
        if layer == "mode" and old is not None and old[0] == key and old[1] == params \
                and self.current and self.current[0] == "mode":
            self.__changed()                        # same mode again: carry on, don't restart
            return True
        self.__resume_if(layer)
        return True

    def clear(self, layer):
        if layer == "mode":
            self.log("runtime: the mode layer can't be cleared; use power(False)")
            return
        if self.layers.get(layer) is None:
            return
        self.layers[layer] = None
        self.__resume_if(layer)

    def power(self, on):
        on = bool(on)
        if on == self.on:
            return
        self.on = on
        if not on:
            self.layers["once"] = None
            self.layers["intent"] = None
        self.resume()

    def set_brightness(self, level):
        """1-255. Setting a brightness while off turns the display on (as HA's light does)."""
        self.brightness = max(1, min(255, int(level)))
        self.stage.brightness = self.brightness / 255
        if not self.on:
            self.power(True)
        else:
            self.__changed()

    def set_scenes(self, scenes, default=None):
        """Swap in a freshly loaded catalog (e.g. after an update) and restart what's playing."""
        self.scenes = scenes
        self.stage.scenes = scenes
        self.benched = set()
        self.crashes = {}
        self.default = self.__pick_default(default)
        for layer in LAYERS:
            entry = self.layers[layer]
            if entry and (entry[0] not in scenes or scenes[entry[0]].mode not in ACCEPTS[layer]):
                self.layers[layer] = None
        if self.layers["mode"] is None and self.default:
            self.layers["mode"] = (self.default, None)
        self.resume()

    # ---- what plays ------------------------------------------------------
    def top(self):
        """(layer, key, params) that should be playing now, or None for dark."""
        for layer in LAYERS:
            entry = self.layers[layer]
            if entry is None:
                continue
            if (layer == "mode" and not self.on) or entry[0] in self.benched:
                continue
            return layer, entry[0], entry[1]
        return None

    def resume(self):
        """(Re)start whatever should be playing now, from its beginning."""
        top = self.top()
        self.__stop_current()
        if top is None:
            self.current = None
            self.stage.blackout()
            self.log("scene: off")
        else:
            layer, key, params = top
            scene = self.scenes[key]
            self.log("scene: {} [{}]".format(scene.name, layer))
            self.stage.sound.muted = False          # scenes the runtime starts always have sound,
            self.stage.sound.gain = 1.0             # at the master volume
            self.current = (layer, key)
            try:
                self.__run = scene.start(self.stage, params)
            except Exception as e:                  # a run() that isn't a generator, bad params...
                self.__crashed(e)
                return
        self.__changed()

    def step(self):
        """Advance the playing scene by one frame. Call once per frame."""
        if self.__run is not None:
            try:
                next(self.__run)
            except StopIteration:
                layer = self.current[0]
                if layer in ("once", "intent"):
                    self.layers[layer] = None       # done: hand back to the layer below
                self.resume()                       # a finished loop simply starts again
            except Exception as e:
                self.__crashed(e)
        if self.__dirty:
            self.__dirty = False
            for fn in self.listeners:
                try:
                    fn(self)
                except Exception as e:
                    self.log("runtime: listener failed: {!r}".format(e))

    # ---- reporting -------------------------------------------------------
    def playing(self):
        """The Scene playing now, or None."""
        return self.scenes[self.current[1]] if self.current else None

    def mode_scene(self):
        entry = self.layers["mode"]
        return self.scenes[entry[0]] if entry else None

    def state(self):
        return {
            "on": self.on,
            "brightness": self.brightness,
            "playing": self.current[1] if self.current else None,
            "layer": self.current[0] if self.current else None,
            "layers": {k: (v[0] if v else None) for k, v in self.layers.items()},
            "benched": sorted(self.benched),
            "last_error": self.last_error,
        }

    # ---- internals -------------------------------------------------------
    def __resume_if(self, layer):
        """Restart only if `layer` is (or now beats) what's playing."""
        top = self.top()
        now = self.current
        if top is None or now is None or LAYERS.index(layer) <= LAYERS.index(now[0]) \
                or (top[0], top[1]) != now:
            self.resume()
        else:
            self.__changed()                        # a lower layer changed: it waits its turn

    def __stop_current(self):
        if self.__run is not None:
            try:
                self.__run.close()                  # let the old scene tidy up (finally: blocks)
            except Exception as e:
                self.log("runtime: closing {} failed: {!r}".format(self.current, e))
            self.__run = None

    def __crashed(self, e):
        layer, key = self.current
        self.log("scene {} crashed:".format(key))
        _print_exception(e)
        self.__run = None
        self.last_error = (key, repr(e))
        self.crashes[key] = self.crashes.get(key, 0) + 1
        if self.crashes[key] >= CRASH_LIMIT:
            self.log("runtime: benching {} until reboot".format(key))
            self.benched.add(key)
        if layer == "mode":
            self.layers["mode"] = (self.default, None) if self.default else None
        else:
            self.layers[layer] = None
        self.resume()

    def __changed(self):
        self.__dirty = True

    def __pick_default(self, want):
        if want in self.scenes and self.scenes[want].mode == "loop":
            return want
        loops = sorted(k for k, s in self.scenes.items() if s.mode == "loop")
        pick = loops[0] if loops else None
        self.log("runtime: default mode {!r} isn't a loop scene here; using {!r}".format(want, pick))
        return pick


def run():
    """The board's entry point, called by the boot loader: from fxos import runtime; runtime.run()"""
    from fxos.loop import main             # imported here so Runtime itself stays hardware-free
    main()
