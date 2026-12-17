#!/usr/bin/env python3
"""
Put FXOS on a Tiny FX W. This file is the only download: plug the board in by USB and run

    py install.py                       Windows (python3 on Mac/Linux)

It installs mpremote if needed, flashes Pimoroni's latest Tiny FX W firmware if the board's is
missing or too old, downloads the latest FXOS base image, asks for the board's number and
Wi-Fi/MQTT, writes config/device.py and config/secrets.py, copies it all on and restarts the
board. On power-on the board downloads the rest of FXOS from GitHub. Close Thonny first: only
one program can use the board's USB port at a time.

Wi-Fi/MQTT defaults: put a secrets file next to this script, named fxos-secrets.py (or
secrets.py), with the same lines as config/secrets.py (WIFI_SSID = "...", and so on). Its
values are offered as the defaults, so Enter accepts each one. --secrets picks another file.
With no such file, it offers to save what you type as fxos-secrets.py for the next board.

    py install.py --secrets my.py       take the Wi-Fi/MQTT defaults from this file
    py install.py --port COM5           if more than one board is plugged in
    py install.py --flash               flash the firmware even if the board's is new enough
    py install.py --firmware x.uf2      flash this .uf2 instead of downloading the latest
    py install.py fxos-base.zip         use this base image instead of the latest release
"""

import argparse
import ast
import importlib
import importlib.util
import io
import json
import os
import re
import string
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

REPO = "OwenTourlamain/fxos"          # filled in by tools/fxos_base.py when a release is built
LATEST = "https://github.com/{}/releases/latest/download/fxos-base.zip"
BOARDS = "https://raw.githubusercontent.com/{}/main/boards.json"
FIRMWARE_RELEASES = "https://api.github.com/repos/pimoroni/picofx/releases/latest"
FIRMWARE_LATEST = "https://github.com/pimoroni/picofx/releases/latest"     # redirects to .../tag/<tag>
FIRMWARE_URL = ("https://github.com/pimoroni/picofx/releases/download/{tag}/"
                "tiny_fx_w-v{version}-pimoroni-micropython-with-libs-and-examples.uf2")
FIRMWARE_ASSET = re.compile(r"^tiny_fx_w-v[\d.]+-pimoroni-micropython-with-libs.*\.uf2$")
RP2_VID = 0x2E8A                      # Raspberry Pi: every RP2040 board running MicroPython
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SECRETS = ("fxos-secrets.py", "secrets.py")      # looked for next to this script
CONFIG = ("config/device.py", "config/secrets.py")
MARK = "@@fxos@@"
PARKED = "main.py.fxos-install"       # the board's main.py while we work, so nothing starts

parked_on = None                      # port whose main.py is parked, to put back if we stop


def die(msg):
    unpark()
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


def wait_for(test, seconds):
    end = time.time() + seconds
    while time.time() < end:
        found = test()
        if found:
            return found
        time.sleep(0.5)
    return None


def download(url, what):
    print("Downloading", what)
    req = urllib.request.Request(url, headers={"User-Agent": "fxos-install"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


# ---- mpremote ------------------------------------------------------------------------
def ensure_mpremote():
    if importlib.util.find_spec("mpremote"):
        return
    print("Installing mpremote (talks to the board over USB)...")
    for extra in ([], ["--user"]):
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "mpremote"] + extra)
        importlib.invalidate_caches()
        if r.returncode == 0 and importlib.util.find_spec("mpremote"):
            return
    die("Couldn't install mpremote. Try:  {} -m pip install mpremote".format(
        "py" if os.name == "nt" else "python3"))


