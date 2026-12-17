#!/usr/bin/env python3
"""
Build the base image: the few files a new board needs before OTA can take over, as a zip laid
out exactly like the board's filesystem, plus the installer that copies it on.

    python tools/fxos_base.py --repo-name OwenTourlamain/fxos --out dist

writes
    dist/fxos-base.zip   main.py, fxboot.py               stage-0 loader (USB only, never OTA'd)
                         fxos/__init__.py, fxos/ota.py    stage-1, so the board can fetch the rest
                         lib/umqtt/simple.py              MQTT client, not in Pimoroni's firmware
                         config/__init__.py
                         config/device.py                 template: BOARD_ID, OTA_CHANNEL
                         config/secrets.py                template: Wi-Fi, MQTT, OTA_URL filled in
    dist/install.py      the installer, the only file a user needs: flashes firmware if needed,
                         fetches the latest zip, asks for the number and secrets (mpremote)

The GitHub Action (.github/workflows/release.yml) runs this for every published release and
attaches both files to it.
"""

import argparse
import os
import re
import sys
import zipfile

# zip path -> repo path
FILES = (
    ("main.py", "loader/main.py"),
    ("fxboot.py", "loader/fxboot.py"),
    ("fxos/__init__.py", "fxos/__init__.py"),
    ("fxos/ota.py", "fxos/ota.py"),
    ("lib/umqtt/simple.py", "lib/umqtt/simple.py"),     # Pimoroni's firmware 1.2.2 lacks it
    ("config/__init__.py", "loader/config/__init__.py"),
    ("config/device.py", "loader/config/device.py"),
    ("config/secrets.py", "loader/config/secrets.example.py"),
)
STAMP = "2026-01-01 00:00:00"   # fixed timestamps: the same sources give the same zip


def read(root, rel):
    with open(os.path.join(root, rel), "rb") as f:
        return f.read()


def ota_url(repo_name):
    return "https://raw.githubusercontent.com/{}/ota".format(repo_name)


def fill_secrets(text, repo_name):
    """Point the template's OTA_URL at this repo's `ota` branch."""
    new, n = re.subn(rb'^OTA_URL = ".*"$', 'OTA_URL = "{}"'.format(ota_url(repo_name)).encode(),
                     text, count=1, flags=re.M)
    if n != 1:
        sys.exit("loader/config/secrets.example.py: no OTA_URL line to fill in")
    return new


def build(root, repo_name, out, version):
    os.makedirs(out, exist_ok=True)
    zpath = os.path.join(out, "fxos-base.zip")
    stamp = tuple(int(x) for x in re.split("[- :]", STAMP))
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for dest, src in FILES:
            data = read(root, src)
            if dest == "config/secrets.py":
                data = fill_secrets(data, repo_name)
            info = zipfile.ZipInfo(dest, stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
        if version:
            z.comment = "FXOS base image {}".format(version).encode()

    installer = read(root, "tools/install.py").decode()
    installer, n = re.subn(r'^REPO = "[^"]*"', 'REPO = "{}"'.format(repo_name), installer, count=1, flags=re.M)
    if n != 1:
        sys.exit("tools/install.py: no REPO line to fill in")
    with open(os.path.join(out, "install.py"), "w", newline="\n") as f:
        f.write(installer)
    print("wrote {} ({} files) and {}".format(zpath, len(FILES), os.path.join(out, "install.py")))
    return zpath


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".", help="repo root (default: .)")
    ap.add_argument("--repo-name", default="OwenTourlamain/fxos", help="owner/name on GitHub, for OTA_URL")
    ap.add_argument("--version", default="", help="label stored in the zip's comment, e.g. the tag")
    ap.add_argument("--out", default="dist", help="output folder (default: dist)")
    args = ap.parse_args()
    build(args.repo, args.repo_name, args.out, args.version)


if __name__ == "__main__":
    main()
