# Test stand-in for MicroPython's machine module: reset() ends the process with code 99.
def reset():
    raise SystemExit(99)


def unique_id():
    return b"\x01\x02\x03\x04"


class Pin:
    """Records output levels in Pin.levels {pin number: 0/1}, so tests can read the display."""
    OUT = 1
    levels = {}

    def __init__(self, number, mode=None):
        self.number = number

    def value(self, v=None):
        if v is None:
            return Pin.levels.get(self.number, 0)
        Pin.levels[self.number] = v
