#!/usr/bin/env python3
"""
Build the OTA manifests: one board-<number>.json (and .sig) per board in boards.json.

boards.json maps each board's number (BOARD_ID in the board's config/device.py) to its folder
in boards/, e.g. {"1": "sanctum", "2": "bugle"}. Renaming a folder only means editing this file.

    python tools/fxos_build.py --base https://raw.githubusercontent.com/<you>/fxos/<commit>/ --out dist

What each board gets, as repo path -> board path:
    fxos/**            -> fxos/**       platform code, the same on every board (incl. fxos/ota.py)
    lib/**             -> lib/**        third-party libraries
    boards/<board>/**  -> board/**      this diorama's config, scenes and sounds
Never shipped: loader/ (main.py, fxboot.py go on by USB, once), README/markdown, __pycache__,
dotfiles. Paths fxboot protects (config/secrets.py, config/device.py, ...) are refused.

The version is a hash of the board's file list, so a board whose files didn't change keeps
its version and doesn't update. --base should name a commit (not a branch), so the files a
manifest points to never change under it.
Set FXOS_OTA_KEY to sign manifests (boards with OTA_KEY in config/secrets.py require it).
"""

import argparse
import hashlib
import hmac
import json
import os
import sys

SHARED = ("fxos", "lib")
PROTECTED = ("main.py", "fxboot.py", "config/secrets.py", "config/device.py")
SKIP_DIRS = ("__pycache__",)
SKIP_EXT = (".md", ".pyc")


def walk(root, rel):
    """Yield repo-relative paths of shippable files under root/rel."""
    top = os.path.join(root, rel)
    for dirpath, dirnames, filenames in os.walk(top):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS)
        for name in sorted(filenames):
            if name.startswith(".") or name.endswith(SKIP_EXT):
                continue
            yield os.path.relpath(os.path.join(dirpath, name), root).replace(os.sep, "/")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def board_files(root, board):
    """{board path: repo path} for one board. A board file wins over a shared one."""
    out = {}
    for top in SHARED:
        for src in walk(root, top):
            out[src] = src
    prefix = "boards/{}/".format(board)
    for src in walk(root, prefix.rstrip("/")):
        out["board/" + src[len(prefix):]] = src
    for dest in out:
        if dest in PROTECTED or dest.startswith(".ota") or ".." in dest.split("/"):
            sys.exit("refusing to ship {} (protected on the board)".format(dest))
    return out


def manifest(root, board_id, board, base, source):
    files = {}
    for dest, src in sorted(board_files(root, board).items()):
        path = os.path.join(root, src)
        files[dest] = {"sha256": sha256(path), "size": os.path.getsize(path), "src": src}
    listing = "".join("{} {}\n".format(p, f["sha256"]) for p, f in sorted(files.items()))
    version = hashlib.sha256(listing.encode()).hexdigest()[:12]
    return {"format": 1, "board": board_id, "name": board, "version": version, "source": source,
            "base": base if base.endswith("/") else base + "/", "files": files}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".", help="repo root (default: .)")
    ap.add_argument("--out", default="dist", help="where to write <board>.json (default: dist)")
    ap.add_argument("--base", required=True, help="URL the files are fetched from, ending at the repo root")
    ap.add_argument("--source", default="", help="label shown on the board, e.g. the commit")
    args = ap.parse_args()

    registry = os.path.join(args.repo, "boards.json")
    if not os.path.exists(registry):
        print("No boards.json: nothing to build")
        return
    with open(registry) as f:
        ids = json.load(f)
    boards = []
    for number, folder in sorted(ids.items(), key=lambda kv: int(kv[0])):
        if not number.isdigit() or not 1 <= int(number) <= 63:
            sys.exit("boards.json: board numbers are 1-63 (6 outputs in binary), not {!r}".format(number))
        if not os.path.isdir(os.path.join(args.repo, "boards", folder)):
            # Skipped, not fatal: that board simply keeps what it has
            print("warning: board {} is {!r} in boards.json, but there's no boards/{}/: skipped".format(
                number, folder, folder))
            continue
        boards.append((int(number), folder))
    folders = [f for _, f in boards]
    if len(set(folders)) != len(folders):
        sys.exit("boards.json: a folder is listed under two numbers")
    if os.path.isdir(os.path.join(args.repo, "boards")):
        for d in sorted(os.listdir(os.path.join(args.repo, "boards"))):
            if os.path.isdir(os.path.join(args.repo, "boards", d)) and d not in folders:
                print("warning: boards/{}/ has no number in boards.json, so no board gets it".format(d))
    key = os.environ.get("FXOS_OTA_KEY", "")
    os.makedirs(args.out, exist_ok=True)
    for number, board in boards:
        m = manifest(args.repo, number, board, args.base, args.source)
        raw = json.dumps(m, indent=1, sort_keys=True).encode()
        path = os.path.join(args.out, "board-{}.json".format(number))
        with open(path, "wb") as f:
            f.write(raw)
        if key:
            with open(path + ".sig", "w") as f:
                f.write(hmac.new(key.encode(), raw, hashlib.sha256).hexdigest() + "\n")
        total = sum(f["size"] for f in m["files"].values())
        print("board {} ({}): version {}, {} files, {:.1f} KB{}".format(
            number, board, m["version"], len(m["files"]), total / 1024, ", signed" if key else ""))


if __name__ == "__main__":
    main()
