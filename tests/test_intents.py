"""Tests for fxos.intents: what HA's colour requests light on a board. Pure Python: python3 -m pytest tests/"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from fxos.intents import capabilities, plan  # noqa: E402


def sanctum_channels():
    """The real Sanctum channel map, read from its board config."""
    values = {}
    with open(os.path.join(ROOT, "boards", "sanctum", "config.py")) as f:
        exec(f.read(), values)
    return values["CHANNELS"]


SANCTUM = sanctum_channels()


def lit(**kw):
    return sorted(plan(SANCTUM, **kw)["channels"])


def test_named_colours():
    # HA's own colour names, as Assist sends them (hs)
    assert lit(hs=(240, 100)) == ["blue"]                      # blue
    assert lit(hs=(250.6, 91)) == ["blue"]                     # the bedroom vibe lamps' blue-violet
    assert lit(hs=(260, 81)) == ["blue"]
    assert lit(hs=(280, 90)) == []                             # purple: RGB only
    assert lit(hs=(210, 100)) == ["blast", "blue"]             # azure: the blue noodle and Iron Man's pale blue blast
    assert lit(hs=(180, 100)) == ["blast"]                     # cyan: the blast only
    assert lit(hs=(120, 100)) == []                            # green: RGB only
    assert lit(hs=(350, 25)) == ["pink"]                       # pink (pale): not Wanda's hands
    assert lit(hs=(330, 59)) == ["pink"]                       # hotpink
    assert lit(hs=(0, 100)) == ["hex_l", "hex_r"]              # red: Wanda's hands
    assert lit(hs=(348, 91)) == ["hex_l", "hex_r", "pink"]     # crimson sits between the two


def test_whites():
    assert lit(hs=(0, 0)) == ["house"]                         # white
    assert lit(kelvin=2000) == ["house"]
    assert lit(kelvin=6500) == []                              # no cool white since the street lamp went: RGB only
    assert lit(kelvin=3850) == ["house"]


def test_plan_is_colour_scene_params():
    assert plan(SANCTUM, hs=(240, 100), level=0.6) == {
        "rgb": (0, 0, 255), "level": 0.6, "channels": {"blue": 0.6}}
    assert plan(SANCTUM, hs=(240, 100), rgb_light=False)["rgb"] is None


def test_old_channel_form_is_scene_only():
    assert plan({"a": 3}, hs=(0, 100))["channels"] == {}
    assert capabilities({"a": 3}) == {"rgb": ["rgb"]}


def test_capabilities():
    caps = capabilities(SANCTUM)
    assert caps["warm"] == ["house"] and "cool" not in caps and caps["rgb"] == ["rgb"]
    assert {"name": "blue", "hue": 235} in caps["fixed"] and {"name": "blast", "hue": 200} in caps["fixed"]


def test_on_off_only():
    from fxos.intents import on_off_only
    led = {"led": {"out": 1, "light": "cool", "dimmable": False}}
    assert on_off_only(led, rgb_light=False)
    assert not on_off_only(led, rgb_light=True)                       # the RGB can dim
    assert not on_off_only(dict(led, lamp={"out": 2, "light": "warm"}), rgb_light=False)
    assert on_off_only(dict(led, fx=3), rgb_light=False)               # effect channels don't count
    assert capabilities(led, rgb_light=False) == {"cool": ["led"], "on_off": ["led"]}


def test_vibe_palette_always_lights_a_noodle():
    vibe = lambda h: sorted(n for n in plan(SANCTUM, hs=(h, 85), palette=["pink", "blue"])["channels"]
                            if n in ("pink", "blue"))
    assert vibe(247) == ["blue"]                 # a vibe lamp's blue
    assert vibe(313) == ["pink"]                 # a vibe lamp's pink
    assert vibe(271.7) == ["blue", "pink"]       # the purple in between: both
    assert vibe(120) == ["blue"]                 # even green lights the nearest noodle
    assert plan(SANCTUM, hs=(271.7, 85))["channels"] == {}   # without the palette: RGB only, as before
