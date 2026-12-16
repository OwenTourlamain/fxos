#!/usr/bin/env python3
"""
Put FXOS on a Tiny FX W in one go: copies the base image over USB, asks for the board's number
and secrets, writes config/device.py and config/secrets.py, then restarts the board. On power-on
the board downloads the rest of its files from GitHub.

    py install.py                       Windows (python3 on Mac/Linux)
    py install.py fxos-base.zip         use this zip instead of the latest release
    py install.py --secrets my.py       reuse a secrets.py from your PC instead of typing it in
    py install.py --port COM5           if more than one board is plugged in

Needs Python 3 and mpremote (`py -m pip install mpremote`). Close Thonny first: only one
program can use the board's USB port at a time. The board needs MicroPython already on it.
"""

import argparse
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
SAVED_SECRETS = os.path.join(HERE, "fxos-secrets.py")
CONFIG = ("config/device.py", "config/secrets.py")
MARK = "@@fxos@@"


def die(msg):
    print("\n" + msg)
    sys.exit(1)


def ask(prompt, default=None, check=None):
    while True:
        shown = " [{}]".format(default) if default not in (None, "") else ""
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
print('{m}', has('main.py'), has('config/device.py'), has('config/secrets.py'), n)
""".replace("{m}", MARK)


def probe(port):
    out = mpremote(port, ["exec", PROBE], capture=True)
    for line in out.splitlines():
        if line.startswith(MARK):
            main, device, secrets, number = line.split()[1:5]
            return main == "1", device == "1", secrets == "1", number
    die("Couldn't read the board:\n" + out)


MKDIRS = """
import os
for d in ('config', 'fxos'):
    try:
        os.mkdir(d)
    except OSError:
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


def secrets_py(template):
    print("\nWi-Fi and MQTT (the same for every board in the house):")
    text = template
    url = re.search(r'^OTA_URL = "(.*)"$', template, re.M)
    for name, prompt, default in (
            ("WIFI_SSID", "Wi-Fi name", None),
            ("WIFI_PASSWORD", "Wi-Fi password", None),
            ("MQTT_HOST", "MQTT broker (Home Assistant's IP)", None),
            ("MQTT_USER", "MQTT user", ""),
            ("MQTT_PASSWORD", "MQTT password", ""),
            ("OTA_URL", "Update URL", url.group(1) if url else None)):
        text = set_line(text, name, ask(prompt, default, check=bool if default is None else None))
    key = ask("OTA signing key (FXOS_OTA_KEY; blank if you don't use one)", "")
    if key:
        text = set_line(text, "OTA_KEY", key, optional=True)
    return text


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
    ap.add_argument("--secrets", help="a secrets.py on this PC to copy on, instead of asking")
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
    if args.secrets:
        with open(args.secrets) as f:
            write["config/secrets.py"] = f.read()
    elif has_secrets and yes("It already has config/secrets.py. Keep it?"):
        pass
    elif os.path.exists(SAVED_SECRETS) and yes("Use the Wi-Fi/MQTT settings saved in {}?".format(
            os.path.basename(SAVED_SECRETS))):
        with open(SAVED_SECRETS) as f:
            write["config/secrets.py"] = f.read()
    else:
        write["config/secrets.py"] = secrets_py(files["config/secrets.py"].decode())
        if yes("Save these on this PC for the next board? (as {}, includes passwords)".format(
                os.path.basename(SAVED_SECRETS)), default=False):
            with open(SAVED_SECRETS, "w") as f:
                f.write(write["config/secrets.py"])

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
