"""Desktop stand-in for MicroPython's machine module, driven by the simulator's virtual clock."""

import simclock


class Pin:
    OUT = 1
    IN = 0
    PULL_UP = 2
    IRQ_FALLING = 4

    def __init__(self, *a, **k):
        pass

    def value(self, *a):
        return 0


class PWM:
    def __init__(self, *a, **k):
        self.duty = 0

    def duty_u16(self, v=None):
        if v is not None:
            self.duty = v
        return self.duty


class Timer:
    PERIODIC = 1
    ONE_SHOT = 0

    def __init__(self, *a, **k):
        self.callback = None

    def init(self, mode=PERIODIC, period=1000, callback=None):
        self.deinit()
        self.period = period
        self.callback = callback
        self.due = simclock.now + period
        simclock.timers.append(self)

    def deinit(self):
        if self in simclock.timers:
            simclock.timers.remove(self)


class WDT:
    def __init__(self, timeout=8000):
        self.timeout = timeout
        self.last = simclock.now
        simclock.watchdog = self

    def feed(self):
        gap = simclock.now - self.last
        if gap > self.timeout:
            raise SystemExit("watchdog would have reset the board ({} ms without a feed)".format(gap))
        self.last = simclock.now


class ResetRequested(SystemExit):
    pass


def unique_id():
    return b"\xe6\x61\x41\x04\x03\x2b\x55\x2d"


def reset():
    raise ResetRequested("machine.reset()")
