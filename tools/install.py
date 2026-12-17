#!/usr/bin/env python3
"""
Put FXOS on a Tiny FX W in one go: copies the base image over USB, asks for the board's number
and secrets, writes config/device.py and config/secrets.py, then restarts the board. On power-on
the board downloads the rest of its files from GitHub.

    py install.py                       Windows (python3 on Mac/Linux)
    py install.py fxos-base.zip         use this zip instead of the latest release
    py install.py --secrets my.py       take the Wi-Fi/MQTT defaults from this file
    py install.py --port COM5           if more than one board is plugged in

Wi-Fi/MQTT defaults: put a secrets file next to this script, named fxos-secrets.py (or
secrets.py), with the same lines as config/secrets.py (WIFI_SSID = "...", and so on). Its
values are offered as the defaults, so Enter accepts each one. --secrets picks another file.

Needs Python 3 and mpremote (`py -m pip install mpremote`). Close Thonny first: only one
program can use the board's USB port at a time. The board needs Pimoroni's Tiny FX W
MicroPython already on it, v1.2 or later (picofx 1.2, tiny_fx, timing, umqtt): this checks.
"""

import argparse
import ast
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

REPO = "OwenTourlamain/fxos"          # filled in by tools/fxos_base.py when a release is built
LATEST = "https://github.com/{}/releases/latest/download/fxos-base.zip"
BOARDS = "https://raw.githubusercontent.com/{}/main/boards.json"
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SECRETS = ("fxos-secrets.py", "secrets.py")      # looked for next to this script
CONFIG = ("config/device.py", "config/secrets.py")
MARK = "@@fxos@@"


def die(msg):
    print("\n" + msg)
    sys.exit(1)


def ask(prompt, default=None, check=None, hide=False):
    while True:
        shown = " [{}]".format("saved" if hide else default) if default not in (None, "") else ""
        value = input("{}{}: ".format(prompt, shown)).strip()
        if not value and default is not None:
            value = default
        if check is None or check(value):
            return value
        print("  That doesn't look right, try again.")


def yes(prompt, default=True):
    answer = input("{} [{}]: ".format(prompt, "Y/n" if default else "y/N")).strip().lower()
    return default if not answer else answer.startswith("y")


# ---- the base image ------------------------------------------------------------------
def load_zip(path):
    if path:
        with open(path, "rb") as f:
            data = f.read()
    elif os.path.exists(os.path.join(HERE, "fxos-base.zip")):
        path = os.path.join(HERE, "fxos-base.zip")
        with open(path, "rb") as f:
            data = f.read()
    else:
        path = LATEST.format(REPO)
        print("Downloading", path)
        with urllib.request.urlopen(path, timeout=30) as r:
            data = r.read()
    z = zipfile.ZipFile(io.BytesIO(data))
    files = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
    for need in ("main.py", "fxboot.py", "fxos/ota.py") + CONFIG:
        if need not in files:
            die("{} isn't an FXOS base image (no {})".format(path, need))
    label = z.comment.decode(errors="replace") or os.path.basename(path)
    print("Base image:", label)
    return files


# ---- talking to the board ------------------------------------------------------------
def mpremote(port, *commands, capture=False):
    """Run one mpremote session; commands are lists of words, joined with mpremote's `+`."""
    args = [sys.executable, "-m", "mpremote", "connect", port or "auto"]
    for c in commands:
        args += ["+"] + list(c)
    r = subprocess.run(args, capture_output=capture, text=True)
    if r.returncode != 0:
        if capture:
            print(r.stdout + r.stderr)
        die("mpremote failed. Is the board plugged in, and Thonny closed? If FXOS was already "
            "running on it, put it in safe mode (see the start) and try again.")
    return r.stdout if capture else None


