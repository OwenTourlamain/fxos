"""
End-to-end tests for fxboot + fxos/ota.py, run in the MicroPython unix port against a local
HTTP server. A "board" is a temp folder; machine.reset() exits with code 99.

    python3 tests/test_ota.py        (needs `micropython` on PATH)
"""
import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SHIMS = os.path.join(HERE, "shims")
WEB = tempfile.mkdtemp(prefix="fxos-web-")
REPO = os.path.join(WEB, "repo")
BOARD = None
PORT = None
RESET = 99


def serve():
    global PORT
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=WEB)
    http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    PORT = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


RUNTIME = '''
import fxboot
BEHAVIOUR = "{b}"
def run():
    print("runtime:", BEHAVIOUR, fxboot.status())
    if BEHAVIOUR == "crash":
        raise ValueError("boom")
    if BEHAVIOUR == "good":
        fxboot.mark_good()
    raise SystemExit(0)     # stands in for the forever loop (or a power cut, for "silent")
'''


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def publish(runtime="good", scenes=None, ota_src=None, key=None):
    """Make the repo say this, then build its manifest into WEB/ota/main/."""
    if os.path.exists(REPO):
        shutil.rmtree(REPO)
    os.makedirs(os.path.join(REPO, "fxos"))
    shutil.copy(os.path.join(ROOT, "fxos", "ota.py"), os.path.join(REPO, "fxos"))
    write(os.path.join(REPO, "fxos", "__init__.py"), "")
    write(os.path.join(REPO, "fxos", "runtime.py"), RUNTIME.format(b=runtime))
    if ota_src is not None:
        write(os.path.join(REPO, "fxos", "ota.py"), ota_src)
    write(os.path.join(REPO, "boards", "sanctum", "config.py"), 'DEVICE_NAME = "Sanctum"\n')
    for name, text in (scenes or {"resting": "A"}).items():
        write(os.path.join(REPO, "boards", "sanctum", "scenes", name + ".py"), text + "\n")
    write(os.path.join(REPO, "lib", "big.bin"), "x" * 5000)
    write(os.path.join(REPO, "boards.json"), '{"1": "sanctum"}')
    env = dict(os.environ)
    env.pop("FXOS_OTA_KEY", None)
    if key:
        env["FXOS_OTA_KEY"] = key
    out = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "fxos_build.py"), "--repo", REPO,
                          "--out", os.path.join(WEB, "ota", "main"),
                          "--base", "http://127.0.0.1:{}/repo/".format(PORT), "--source", "test"],
                         env=env, capture_output=True, text=True, check=True)
    return json.load(open(os.path.join(WEB, "ota", "main", "board-1.json")))["version"]


def new_board(url=None, key=None):
    global BOARD
    BOARD = tempfile.mkdtemp(prefix="fxos-board-")
    shutil.copy(os.path.join(ROOT, "loader", "main.py"), BOARD)
    shutil.copy(os.path.join(ROOT, "loader", "fxboot.py"), BOARD)
    secrets = 'OTA_URL = "{}"\n'.format(url or "http://127.0.0.1:{}/ota".format(PORT))
    if key:
        secrets += 'OTA_KEY = "{}"\n'.format(key)
    write(os.path.join(BOARD, "config", "secrets.py"), secrets)
    write(os.path.join(BOARD, "config", "device.py"), 'BOARD_ID = 1\n')
    write(os.path.join(BOARD, "config", "__init__.py"), "")


def hand_install():
    """What Owen does once over USB: copy the repo's files on, as the manifest maps them."""
    m = json.load(open(os.path.join(WEB, "ota", "main", "board-1.json")))
    for dest, info in m["files"].items():
        os.makedirs(os.path.dirname(os.path.join(BOARD, dest)), exist_ok=True)
        shutil.copy(os.path.join(REPO, info["src"]), os.path.join(BOARD, dest))


