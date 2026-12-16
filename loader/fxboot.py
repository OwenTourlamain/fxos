"""
fxboot - stage-0 loader. The one file OTA never touches.

    /main.py:   import fxboot; fxboot.main()

Every boot:
  1. Hold the Boot button during the first 1.5 s for safe mode: nothing runs, REPL only.
  2. Finish an update that a power cut interrupted (the journal), or roll back an update
     that hasn't proved itself after MAX_TRIAL_BOOTS boots.
  3. Run stage-1 (fxos/ota.py, updated over the air like any platform file). It checks the
     board's manifest and, if anything changed, downloads it and calls commit().
  4. Run the runtime: `from fxos import runtime; runtime.run()`.

A new update starts on trial, and has to prove two things before it's kept:
  - the runtime works: it calls mark_good() once it has run cleanly for a while;
  - the new stage-1 can still update: it fetched and checked the manifest ("proven").
Until both, a crash (stage-1 or runtime), or MAX_TRIAL_BOOTS boots without the runtime
reporting good, puts the previous files back and marks that version bad so it isn't
downloaded again. A Wi-Fi outage only delays the stage-1 proof; it never causes a rollback.

Keep this file small and boring: a bug here can only be fixed with a USB cable.
State lives in /.ota (state.json, journal.json, stage/, backup/). The format is frozen.
"""

import json
import os
import sys
import time

import machine

OTA = ".ota"
STATE = OTA + "/state.json"
JOURNAL = OTA + "/journal.json"
STAGE = OTA + "/stage/"
BACKUP = OTA + "/backup/"
MAX_TRIAL_BOOTS = 3
# Never written by an update: the loader, and this board's own identity and secrets
PROTECTED = ("main.py", "fxboot.py", "config/secrets.py", "config/device.py")

_last_check = "not run"


# ---- files -------------------------------------------------------------------
def exists(path):
    try:
        os.stat(path)
        return True
    except OSError:
        return False


def _is_dir(path):
    try:
        return os.stat(path)[0] & 0x4000 != 0
    except OSError:
        return False


def makedirs(path):
    """Make every folder on the way to path (a folder path, no trailing slash needed)."""
    so_far = ""
    for part in path.split("/"):
        if not part:
            continue
        so_far = so_far + "/" + part if so_far else part
        if not exists(so_far):
            os.mkdir(so_far)


def _parent(path):
    i = path.rfind("/")
    return path[:i] if i > 0 else ""


def move(src, dst):
    """Rename, making dst's folder first. Replaces dst in one step if it exists (LittleFS does)."""
    makedirs(_parent(dst))
    os.rename(src, dst)


def rmtree(path):
    path = path.rstrip("/")
    if not exists(path):
        return
    if _is_dir(path):
        for name in os.listdir(path):
            rmtree(path + "/" + name)
        os.rmdir(path)
    else:
        os.remove(path)