PROBE = r"""
import os
def has(p):
    try:
        os.stat(p); return 1
    except OSError:
        return 0
n = None
try:
    from config import device
    n = device.BOARD_ID
except Exception:
    pass
missing = []
for name, test in (('picofx-1.2', 'from picofx import ease'),
                   ('tiny_fx.boot_taps', 'from tiny_fx import TinyFX; TinyFX.boot_taps'),
                   ('timing', 'import timing'), ('umqtt.simple', 'import umqtt.simple')):
    try:
        exec(test)
    except Exception:
        missing.append(name)
print('{m}', has('main.py'), has('config/device.py'), has('config/secrets.py'), n, ','.join(missing) or '-')
""".replace("{m}", MARK)

FIRMWARE = """This board's MicroPython is missing what FXOS needs: {}.
Flash Pimoroni's current Tiny FX W firmware first (it has picofx 1.2, tiny_fx, timing and umqtt):
  1. Download tiny_fx_w-v<latest>-pimoroni-micropython-with-libs-and-examples.uf2 from
     https://github.com/pimoroni/picofx/releases (this replaces everything on the board)
  2. Hold Boot while plugging the board in; it shows up as a drive called RPI-RP2
  3. Copy the .uf2 onto that drive; the board restarts when it's done
Then run this again."""


def probe(port):
    out = mpremote(port, ["exec", PROBE], capture=True)
    for line in out.splitlines():
        if line.startswith(MARK):
            main, device, secrets, number, missing = line.split()[1:6]
            if missing != "-":
                die(FIRMWARE.format(missing.replace(",", ", ")))
            return main == "1", device == "1", secrets == "1", number
    die("Couldn't read the board:\n" + out)


MKDIRS = """
import os, json
for d in ('config', 'fxos'):
    try:
        os.mkdir(d)
    except OSError:
        pass
# A board with nothing installed starts afresh, forgetting versions it rolled back before
# (e.g. a first install that failed on old firmware), so it tries them again
try:
    if json.load(open('.ota/state.json')).get('version') is None:
        os.remove('.ota/state.json')
except Exception:
    pass
"""


# ---- config files --------------------------------------------------------------------
def set_line(text, name, value, optional=False):
    """Set `NAME = value` in a template, keeping its comments. Optional ones start commented."""
    line = "{} = {!r}".format(name, value)
    pattern = r"^(# )?{} = .*$".format(name) if optional else r"^{} = .*$".format(name)
    new, n = re.subn(pattern, lambda m: line, text, count=1, flags=re.M)
    return new if n else text.rstrip("\n") + "\n" + line + "\n"


def device_py(template, number, channel):
    text = set_line(template, "BOARD_ID", number)
    return set_line(text, "OTA_CHANNEL", channel)


SECRETS = (   # name, prompt, required, hide the saved value
    ("WIFI_SSID", "Wi-Fi name", True, False),
    ("WIFI_PASSWORD", "Wi-Fi password", True, True),
    ("MQTT_HOST", "MQTT broker (Home Assistant's IP)", True, False),
    ("MQTT_USER", "MQTT user", False, False),
    ("MQTT_PASSWORD", "MQTT password", False, True),
    ("OTA_URL", "Update URL", True, False),
    ("OTA_KEY", "OTA signing key (FXOS_OTA_KEY; blank if you don't use one)", False, True),
)