def boot(prelude=""):
    code = "import sys\nsys.path[:0] = ['', {!r}]\n{}\nexec(open('main.py').read())\n".format(SHIMS, prelude)
    p = subprocess.run(["micropython", "-c", code], cwd=BOARD, capture_output=True, text=True, timeout=60)
    return p.returncode, p.stdout + p.stderr


def state():
    p = os.path.join(BOARD, ".ota", "state.json")
    return json.load(open(p)) if os.path.exists(p) else {}


def board_has(path):
    return os.path.exists(os.path.join(BOARD, path))


def board_read(path):
    return open(os.path.join(BOARD, path)).read()


FAILS = []


def check(cond, what, log=""):
    print(("  ok   " if cond else "  FAIL ") + what)
    if not cond:
        FAILS.append(what)
        print("       ---- board output ----\n       " + log.replace("\n", "\n       "))


# ---- scenarios ---------------------------------------------------------------------------
def t_adopt_and_update():
    print("first boot adopts hand-installed files, then an update installs and is kept")
    v1 = publish()
    new_board()
    hand_install()
    code, log = boot()
    check(code == 0 and "update check - ok" in log, "first boot: nothing downloaded, ok", log)
    check(state().get("version") == v1 and state().get("trial") is None, "state records v1, no trial", log)

    v2 = publish(scenes={"resting": "B", "battle": "C"})
    code, log = boot()
    check(code == RESET and "update check - updated" in log, "v2 downloaded, board resets", log)
    check(board_read("board/scenes/resting.py") == "B\n" and board_has("board/scenes/battle.py"), "v2 files in place")
    check("fetching lib/big.bin" not in log, "unchanged files aren't fetched", log)
    check(state()["trial"]["boots"] == 0, "v2 on trial")
    code, log = boot()
    check(code == 0 and "update check - proven" in log and "is good" in log, "trial boot: proven + runtime good", log)
    check(state()["trial"] is None and not board_has(".ota/backup"), "v2 kept, backup cleared")
    code, log = boot()
    check(code == 0 and "update check - ok" in log, "next boot: up to date", log)
    return v2


def t_runtime_crash_rolls_back(v2):
    print("a runtime that crashes rolls back, and that version isn't fetched again")
    v3 = publish(runtime="crash", scenes={"resting": "B", "battle": "C", "new": "D"})
    code, log = boot()
    check(code == RESET, "v3 installed", log)
    code, log = boot()
    check(code == RESET and "rolling back" in log, "v3 runtime crashes -> rollback + reset", log)
    s = state()
    check(s["version"] == v2 and v3 in s["bad"] and s["trial"] is None, "state back to v2, v3 marked bad")
    check(not board_has("board/scenes/new.py") and "good" in board_read("fxos/runtime.py"), "v2 files restored")
    code, log = boot()
    check(code == 0 and "skipping" in log, "v3 not downloaded again", log)


def t_broken_stage1_rolls_back(v2):
    print("a new stage-1 that can't run rolls back")
    publish(scenes={"resting": "E"}, ota_src="def run(boot):\n    raise RuntimeError('broken stage-1')\n")
    code, log = boot()
    check(code == RESET, "update with broken ota.py installed by the old stage-1", log)
    code, log = boot()
    check(code == RESET and "rolling back" in log and "stage-1 crashed" in log, "broken stage-1 -> rollback", log)
    check(state()["version"] == v2 and "raise RuntimeError" not in board_read("fxos/ota.py"), "old ota.py restored")
    code, log = boot()
    check(code == 0, "board runs v2 again", log)


def t_silent_runtime_rolls_back_after_boots(v2):
    print("a runtime that never reports good rolls back after 3 boots")
    publish(runtime="silent", scenes={"resting": "F"})
    code, log = boot()
    check(code == RESET, "installed", log)
    codes = [boot()[0] for _ in range(3)]
    check(codes == [0, 0, 0] and state()["trial"]["boots"] == 3, "3 trial boots allowed")
    code, log = boot()
    check("never reported good" in log and state()["version"] == v2, "4th boot rolls back", log)


