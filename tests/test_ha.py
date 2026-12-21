"""The HA light, driven through the desktop simulator as HA would. Pure Python: python3 -m pytest tests/"""

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def simulate(*at, board="sanctum"):
    """Run the simulator in its own process (it sets up a fake board filesystem) and return HA's view."""
    code = ("import json, sys; args = json.loads(sys.argv[1]); sys.argv = ['simulate'] + args; "
            "sys.path.insert(0, 'sim'); import simulate; "
            "rt, mqtt, tiny, stage = simulate.main(['--quiet', '--until', '6'] + args); "
            "uid = __import__('fxos.ha', fromlist=['x']).board_uid(); b = 'fxos/' + uid[5:] + '/'; "
            "print('RESULT ' + json.dumps({'light': json.loads(mqtt.retained[b + 'light']), "
            "'caps': json.loads(mqtt.retained[b + 'capabilities']), 'state': rt.state(), "
            "'discovery': json.loads(mqtt.retained['homeassistant/light/' + uid + '/display/config']), "
            "'outputs': [o.level for o in tiny.outputs]}))")
    args = ["--board", board] + [x for a in at for x in ("--at", a)]
    out = subprocess.run([sys.executable, "-c", code, json.dumps(args)],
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


def test_on_off_board_is_a_plain_light():
    """The test board (63): one cool white LED that's only on or off."""
    r = simulate(board="test")
    d = r["discovery"]
    assert d["supported_color_modes"] == ["onoff"] and "brightness" not in d
    assert r["light"]["color_mode"] == "onoff" and "brightness" not in r["light"]
    assert r["caps"] == {"cool": ["led"], "on_off": ["led"]}
    assert r["outputs"][1] == 1.0                      # resting look: the LED on


def test_on_off_board_switches():
    r = simulate('1 light {"state":"OFF"}', board="test")
    assert r["light"]["state"] == "OFF" and r["outputs"][1] == 0.0
    r = simulate('1 light {"state":"OFF"}', '2 light {"state":"ON"}', board="test")
    assert r["light"]["state"] == "ON" and r["outputs"][1] == 1.0


def run_sim(code_before, args, result):
    """Like simulate(), with code run before the simulator starts and a custom RESULT expression."""
    code = ("import json, sys; args = json.loads(sys.argv[1]); sys.argv = ['simulate'] + args; "
            "sys.path.insert(0, 'sim'); import simulate; " + code_before + "; "
            "rt, mqtt, tiny, stage = simulate.main(['--quiet'] + args); "
            "uid = __import__('fxos.ha', fromlist=['x']).board_uid(); b = 'fxos/' + uid[5:] + '/'; "
            "print('RESULT ' + json.dumps(" + result + "))")
    out = subprocess.run([sys.executable, "-c", code, json.dumps(args)],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return json.loads(out.split("RESULT ", 1)[1])


# The Sanctum has no speaker now (SPEAKER = False) and ships no sounds: these tests give it one back
WITH_SPEAKER = ("from fxos.config import settings; settings['SPEAKER'] = True; "
                "import fxos.sound; fxos.sound.Soundtrack.has = lambda self, name: True")


def test_showcase_plays_with_sound_at_showcase_volume():
    """Showcase's own scenes play with sound, at Showcase volume x Volume."""
    r = run_sim(WITH_SPEAKER + "; settings['SHOWCASE_MINUTES'] = (0.1, 0.1); "
                "settings['AMBIENT_MINUTES'] = (60, 60)",
                ["--board", "sanctum", "--until", "40", "--at", "1 volume 80", "--at", "1 showcase 50",
                 "--at", "2 mode Showcase"],
                "{'peaks': tiny.wav.peaks, 'showcase': mqtt.retained[b + 'showcase_volume'], "
                "'config': json.loads(mqtt.retained['homeassistant/number/' + uid + '/showcase_volume/config'])}")
    assert r["peaks"], "Showcase played no sound"
    assert max(r["peaks"].values()) <= 0.4 + 1e-6          # 50% of 80%
    assert r["showcase"] == "50" and r["config"]["retain"] is True


def test_buttons_play_at_full_volume():
    r = run_sim(WITH_SPEAKER, ["--board", "sanctum", "--until", "12", "--at", "1 volume 60", "--at", "1 play strange_volley"],
                "{'peaks': tiny.wav.peaks}")
    assert abs(r["peaks"]["board/sounds/elec_sparks.wav"] - 0.6) < 1e-6


def test_sanctum_has_no_speaker():
    """Owen took the Sanctum's speaker out (Dec 2026): no volume controls, nothing plays."""
    r = run_sim("pass", ["--board", "sanctum", "--until", "12", "--at", "1 play strange_volley"],
                "{'peaks': tiny.wav.peaks, 'volume': mqtt.retained['homeassistant/number/' + uid + '/volume/config']}")
    assert r["peaks"] == {} and r["volume"] == ""


def test_board_without_speaker_has_no_volume():
    """The gauntlet (SPEAKER = False): no volume controls in HA."""
    r = run_sim("pass", ["--board", "gauntlet", "--until", "40", "--at", "1 play snap"],
                "{'topics': sorted(mqtt.retained), 'volume': mqtt.retained['homeassistant/number/' + uid + '/volume/config'], "
                "'showcase': mqtt.retained['homeassistant/number/' + uid + '/showcase_volume/config'], "
                "'subs': sorted(mqtt.handlers)}")
    assert r["volume"] == "" and r["showcase"] == ""          # removed from HA
    assert not any(t.endswith("/volume") or t.endswith("/showcase_volume") for t in r["topics"])
    assert not any("volume" in t for t in r["subs"])


def test_no_speaker_plays_nothing():
    """A scene with sounds, on a board set to SPEAKER = False, stays silent."""
    r = run_sim("from fxos.config import settings; settings['SPEAKER'] = False",
                ["--board", "sanctum", "--until", "12", "--at", "1 play strange_volley"], "{'peaks': tiny.wav.peaks}")
    assert r["peaks"] == {}


def test_gauntlet_colours_light_their_stones():
    r = simulate('1 light {"state":"ON","color":{"h":0,"s":100}}', board="gauntlet")
    assert r["caps"]["fixed"][3] == {"name": "reality", "hue": 0}
    assert r["outputs"][3] > 0.5 and r["outputs"][0] < 0.01    # Reality on, Time off


def test_vibe_effect_lights_a_noodle_and_the_rgb_follows():
    r = simulate('1 light {"state":"ON","color":{"h":271.7,"s":85},"effect":"Vibe","brightness":128}')
    assert r["light"]["effect"] == "Vibe" and r["state"]["layer"] == "intent"
    assert "Vibe" in r["discovery"]["effect_list"]
    r = simulate('1 light {"state":"ON","color":{"h":271.7,"s":85},"effect":"Vibe"}',
                 '2 light {"state":"ON","color":{"h":271.7,"s":85}}')
    assert r["light"]["effect"] == "Solid colour"     # a plain colour drops Vibe


def test_no_vibe_effect_without_a_palette():
    r = simulate(board="test")
    assert "Vibe" not in (r["discovery"].get("effect_list") or [])