def read_secrets(path):
    """NAME = value lines from a secrets file on this PC, read without running it."""
    with open(path) as f:
        tree = ast.parse(f.read(), path)
    values = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                values[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass
    return values


def find_secrets(path):
    """The defaults file: --secrets, else fxos-secrets.py or secrets.py next to this script."""
    if path:
        if not os.path.exists(path):
            die("No such file: " + path)
        return path
    for name in DEFAULT_SECRETS:
        if os.path.exists(os.path.join(HERE, name)):
            return os.path.join(HERE, name)
    return None


def secrets_py(template, defaults):
    """Ask for each secret, offering the defaults file's value (else the template's)."""
    print("\nWi-Fi and MQTT (the same for every board in the house; Enter keeps [the default]):")
    text = template
    url = re.search(r'^OTA_URL = "(.*)"$', template, re.M)
    base = {"OTA_URL": url.group(1) if url else None}
    answers = {}
    for name, prompt, required, hide in SECRETS:
        default = defaults.get(name, base.get(name, None if required else ""))
        value = ask(prompt, default, check=bool if required else None, hide=hide)
        answers[name] = value
        if value or name != "OTA_KEY":
            text = set_line(text, name, value, optional=True)
    for name, value in defaults.items():          # anything else in it, e.g. OTA_TOKEN
        if name not in answers and name.isupper():
            text = set_line(text, name, value, optional=True)
            answers[name] = value
    return text, answers


def known_boards():
    try:
        with urllib.request.urlopen(BOARDS.format(REPO), timeout=10) as r:
            return json.load(r)
    except Exception:
        return None


# ---- main ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("zip", nargs="?", help="base image zip (default: fxos-base.zip here, else the latest release)")
    ap.add_argument("--port", help="the board's serial port, e.g. COM5 (default: the first one found)")
    ap.add_argument("--secrets", help="secrets file whose values are the defaults "
                                      "(default: fxos-secrets.py or secrets.py next to this script)")
    args = ap.parse_args()

    if importlib.util.find_spec("mpremote") is None:
        die("mpremote isn't installed. Run:\n    {} -m pip install mpremote\nthen this again."
            .format("py" if os.name == "nt" else "python3"))

    files = load_zip(args.zip)
    print("""
Plug the board in by USB and close Thonny.
If FXOS is already on this board, put it in safe mode first: right after it powers on, while
its number shows on the outputs, hold Boot until the number stays lit.""")
    input("Press Enter when ready...")

    has_main, has_device, has_secrets, current = probe(args.port)
    if has_main:
        print("This board already has a main.py: it will be replaced by FXOS's loader.")

    # config/device.py
    write = {}
    if has_device and current not in (None, "None") and yes(
            "It's already board {}. Keep that number and channel?".format(current)):
        pass
    else:
        boards = known_boards()
        if boards:
            print("Boards in boards.json:", ", ".join("{} = {}".format(k, v) for k, v in
                                                       sorted(boards.items(), key=lambda kv: int(kv[0]))))
        number = int(ask("Board number (1-63)", check=lambda v: v.isdigit() and 1 <= int(v) <= 63))
        if boards is not None and str(number) not in boards:
            print("  Note: {} isn't in boards.json yet. Add it and push, or the board will only "
                  "run its base image.".format(number))
        channel = ask("Update channel (branch to follow)", "main")
        write["config/device.py"] = device_py(files["config/device.py"].decode(), number, channel)

    # config/secrets.py
    source = find_secrets(args.secrets)
    if has_secrets and not args.secrets and yes("It already has config/secrets.py. Keep it?"):
        pass
    else:
        defaults = read_secrets(source) if source else {}
        if source:
            print("Defaults from", source)
        text, answers = secrets_py(files["config/secrets.py"].decode(), defaults)
        write["config/secrets.py"] = text
        save = source or os.path.join(HERE, DEFAULT_SECRETS[0])
        if any(answers.get(k) != v for k, v in defaults.items()) or not source:
            if yes("Save these as the defaults for the next board? ({}, includes passwords)".format(
                    save), default=False):
                with open(save, "w") as f:
                    f.write(text)

    # Everything but the config templates, then the config we just wrote
    with tempfile.TemporaryDirectory() as tmp:
        commands = [["exec", MKDIRS]]
        todo = {n: d for n, d in files.items() if n not in CONFIG}
        todo.update({n: t.encode() for n, t in write.items()})
        # main.py last: if the copy stops part-way, the board doesn't boot a half-installed loader
        for i, (name, data) in enumerate(sorted(todo.items(), key=lambda kv: (kv[0] == "main.py", kv[0]))):
            local = os.path.join(tmp, str(i))
            with open(local, "wb") as f:
                f.write(data)
            commands.append(["fs", "cp", local, ":" + name])
        commands.append(["reset"])
        print("\nCopying {} files...".format(len(todo)))
        mpremote(args.port, *commands)

    print("""
Done. The board is restarting: it shows its number, joins Wi-Fi, downloads the rest of FXOS
from GitHub, restarts once more and starts. Its first boot can take a minute.""")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        die("Stopped.")
