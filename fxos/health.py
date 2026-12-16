"""
fxos.health - tells the boot loader (fxboot) the update is good, and reports versions.

fxboot owns the state file (/.ota/state.json); this is a thin wrapper so the runtime
also runs without it (first install by hand, or the desktop simulator).
"""

try:
    import fxboot
except ImportError:
    fxboot = None


def mark_good():
    if fxboot is not None:
        try:
            fxboot.mark_good()
        except Exception as e:
            print("health: mark_good failed:", repr(e))


def status():
    """{"version", "board", "trial", "last_check"} from fxboot, or blanks without it."""
    if fxboot is not None:
        try:
            return fxboot.status()
        except Exception as e:
            return {"version": "?", "board": "?", "trial": False, "last_check": "error: " + repr(e)}
    return {"version": "dev", "board": "", "trial": False, "last_check": "no loader"}
