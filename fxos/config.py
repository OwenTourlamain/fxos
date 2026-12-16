"""
Settings for this board, in layers (later wins; a layer only needs what it changes):

    fxos/defaults.py      every setting, with its default   (platform, OTA'd)
    config/secrets.py     Wi-Fi, MQTT, OTA_URL               (local, never OTA'd)
    config/device.py      BOARD_ID = 1                       (local, never OTA'd)
    board/config.py       this diorama: name, channels...    (OTA'd per board)

    from fxos.config import settings
    settings["MQTT_HOST"]
"""

import sys

from fxos import defaults

LAYERS = ("config.secrets", "config.device", "board.config")


def _values(module):
    """A module's UPPERCASE names, so layer files are just NAME = value lines."""
    return {name: getattr(module, name) for name in dir(module) if name.isupper()}


def _import(name):
    """The module, or None if it doesn't exist. An error inside one still shows."""
    try:
        __import__(name)
    except ImportError as e:
        if name.split(".")[-1] in str(e) or name.split(".")[0] in str(e):
            return None
        raise
    return sys.modules[name]


def load(log=print):
    known = _values(defaults)
    merged = dict(known)
    for name in LAYERS:
        module = _import(name)
        if module is None:
            continue
        for key, value in _values(module).items():
            if key not in known:
                log("fxos: unknown setting {} in {} - typo?".format(key, name.replace(".", "/") + ".py"))
            merged[key] = value
    return merged


settings = load()