def mpremote(port, *commands, capture=False, check=True, timeout=None):
    """Run one mpremote session; commands are lists of words, joined with mpremote's `+`."""
    args = [sys.executable, "-m", "mpremote", "connect", port]
    for c in commands:
        args += ["+"] + list(c)
    try:
        r = subprocess.run(args, capture_output=capture, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        if check:
            die("The board stopped answering. Unplug it, plug it back in and run this again.")
        return None
    if r.returncode != 0 and check:
        if capture:
            print(r.stdout + r.stderr)
        die("mpremote failed. Is Thonny closed? Unplug the board, plug it back in and try again.")
    return r.stdout if capture else None


def restart(port, script):
    """Run a script that restarts the board. The USB port vanishes under mpremote as it does,
    which it reports as a (harmless) error, so don't wait for output and don't show it."""
    mpremote(port, ["exec", "--no-follow", script], capture=True, check=False, timeout=20)


# ---- finding the board ---------------------------------------------------------------
def boards_on_usb():
    from serial.tools import list_ports
    return sorted(p.device for p in list_ports.comports() if p.vid == RP2_VID)


def uf2_drives(extra=None):
    """Mounted RP2040 bootloader drives (RPI-RP2): they hold an INFO_UF2.TXT."""
    places = [extra] if extra else []
    if os.name == "nt":
        places += ["{}:\\".format(d) for d in string.ascii_uppercase[2:]]
    else:
        user = os.environ.get("USER", "")
        places += ["/Volumes/RPI-RP2", "/media/{}/RPI-RP2".format(user),
                   "/run/media/{}/RPI-RP2".format(user), "/media/RPI-RP2", "/mnt/RPI-RP2"]
    found = []
    for place in places:
        try:
            with open(os.path.join(place, "INFO_UF2.TXT")) as f:
                if "RP2" in f.read():
                    found.append(place)
        except OSError:
            pass
    return found


def pick(ports):
    if len(ports) == 1:
        return ports[0]
    print("More than one board is plugged in:", ", ".join(ports))
    return ask("Which port", ports[0], check=lambda p: p in ports)


def find_board(args):
    """The board's serial port, or None if it's sitting in its bootloader (no MicroPython)."""
    if args.port:
        return args.port
    if not boards_on_usb() and not uf2_drives(args.drive):
        print("Plug the board in by USB (and close Thonny)...")
        if not wait_for(lambda: boards_on_usb() or uf2_drives(args.drive), 120):
            die("No board found. Try another USB cable (some only charge), then run this again.")
        time.sleep(1)
    ports = boards_on_usb()
    return pick(ports) if ports else None


def wait_for_port(args, seconds=60):
    if args.port:
        port = args.port if wait_for(lambda: args.port in boards_on_usb(), seconds) else None
    else:
        ports = wait_for(boards_on_usb, seconds)
        port = pick(ports) if ports else None
    if not port:
        die("The board didn't come back on USB. Unplug it, plug it back in and run this again.")
    time.sleep(2)                     # let MicroPython finish starting
    return port


PARK = """
import os, machine
try:
    os.rename('main.py', '{p}')
except OSError:
    pass
machine.reset()
""".replace("{p}", PARKED)

UNPARK = """
import os
try:
    os.stat('main.py')
except OSError:
    try:
        os.rename('{p}', 'main.py')
    except OSError:
        pass
""".replace("{p}", PARKED)


def park(port, args):
    """Move main.py aside and restart, so nothing (FXOS, its watchdog) runs while we work."""
    global parked_on
    print("Stopping whatever the board is running...")
    restart(port, PARK)
    parked_on = port
    time.sleep(1)
    return wait_for_port(args, 30)


def unpark():
    """If we stop part-way, put the board's own main.py back."""
    global parked_on
    if parked_on:
        port, parked_on = parked_on, None
        mpremote(port, ["exec", UNPARK], capture=True, check=False, timeout=20)


PROBE = r"""
import os, json
def read(p):
    try:
        with open(p) as f:
            return f.read()
    except OSError:
        return None
n = None
try:
    from config import device
    n = device.BOARD_ID
except Exception:
    pass
missing = []
for name, test in (('picofx 1.2', 'from picofx import ease'),
                   ('tiny_fx.boot_taps', 'from tiny_fx import TinyFX; TinyFX.boot_taps'),
                   ('timing', 'import timing')):
    try:
        exec(test)
    except Exception:
        missing.append(name)
# Anything FXOS doesn't use, e.g. a hand-copied older setup's scenes/ and sounds/: it takes
# flash the first update needs
KEEP = ('main.py', 'fxboot.py', 'config', 'fxos', 'lib', 'board', '.ota', '{parked}')
leftovers = [p for p in sorted(os.listdir('/')) if p not in KEEP]
leftovers += ['config/' + p for p in sorted(os.listdir('config')) if p.endswith('.py')
              and p not in ('__init__.py', 'device.py', 'secrets.py')] if 'config' in os.listdir('/') else []
st = os.statvfs('/')
print('{m}' + json.dumps({'device': read('config/device.py'), 'secrets': read('config/secrets.py'),
      'number': n, 'missing': missing, 'firmware': os.uname().version, 'leftovers': leftovers,
      'free': st[0] * st[3], 'size': st[0] * st[2]}))
""".replace("{m}", MARK).replace("{parked}", PARKED)

REMOVE = """
import os
def rm(p):
    try:
        if os.stat(p)[0] & 0x4000:
            for q in os.listdir(p):
                rm(p + '/' + q)
            os.rmdir(p)
        else:
            os.remove(p)
    except OSError:
        pass
for p in {paths!r}:
    rm(p)
"""


def probe(port):
    out = mpremote(port, ["exec", PROBE], capture=True, timeout=30)
    for line in out.splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    die("Couldn't read the board:\n" + out)


# ---- firmware ------------------------------------------------------------------------
def latest_firmware():
    try:
        release = json.loads(download(FIRMWARE_RELEASES, "the list of Pimoroni's firmware releases"))
    except Exception:
        # GitHub's API limits how often one address may ask: fall back on the release page,
        # whose address gives the tag, and Pimoroni's file naming
        with urllib.request.urlopen(FIRMWARE_LATEST, timeout=30) as r:
            tag = r.geturl().rstrip("/").rsplit("/", 1)[-1]
        url = FIRMWARE_URL.format(tag=tag, version=tag.lstrip("v"))
        return url.rsplit("/", 1)[-1], url
    assets = [a for a in release.get("assets", []) if FIRMWARE_ASSET.match(a["name"])]
    if not assets:
        die("Couldn't find a Tiny FX W firmware in Pimoroni's latest release ({}). Download "
            "tiny_fx_w-...-with-libs-and-examples.uf2 from https://github.com/pimoroni/picofx/releases "
            "and run:  py install.py --firmware <that file>".format(release.get("tag_name")))
    asset = min(assets, key=lambda a: len(a["name"]))         # with-libs over with-libs-and-examples
    return asset["name"], asset["browser_download_url"]


def flash(port, args):
    """Put the board in its bootloader, copy the firmware on, wait for it to come back."""
    if args.firmware:
        name = os.path.basename(args.firmware)
        with open(args.firmware, "rb") as f:
            data = f.read()
    else:
        name, url = latest_firmware()
        data = download(url, name)
    if port:
        restart(port, "import machine; machine.bootloader()")
    drive = wait_for(lambda: uf2_drives(args.drive), 20)
    if not drive:
        print("""
The board didn't switch to its bootloader by itself. Do it by hand:
  unplug it, hold the Boot button, plug it back in, then let go.""")
        drive = wait_for(lambda: uf2_drives(args.drive), 180)
        if not drive:
            die("No RPI-RP2 drive appeared. If it's mounted somewhere unusual, pass --drive <path>.")
    print("Flashing {} onto {} (about a minute)...".format(name, drive[0]))
    try:
        with open(os.path.join(drive[0], "firmware.uf2"), "wb") as f:
            f.write(data)
    except OSError:
        pass                          # the drive can vanish as the last block lands
    return wait_for_port(args, 120)


# ---- the base image ------------------------------------------------------------------
def load_zip(path):
    if path:
        with open(path, "rb") as f:
            data = f.read()
    else:
        data = download(LATEST.format(REPO), "the latest FXOS base image")
    z = zipfile.ZipFile(io.BytesIO(data))
    files = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
    for need in ("main.py", "fxboot.py", "fxos/ota.py") + CONFIG:
        if need not in files:
            die("{} isn't an FXOS base image (no {})".format(path or "The download", need))
    print("Base image:", z.comment.decode(errors="replace") or "fxos-base.zip")
    return files


MKDIRS = """
import os, json
for d in {dirs!r}:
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

CLEANUP = """
import os
try:
    os.remove('{p}')
except OSError:
    pass
""".replace("{p}", PARKED)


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


def parse_values(text, name="secrets"):
    """NAME = value lines from a config file, read without running it."""
    values = {}
    for node in ast.parse(text, name).body:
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
    blank = parse_values(template)
    answers = {}
    for name, prompt, required, hide in SECRETS:
        default = defaults.get(name, blank.get(name) or (None if required else ""))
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
        return json.loads(download(BOARDS.format(REPO), "the board list"))
    except Exception:
        return None


# ---- main ----------------------------------------------------------------------------
def main():
    global parked_on
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("zip", nargs="?", help="base image zip (default: download the latest release)")
    ap.add_argument("--port", help="the board's serial port, e.g. COM5 (default: the one found)")
    ap.add_argument("--secrets", help="secrets file whose values are the defaults "
                                      "(default: fxos-secrets.py or secrets.py next to this script)")
    ap.add_argument("--flash", action="store_true", help="flash the firmware even if it's new enough")
    ap.add_argument("--firmware", help="a Tiny FX W .uf2 to flash instead of downloading the latest")
    ap.add_argument("--drive", help="where the board's RPI-RP2 drive mounts, if it isn't found")
    args = ap.parse_args()

    ensure_mpremote()
    files = load_zip(args.zip)
    template_secrets = files["config/secrets.py"].decode()

    # 1. The board, with nothing running on it
    port = find_board(args)
    board = {"device": None, "secrets": None, "number": None, "missing": ["MicroPython"]}
    if port:
        port = park(port, args)
        board = probe(port)
        print("Board on {}: {}".format(port, board["firmware"]))

    # 2. Firmware
    if board["missing"] or args.flash or args.firmware:
        if board["missing"]:
            print("\nThis board's firmware is missing what FXOS needs: {}.".format(", ".join(board["missing"])))
        if not yes("Flash Pimoroni's latest Tiny FX W firmware? (replaces everything on the board; "
                   "its FXOS settings are kept)"):
            die("FXOS can't run without it. Nothing was installed.")
        parked_on = None              # flashing may wipe the parked main.py anyway
        port = flash(port, args)
        port = park(port, args)       # a fresh firmware's own main.py, if any
        after = probe(port)
        print("Board on {}: {}".format(port, after["firmware"]))
        if after["missing"]:
            die("The new firmware still lacks {}. Try --firmware with a .uf2 from "
                "https://github.com/pimoroni/picofx/releases".format(", ".join(after["missing"])))

    # 2b. Leftovers from an older setup (e.g. the prototype's scenes/ and sounds/)
    if port:
        now = probe(port)
        if now.get("leftovers"):
            print("\nThe board has files FXOS doesn't use, probably from an older setup:\n  "
                  + "\n  ".join(now["leftovers"])
                  + "\n({} KB free of {} KB; FXOS downloads its scenes and sounds into that space)".format(
                      now["free"] // 1024, now["size"] // 1024))
            if yes("Remove them?"):
                mpremote(port, ["exec", REMOVE.replace("{paths!r}", repr(tuple(now["leftovers"])))])

    # 3. config/device.py (always written: flashing may have wiped the board)
    write = {}
    if board["device"] and board["number"] is not None and yes(
            "It's board {}. Keep that number and channel?".format(board["number"])):
        write["config/device.py"] = board["device"]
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

    # 4. config/secrets.py
    source = find_secrets(args.secrets)
    if board["secrets"] and not args.secrets and yes("It already has Wi-Fi/MQTT settings. Keep them?"):
        write["config/secrets.py"] = board["secrets"]
    else:
        defaults = {}
        if source:
            with open(source) as f:
                defaults = parse_values(f.read(), source)
            print("Defaults from", source)
        text, answers = secrets_py(template_secrets, defaults)
        write["config/secrets.py"] = text
        # No defaults file yet, and something other than the template's values: offer to keep them
        blank = parse_values(template_secrets)
        if not source and any(v != blank.get(k, "") for k, v in answers.items()):
            save = os.path.join(HERE, DEFAULT_SECRETS[0])
            if yes("Save these as the defaults for the next board? ({}, includes passwords)".format(save)):
                with open(save, "w") as f:
                    f.write(text)

    # 5. Copy: the base image, our config, main.py last (so a half-done copy doesn't boot)
    with tempfile.TemporaryDirectory() as tmp:
        todo = {n: d for n, d in files.items() if n not in CONFIG}
        dirs = sorted({"/".join(n.split("/")[:i]) for n in todo for i in range(1, n.count("/") + 1)})
        commands = [["exec", MKDIRS.replace("{dirs!r}", repr(tuple(dirs)))]]
        todo.update({n: t.encode() for n, t in write.items()})
        for i, (name, data) in enumerate(sorted(todo.items(), key=lambda kv: (kv[0] == "main.py", kv[0]))):
            local = os.path.join(tmp, str(i))
            with open(local, "wb") as f:
                f.write(data)
            commands.append(["fs", "cp", local, ":" + name])
        commands += [["exec", CLEANUP], ["reset"]]
        print("\nCopying {} files...".format(len(todo)))
        mpremote(port, *commands)
    parked_on = None

    print("""
Done. The board is restarting: it shows its number, joins Wi-Fi, downloads the rest of FXOS
from GitHub, restarts once more and starts. Its first boot can take a minute.""")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        die("Stopped.")
    finally:
        unpark()                      # stopped part-way, by an error or EOF: put main.py back