CUT = ("import fxboot\n_m = fxboot.move\n_n = [0]\n"
       "def move(a, b):\n    _n[0] += 1\n    if _n[0] == {}: raise SystemExit(42)\n    _m(a, b)\n"
       "fxboot.move = move\n")


def fresh_board_at(scenes):
    """A new board, hand-installed and adopted at this content."""
    v = publish(scenes=scenes)
    new_board()
    hand_install()
    boot()
    return v


def t_power_cut_during_install():
    print("a power cut at any point while files are moved finishes the install next boot")
    n = 0
    while True:
        n += 1
        fresh_board_at({"resting": "B", "battle": "C"})
        target = publish(scenes={"resting": "G", "other": "H"})
        code, log = boot(CUT.format(n))
        if code != 42:
            check(code == RESET, "install with no cut completes ({} moves tried)".format(n - 1), log)
            break
        code2, log2 = boot()
        ok = (state()["version"] == target and board_read("board/scenes/resting.py") == "G\n"
              and board_has("board/scenes/other.py") and not board_has("board/scenes/battle.py")
              and not board_has(".ota/journal.json") and not board_has(".ota/stage"))
        check(ok, "cut at move {}: install finished on next boot".format(n), log + log2)


def t_power_cut_during_rollback():
    print("a power cut at any point during a rollback finishes the rollback next boot")
    n = 0
    while True:
        n += 1
        v_old = fresh_board_at({"resting": "B", "battle": "C"})
        publish(runtime="crash", scenes={"resting": "G", "other": "H"})
        boot()                                   # installs, resets
        code, log = boot(CUT.format(n))          # runtime crashes, rollback is cut
        if code != 42:
            check(code == RESET and state()["version"] == v_old, "rollback with no cut completes", log)
            break
        code2, log2 = boot()
        ok = (state()["version"] == v_old and board_read("board/scenes/resting.py") == "B\n"
              and board_has("board/scenes/battle.py") and not board_has("board/scenes/other.py")
              and "good" in board_read("fxos/runtime.py"))
        check(ok, "cut at move {}: rollback finished on next boot".format(n), log + log2)


def t_no_network_on_trial():
    print("Wi-Fi down while on trial: no rollback; the trial ends once the server is reachable")
    v = publish(scenes={"resting": "J"})
    code, log = boot()
    check(code == RESET, "installed", log)
    good_url = "http://127.0.0.1:{}/ota".format(PORT)
    write(os.path.join(BOARD, "config", "secrets.py"), 'OTA_URL = "http://127.0.0.1:1/ota"\n')
    for i in range(5):
        code, log = boot()
    check(code == 0 and "no-network" in log and state()["version"] == v and state()["trial"]["runtime_ok"],
          "5 boots offline: still v, runtime proven, waiting on stage-1", log)
    write(os.path.join(BOARD, "config", "secrets.py"), 'OTA_URL = "{}"\n'.format(good_url))
    code, log = boot()
    check("proven" in log and state()["trial"] is None, "back online: trial ends", log)
    return v


