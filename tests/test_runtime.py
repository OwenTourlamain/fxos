"""Tests for fxos.runtime's layer rules and crash handling. Pure Python: python3 -m pytest tests/"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fxos.runtime import CRASH_LIMIT, Runtime  # noqa: E402


class FakeSound:
    muted = False
    volume = 1.0


class FakeStage:
    def __init__(self):
        self.sound = FakeSound()
        self.brightness = 1.0
        self.blackouts = 0
        self.scenes = {}

    def blackout(self):
        self.blackouts += 1


class S:
    """A scene stand-in: runs for `frames` frames (None = forever), optionally raising on frame `crash_at`."""

    def __init__(self, key, mode, frames=None, crash_at=None, defaults=None):
        self.key, self.mode, self.name = key, mode, key.title()
        self.frames, self.crash_at, self.defaults = frames, crash_at, defaults
        self.auto, self.icon = False, None
        self.starts = 0
        self.closed = 0
        self.params = None

    def start(self, stage, params=None):
        self.starts += 1
        self.params = params
        return self.__gen()

    def __gen(self):
        n = 0
        try:
            while self.frames is None or n < self.frames:
                if self.crash_at is not None and n == self.crash_at:
                    raise RuntimeError("boom")
                n += 1
                yield
        except GeneratorExit:
            self.closed += 1
            raise


def make(**extra):
    scenes = {s.key: s for s in [S("static", "loop"), S("battle", "loop"),
                                 S("volley", "once", frames=5), S("colour", "intent")]}
    for key, s in extra.items():
        scenes[key] = s
    rt = Runtime(scenes, FakeStage(), "static", log=lambda *a: None)
    rt.resume()
    return rt, scenes


def run(rt, frames):
    for _ in range(frames):
        rt.step()


def playing(rt):
    return rt.current[1] if rt.current else None


def test_starts_in_default_mode():
    rt, _ = make()
    assert playing(rt) == "static" and rt.current[0] == "mode"


def test_bad_default_falls_back_to_a_loop():
    scenes = {"a": S("a", "loop"), "b": S("b", "once")}
    rt = Runtime(scenes, FakeStage(), "nope", log=lambda *a: None)
    assert rt.default == "a"


def test_once_plays_then_hands_back_to_mode():
    rt, sc = make()
    rt.request("once", "volley")
    assert playing(rt) == "volley"
    run(rt, 6)
    assert playing(rt) == "static"
    assert rt.layers["once"] is None
    assert sc["static"].starts == 2            # restarted from the beginning


def test_mode_change_during_once_waits_its_turn():
    rt, sc = make()
    rt.request("once", "volley")
    rt.request("mode", "battle")
    assert playing(rt) == "volley" and sc["battle"].starts == 0
    run(rt, 6)
    assert playing(rt) == "battle"


def test_intent_beats_mode_and_once_beats_intent():
    rt, sc = make()
    rt.request("intent", "colour", {"rgb": (0, 0, 255)})
    assert playing(rt) == "colour" and sc["colour"].params == {"rgb": (0, 0, 255)}
    rt.request("once", "volley")
    assert playing(rt) == "volley"
    run(rt, 6)
    assert playing(rt) == "colour"            # the once scene hands back to the intent
    rt.clear("intent")
    assert playing(rt) == "static"


def test_new_intent_params_restart_the_scene():
    rt, sc = make()
    rt.request("intent", "colour", {"rgb": (0, 0, 255)})
    rt.step()
    rt.request("intent", "colour", {"rgb": (255, 0, 0)})
    assert sc["colour"].starts == 2 and sc["colour"].params == {"rgb": (255, 0, 0)}
    assert sc["colour"].closed == 1           # the old one was closed so it could tidy up


def test_same_mode_again_does_not_restart():
    rt, sc = make()
    rt.request("mode", "static")
    assert sc["static"].starts == 1


def test_layers_only_take_the_right_kinds():
    rt, _ = make()
    assert not rt.request("mode", "volley")
    assert not rt.request("once", "static")
    assert not rt.request("mode", "missing")
    assert rt.request("intent", "battle")     # a loop scene can be an intent
    assert not rt.request("nope", "static")


def test_power_off_is_dark_and_clears_once_and_intent():
    rt, _ = make()
    rt.request("intent", "colour")
    rt.request("once", "volley")
    rt.power(False)
    assert playing(rt) is None and rt.stage.blackouts == 1
    assert rt.layers["once"] is None and rt.layers["intent"] is None
    assert rt.layers["mode"][0] == "static"   # remembered for power on
    rt.power(True)
    assert playing(rt) == "static"


def test_once_while_off_plays_then_goes_dark_again():
    rt, _ = make()
    rt.power(False)
    rt.request("once", "volley")
    assert playing(rt) == "volley"
    run(rt, 6)
    assert playing(rt) is None and not rt.on


def test_brightness_while_off_turns_on():
    rt, _ = make()
    rt.power(False)
    rt.set_brightness(128)
    assert rt.on and playing(rt) == "static" and abs(rt.stage.brightness - 128 / 255) < 1e-9


def test_crashing_once_is_skipped():
    rt, _ = make(bad=S("bad", "once", crash_at=2))
    rt.request("once", "bad")
    run(rt, 3)
    assert playing(rt) == "static"
    assert rt.last_error[0] == "bad"


def test_crashing_mode_falls_back_to_default():
    rt, _ = make(bad=S("bad", "loop", crash_at=1))
    rt.request("mode", "bad")
    run(rt, 2)
    assert playing(rt) == "static" and rt.layers["mode"][0] == "static"


def test_repeat_crasher_is_benched():
    rt, _ = make(bad=S("bad", "once", crash_at=0))
    for _ in range(CRASH_LIMIT):
        rt.request("once", "bad")
        run(rt, 1)
    assert "bad" in rt.benched
    assert not rt.request("once", "bad")


def test_benched_default_holds_last_look_without_spinning():
    scenes = {"static": S("static", "loop", crash_at=0)}
    rt = Runtime(scenes, FakeStage(), "static", log=lambda *a: None)
    rt.resume()
    run(rt, 20)
    assert "static" in rt.benched
    assert scenes["static"].starts == CRASH_LIMIT
    assert rt.current is None


def test_finished_loop_restarts():
    rt, sc = make(short=S("short", "loop", frames=2))
    rt.request("mode", "short")
    run(rt, 3)
    assert playing(rt) == "short" and sc["short"].starts == 2


def test_listeners_hear_changes_once_per_frame():
    rt, _ = make()
    heard = []
    rt.listeners.append(lambda r: heard.append(playing(r)))
    rt.request("intent", "colour")
    rt.request("once", "volley")
    rt.step()
    assert heard == ["volley"]
    rt.step()
    assert heard == ["volley"]


def test_set_scenes_after_update_keeps_valid_layers():
    rt, sc = make()
    rt.request("mode", "battle")
    new = {"static": S("static", "loop"), "battle": S("battle", "loop")}
    rt.set_scenes(new, "static")
    assert playing(rt) == "battle" and new["battle"].starts == 1
    rt.set_scenes({"static": S("static", "loop")}, "static")
    assert playing(rt) == "static"
