"""
MicroPython doesn't mangle __private names; CPython does, and picofx relies on the
MicroPython behaviour (one class reaching another's __names). This rewrites __name to
_u_name in the vendored copy so it runs on CPython. Run after updating sim/vendor/picofx.
"""
import pathlib
import re
import sys

PATTERN = re.compile(r"(?<![\w])__([A-Za-z0-9]\w*?)(?<!__)\b(?!__)")

for path in pathlib.Path(sys.argv[1]).rglob("*.py"):
    src = path.read_text()
    out = PATTERN.sub(lambda m: "_u_" + m.group(1), src)
    if out != src:
        path.write_text(out)
        print("unmangled", path)