def t_bad_downloads(v):
    print("tampered files, wrong signatures and protected paths change nothing")
    publish(scenes={"resting": "K"})
    with open(os.path.join(REPO, "boards", "sanctum", "scenes", "resting.py"), "w") as f:
        f.write("tampered\n")
    code, log = boot()
    check(code == 0 and ("hash mismatch" in log or "bigger than" in log) and state()["version"] == v and not board_has(".ota/stage"),
          "hash mismatch: nothing installed, stage cleaned", log)

    m_path = os.path.join(WEB, "ota", "main", "board-1.json")
    publish(scenes={"resting": "L"})
    m = json.load(open(m_path))
    m["files"]["config/secrets.py"] = m["files"]["board/config.py"]
    json.dump(m, open(m_path, "w"))
    code, log = boot()
    check(code == 0 and "may not write config/secrets.py" in log and state()["version"] == v, "protected path refused", log)

    publish(scenes={"resting": "M"}, key="right-key")
    write(os.path.join(BOARD, "config", "secrets.py"),
          'OTA_URL = "http://127.0.0.1:{}/ota"\nOTA_KEY = "wrong-key"\n'.format(PORT))
    code, log = boot()
    check(code == 0 and "signature" in log and state()["version"] == v, "wrong OTA_KEY: refused", log)
    write(os.path.join(BOARD, "config", "secrets.py"),
          'OTA_URL = "http://127.0.0.1:{}/ota"\nOTA_KEY = "right-key"\n'.format(PORT))
    code, log = boot()
    check(code == RESET, "right OTA_KEY: installed", log)
    code, log = boot()
    check(code == 0 and state()["trial"] is None, "signed update kept", log)


def t_fresh_board_provisions_itself():
    print("a board with only the base image downloads everything else at first boot")
    v = publish(scenes={"resting": "P", "battle": "Q"})
    new_board()
    os.makedirs(os.path.join(BOARD, "fxos"))
    for name in ("__init__.py", "ota.py"):
        shutil.copy(os.path.join(REPO, "fxos", name), os.path.join(BOARD, "fxos"))
    code, log = boot()
    check(code == RESET and "update check - updated" in log and "fetching fxos/ota.py" not in log,
          "first boot: fetches the rest, keeps its own ota.py", log)
    check(board_read("board/scenes/battle.py") == "Q\n" and board_has("fxos/runtime.py"), "everything in place")
    code, log = boot()
    check(code == 0 and state()["trial"] is None and state()["version"] == v, "second boot: runs and keeps it", log)


def t_unknown_board_number():
    print("a board number that isn't in boards.json changes nothing and says so")
    publish()
    new_board()
    hand_install()
    boot()
    v = state()["version"]
    write(os.path.join(BOARD, "config", "device.py"), 'BOARD_ID = 7\n')
    code, log = boot()
    check(code == 0 and "HTTP 404" in log and "board-7.json" in log and state()["version"] == v, "404 reported, runs as before", log)


def t_board_number_display():
    print("the board number shows on the six outputs in binary, output 1 = highest bit")
    code = ("import sys\nsys.path[:0] = [{!r}]\nimport machine, fxboot\n"
            "for n in (1, 10, 63, 0):\n    fxboot.show_number(n)\n"
            "    print(''.join(str(machine.Pin.levels[p]) for p in fxboot.OUT_PINS))\n").format(SHIMS)
    out = subprocess.run(["micropython", "-c", code], cwd=os.path.join(ROOT, "loader"),
                         capture_output=True, text=True).stdout.split()
    check(out == ["000001", "001010", "111111", "000000"], "1, 10, 63, 0 -> {}".format(out))


def t_untouched_files():
    print("files the manifest never listed (e.g. uploaded with Thonny) are left alone")
    write(os.path.join(BOARD, "notes.txt"), "mine\n")
    write(os.path.join(BOARD, "board", "sounds", "extra.wav"), "wav\n")
    publish(scenes={"resting": "N"})
    boot(); boot()
    check(board_read("notes.txt") == "mine\n" and board_has("board/sounds/extra.wav"), "unmanaged files kept")


if __name__ == "__main__":
    serve()
    v2 = t_adopt_and_update()
    t_runtime_crash_rolls_back(v2)
    t_broken_stage1_rolls_back(v2)
    t_silent_runtime_rolls_back_after_boots(v2)
    t_power_cut_during_install()
    t_power_cut_during_rollback()
    v = t_no_network_on_trial()
    t_bad_downloads(v)
    t_untouched_files()
    t_fresh_board_provisions_itself()
    t_unknown_board_number()
    t_board_number_display()
    print("\n{} failed".format(len(FAILS)) if FAILS else "\nall passed")
    sys.exit(1 if FAILS else 0)