def _read(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(path, data):
    """Write JSON so a power cut leaves either the old file or the new one."""
    makedirs(_parent(path))
    with open(path + ".tmp", "w") as f:
        json.dump(data, f)
    move(path + ".tmp", path)


def safe_path(path):
    """True for a relative path an update may write."""
    return (bool(path) and not path.startswith("/") and ".." not in path.split("/")
            and not path.startswith(OTA) and path not in PROTECTED)


# ---- state -------------------------------------------------------------------
def state():
    """{"version": str|None, "files": {path: sha256}, "trial": dict|None, "bad": [versions]}"""
    s = _read(STATE, None) or {}
    s.setdefault("version", None)
    s.setdefault("files", {})
    s.setdefault("trial", None)
    s.setdefault("bad", [])
    return s


def status():
    """For HA diagnostics: what's installed and how the last check went."""
    s = state()
    board = None
    try:
        from config import device
        board = getattr(device, "BOARD", None)
    except ImportError:
        pass
    return {"version": s["version"], "board": board, "trial": s["trial"] is not None,
            "last_check": _last_check}


def report(result):
    """Stage-1 tells stage-0 how its check went (shown by status())."""
    global _last_check
    _last_check = result


def mark_good():
    """The runtime calls this once it has run cleanly. Harmless to call again."""
    return _prove("runtime_ok")


def _prove(what):
    """Note one of the trial's two proofs; keep the update once it has both."""
    s = state()
    t = s["trial"]
    if t is None:
        return True
    if not t.get(what):
        t[what] = True
        if t.get("runtime_ok") and t.get("ota_ok"):
            print("fxboot: version", s["version"], "is good")
            s["trial"] = None
            _write(STATE, s)
            rmtree(BACKUP)
            return True
        _write(STATE, s)
    return False


def adopt(version, files):
    """Record a new version whose files are already all in place (nothing to download)."""
    s = state()
    s["version"] = version
    s["files"] = files
    _write(STATE, s)


# ---- committing and rolling back ---------------------------------------------
def commit(version, files, staged, remove):
    """
    Install an update stage-1 has downloaded and verified.
      version  the manifest's version
      files    {path: sha256}, the complete new file set
      staged   paths now waiting in .ota/stage/<path>
      remove   paths from the old set that the new one drops
    """
    s = state()
    if s["trial"] is not None:
        raise ValueError("an update is still on trial")
    for p in staged + remove:
        if not safe_path(p):
            raise ValueError("update may not write " + p)
    for p in staged:
        if not exists(STAGE + p):
            raise ValueError("not staged: " + p)
    rmtree(BACKUP)
    journal = {"version": version, "files": files,
               "added": [p for p in staged if not exists(p)],
               "replaced": [p for p in staged if exists(p)],
               "removed": [p for p in remove if exists(p)],
               "prev": {"version": s["version"], "files": s["files"]}}
    _write(JOURNAL, journal)
    _finish(journal)


def _finish(journal):
    """Move staged files into place. Safe to run again after a power cut."""
    for p in journal["replaced"]:
        if exists(STAGE + p):
            if exists(p) and not exists(BACKUP + p):
                move(p, BACKUP + p)
            move(STAGE + p, p)
    for p in journal["added"]:
        if exists(STAGE + p):
            move(STAGE + p, p)
    for p in journal["removed"]:
        if exists(p):
            move(p, BACKUP + p)
    s = state()
    s["version"] = journal["version"]
    s["files"] = journal["files"]
    s["trial"] = {"boots": 0, "added": journal["added"], "replaced": journal["replaced"],
                  "removed": journal["removed"], "prev": journal["prev"]}
    _write(STATE, s)
    os.remove(JOURNAL)
    rmtree(STAGE)
    print("fxboot: installed", journal["version"], "(on trial)")


def rollback(why):
    """Put the previous version's files back and remember this version as bad."""
    s = state()
    t = s["trial"]
    if t is None:
        return
    print("fxboot: rolling back", s["version"], "-", why)
    if not t.get("rollback"):
        t["rollback"] = True        # so a power cut mid-rollback finishes it next boot
        _write(STATE, s)
    for p in t["replaced"] + t["removed"]:
        if exists(BACKUP + p):
            move(BACKUP + p, p)
    for p in t["added"]:
        if exists(p):
            os.remove(p)
    if s["version"] and s["version"] not in s["bad"]:
        s["bad"] = (s["bad"] + [s["version"]])[-10:]
    s["version"] = t["prev"]["version"]
    s["files"] = t["prev"]["files"]
    s["trial"] = None
    _write(STATE, s)
    rmtree(BACKUP)
    rmtree(STAGE)


def recover():
    """Start-of-boot housekeeping: finish an interrupted install, count trial boots."""
    if exists(JOURNAL):
        journal = _read(JOURNAL, None)
        if journal is None:         # the journal itself was cut short: nothing moved yet
            os.remove(JOURNAL)
        else:
            print("fxboot: finishing an interrupted update")
            _finish(journal)
    s = state()
    if s["trial"] is not None and s["trial"].get("rollback"):
        rollback("finishing an interrupted rollback")
        return
    if s["trial"] is not None and not s["trial"].get("runtime_ok"):
        s["trial"]["boots"] += 1
        _write(STATE, s)
        if s["trial"]["boots"] > MAX_TRIAL_BOOTS:
            rollback("never reported good after {} boots".format(MAX_TRIAL_BOOTS))


# ---- boot --------------------------------------------------------------------
def _safe_mode():
    """Hold Boot during the first 1.5 s to stop here (for Thonny)."""
    try:
        import rp2
    except ImportError:
        return False
    end = time.ticks_add(time.ticks_ms(), 1500)
    while time.ticks_diff(end, time.ticks_ms()) > 0:
        if rp2.bootsel_button():
            print("fxboot: safe mode - nothing started")
            return True
        time.sleep_ms(20)
    return False


def _on_trial():
    return state()["trial"] is not None


def main():
    if _safe_mode():
        return
    try:
        recover()
    except Exception as e:          # never let housekeeping stop the diorama
        print("fxboot: recovery failed")
        sys.print_exception(e)

    try:
        from fxos import ota
        result = ota.run(sys.modules[__name__])
        report(result)
        print("fxboot: update check -", result)
        if result == "updated":
            machine.reset()
        if result == "proven":
            _prove("ota_ok")
    except KeyboardInterrupt:
        raise
    except Exception as e:
        report("error: {}".format(e))
        print("fxboot: stage-1 failed")
        sys.print_exception(e)
        if _on_trial():
            rollback("stage-1 crashed")
            machine.reset()

    try:
        from fxos import runtime
        runtime.run()
    except KeyboardInterrupt:
        raise
    except Exception as e:
        print("fxboot: runtime crashed")
        sys.print_exception(e)
        if _on_trial():
            rollback("runtime crashed")
        else:
            print("fxboot: restarting in 10 s (Ctrl+C to stop)")
            time.sleep(10)
        machine.reset()
