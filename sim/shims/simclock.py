"""The simulator's virtual clock. time.ticks_ms() etc. read it; sleep_ms() advances it and fires timers."""

import time as _time

now = 0
timers = []
watchdog = None


def advance(ms):
    global now
    end = now + ms
    while True:
        due = [t for t in timers if t.due <= end]
        if not due:
            break
        t = min(due, key=lambda t: t.due)
        now = max(now, t.due)
        t.due += t.period
        t.callback(t)
    now = end


def install():
    """Give CPython's time module MicroPython's ticks_* functions, on the virtual clock."""
    _time.ticks_ms = lambda: now
    _time.ticks_us = lambda: now * 1000
    _time.ticks_diff = lambda a, b: a - b
    _time.ticks_add = lambda a, b: a + b
    _time.sleep_ms = advance
    import sys
    if not hasattr(sys, "print_exception"):
        import traceback
        sys.print_exception = lambda e: traceback.print_exception(type(e), e, e.__traceback__)
