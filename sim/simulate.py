"""
Desktop simulator: runs the real fxos runtime, scenes and HA adapter on a virtual clock,
with stand-ins for the hardware and MQTT, and prints what each output shows.

    python3 sim/simulate.py                                   # 30 s of the default mode
    python3 sim/simulate.py --until 40 --every 1 \
        --at "2 mode Battle" --at "8 play convergence" \
        --at "25 light {\"state\":\"ON\",\"color\":{\"h\":240,\"s\":100},\"brightness\":200}" \
        --at "32 light {\"state\":\"OFF\"}"

Commands (sent as HA would, through fxos.ha):
    light <json>   mode <NAME>   play <key>   volume N   showcase N (Showcase volume)   tap (Boot button)
    light takes HA's JSON light schema: {"state":"ON","color":{"h":240,"s":100}}, {"state":"ON","color_temp":2200},
    {"state":"ON","effect":"Battle"}, {"state":"ON","brightness":128}, {"state":"OFF"}
Times are seconds of virtual time; a minute of simulation takes about a second.
"""

import argparse
import os
import sys

import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)


def board_filesystem(board):
    """A temporary folder laid out as the board sees it: /fxos and /board (= boards/<board>)."""
    fs = tempfile.mkdtemp(prefix="fxos-sim-")
    os.symlink(os.path.join(REPO, "fxos"), os.path.join(fs, "fxos"))
    os.symlink(os.path.join(REPO, "boards", board), os.path.join(fs, "board"))
    return fs


_board = sys.argv[sys.argv.index("--board") + 1] if "--board" in sys.argv else "sanctum"
BOARD_FS = board_filesystem(_board)
sys.path[:0] = [os.path.join(HERE, "shims"), os.path.join(HERE, "vendor"), BOARD_FS]
os.chdir(BOARD_FS)
sys.dont_write_bytecode = True

import simclock  # noqa: E402

simclock.install()


class FakeMqtt:
    """Records what would be published; send() delivers a message as the broker would."""

    def __init__(self):
        self.connected = True
        self.handlers = {}
        self.retained = {}
        self.on_connect = None
        self.will = None

    def subscribe(self, topic, handler):
        self.handlers[topic] = handler

    def publish(self, topic, payload, retain=False):
        if retain:
            self.retained[topic] = payload
        return True

    def send(self, topic, payload):
        self.handlers[topic](payload)


def bar(level, width=8):
    n = int(round(level * width))
    return "#" * n + "." * (width - n)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--board", default="sanctum", help="which boards/<name> to load as /board")
    ap.add_argument("--until", type=float, default=30, help="seconds of virtual time to run")
    ap.add_argument("--every", type=float, default=1, help="print the outputs every N seconds")
    ap.add_argument("--at", action="append", default=[], help='"<seconds> <command> [arg]"')
    ap.add_argument("--quiet", action="store_true", help="only print commands and scene changes")
    args = ap.parse_args(argv)

    from tiny_fx import TinyFX
    from fxos.config import settings
    from fxos.ha import HomeAssistant
    from fxos.loop import build

    tiny = TinyFX()
    stage, rt = build(tiny)
    mqtt = FakeMqtt()
    ha = HomeAssistant(rt, mqtt, settings, stage.sound)
    ha.announce()
    base = ha.base + "/"
    topics = {"light": "light/set", "mode": "mode/set", "play": "play", "volume": "volume/set",
              "showcase": "showcase_volume/set"}

    script = []
    for item in args.at:
        t, _, rest = item.partition(" ")
        cmd, _, arg = rest.partition(" ")
        script.append((float(t), cmd, arg))
    script.sort(key=lambda s: s[0])

    names = sorted(stage.channels, key=lambda n: stage.channels[n])
    print("time   " + " ".join("{:8}".format(n[:8]) for n in names) + "  rgb             playing")
    rt.resume()
    frame = int(1000 / settings["FPS"])
    next_print = 0.0
    while simclock.now / 1000 <= args.until:
        t = simclock.now / 1000
        while script and script[0][0] <= t:
            _, cmd, arg = script.pop(0)
            print("{:6.2f} >> {} {}".format(t, cmd, arg))
            if cmd == "tap":
                tiny.taps += 1
            else:
                mqtt.send(base + topics[cmd], arg)
        if tiny.boot_taps() % 2:
            if settings["BOOT_BUTTON"] == "toggle":
                rt.power(not rt.on)
            else:
                rt.request("once", settings["BOOT_BUTTON"])
        rt.step()
        stage.update(frame / 1000)
        if not args.quiet and t >= next_print:
            next_print += args.every
            levels = [tiny.outputs[stage.channels[n] - 1].level for n in names]
            r, g, b = (led.level for led in tiny.rgb.leds)
            playing = rt.playing()
            print("{:6.2f} ".format(t) + " ".join(bar(v) for v in levels)
                  + "  ({:3.0f},{:3.0f},{:3.0f})  {}".format(r * 255, g * 255, b * 255,
                                                           playing.name if playing else "Off"))
        simclock.advance(frame)

    print("--- HA sees:")
    print("  sounds     " + (", ".join(tiny.wav.log) or "none"))
    for k in ("light", "mode", "scene", "volume", "showcase_volume", "capabilities", "last_error"):
        if base + k in mqtt.retained:              # a board with no speaker has no volumes
            print("  {:10} {}".format(k, mqtt.retained[base + k]))
    return rt, mqtt, tiny, stage


if __name__ == "__main__":
    main()
