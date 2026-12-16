"""The HA light, driven through the desktop simulator as HA would. Pure Python: python3 -m pytest tests/"""

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def simulate(*at):
    """Run the simulator in its own process (it sets up a fake board filesystem) and return HA's view."""
    code = ("import json, sys; args = json.loads(sys.argv[1]); sys.argv = ['simulate']; "
            "sys.path.insert(0, 'sim'); import simulate; "
            "rt, mqtt, tiny, stage = simulate.main(['--quiet', '--until', '6'] + args); "
            "b = 'fxos/' + __import__('fxos.ha', fromlist=['x']).board_uid()[5:] + '/'; "
            "print('RESULT ' + json.dumps({'light': json.loads(mqtt.retained[b + 'light']), "
            "'caps': json.loads(mqtt.retained[b + 'capabilities']), 'state': rt.state()}))")
    out = subprocess.run([sys.executable, "-c", code, json.dumps([x for a in at for x in ("--at", a)])],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return json.loads(out.split("RESULT ", 1)[1])


def test_colour_plays_as_intent():
    r = simulate('1 light {"state":"ON","color":{"h":240,"s":100},"brightness":200}')
    assert r["state"]["layer"] == "intent" and r["state"]["brightness"] == 200
    assert r["light"]["effect"] == "Solid colour" and r["light"]["color"] == {"h": 240.0, "s": 100.0}


def test_effect_drops_colour_and_sets_mode():
    r = simulate('1 light {"state":"ON","color_temp":2200}', '2 light {"state":"ON","effect":"Battle"}')
    assert r["state"]["layers"] == {"once": None, "intent": None, "mode": "battle"}
    assert r["light"]["effect"] == "Battle" and r["light"]["color_mode"] == "color_temp"


def test_brightness_keeps_colour_and_plain_on_drops_it():
    r = simulate('1 light {"state":"ON","color":{"h":0,"s":100}}', '2 light {"state":"ON","brightness":50}')
    assert r["state"]["layer"] == "intent" and r["state"]["brightness"] == 50
    r = simulate('1 light {"state":"ON","color":{"h":0,"s":100}}', '2 light {"state":"ON"}')
    assert r["state"]["layer"] == "mode"


def test_off_clears_colour():
    r = simulate('1 light {"state":"ON","color":{"h":0,"s":100}}', '2 light {"state":"OFF"}',
                 '3 light {"state":"ON"}')
    assert r["state"]["on"] and r["state"]["layer"] == "mode"


def test_capabilities_advertised():
    assert simulate()["caps"]["warm"] == ["house"]
