# Test stand-in for MicroPython's machine module: reset() ends the process with code 99.
def reset():
    raise SystemExit(99)


def unique_id():
    return b"\x01\x02\x03\x04"
