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
    assert lit(hs=(210, 100)) == ["blue"]                      # azure-ish blues still count
    assert lit(hs=(180, 100)) == []                            # cyan: RGB only
    assert lit(hs=(120, 100)) == []                            # green: RGB only
    assert lit(hs=(350, 25)) == ["pink"]                       # pink (pale): not Wanda's hands
    assert lit(hs=(330, 59)) == ["pink"]                       # hotpink
    assert lit(hs=(0, 100)) == ["hex_l", "hex_r"]              # red: Wanda's hands
    assert lit(hs=(348, 91)) == ["hex_l", "hex_r", "pink"]     # crimson sits between the two


def test_whites():
    assert lit(hs=(0, 0)) == ["house", "street"]               # white
    assert lit(kelvin=2000) == ["house"]
    assert lit(kelvin=6500) == ["street"]
    assert lit(kelvin=3850) == ["house", "street"]


def test_plan_is_colour_scene_params():
    assert plan(SANCTUM, hs=(240, 100), level=0.6) == {
        "rgb": (0, 0, 255), "level": 0.6, "channels": {"blue": 0.6}}
    assert plan(SANCTUM, hs=(240, 100), rgb_light=False)["rgb"] is None


def test_old_channel_form_is_scene_only():
    assert plan({"a": 3}, hs=(0, 100))["channels"] == {}
    assert capabilities({"a": 3}) == {"rgb": ["rgb"]}


def test_capabilities():
    caps = capabilities(SANCTUM)
    assert caps["warm"] == ["house"] and caps["cool"] == ["street"] and caps["rgb"] == ["rgb"]
    assert {"name": "blue", "hue": 225} in caps["fixed"]
