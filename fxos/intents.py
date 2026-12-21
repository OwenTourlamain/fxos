"""
fxos.intents - turn a vague light request from HA into this board's outputs.

HA never needs to know what a diorama has. It says "blue at 60%" or "2200 K at 5%",
and each board maps that onto whatever lights it advertises in CHANNELS:

    CHANNELS = {
        "house":  {"out": 6, "light": "warm"},                 # warm white
        "street": {"out": 1, "light": "cool"},                 # cool white
        "pink":   {"out": 2, "light": "fixed", "hue": 330},    # a coloured LED that can only be pink
        "blue":   {"out": 3, "light": "fixed", "hue": 225},
        "hex_l":  {"out": 4, "light": "fixed", "hue": 0, "min_sat": 50},   # deep red only, not pale pink
        "fx":     {"out": 7, "light": "effect"},               # only scenes use it; intents leave it dark
        "hex_r":  5,                                           # old form: same as "effect"
        "led":    {"out": 1, "light": "cool", "dimmable": False},   # only ever fully on or off
    }
    RGB_LIGHT = True                                           # the RGB output takes part in intents

    plan(CHANNELS, hs=(240, 100), level=0.6)
    -> {"rgb": (0, 0, 255), "level": 0.6, "channels": {"blue": 0.6}}

The result is the params dict for the standard "colour" scene.
Pure Python with no hardware imports, so it runs (and is tested) on a PC too.
"""

WHITE_BELOW = 15          # saturation % under which a colour counts as white
HUE_TOLERANCE = 25        # degrees either side of a fixed light's hue that still light it
PALETTE_SPREAD = 60       # palette mode: other palette lights within this many degrees join the nearest
WARM_K = 2700             # at or below: warm whites only
COOL_K = 5000             # at or above: cool whites only

KINDS = ("warm", "cool", "white", "fixed", "rgb", "effect")


def info(spec):
    """A CHANNELS value as a dict (the old bare output number means an effect-only channel)."""
    if isinstance(spec, int):
        return {"out": spec, "light": "effect"}
    return spec


def capabilities(channels, rgb_light=True):
    """What the board advertises to HA: {"warm": ["house"], "fixed": [{"name": "pink", "hue": 330}], ...}."""
    caps = {}
    for name, spec in channels.items():
        spec = info(spec)
        kind = spec.get("light", "effect")
        if kind == "effect":
            continue
        entry = {"name": name, "hue": spec["hue"]} if kind == "fixed" else name
        caps.setdefault(kind, []).append(entry)
    if rgb_light:
        caps["rgb"] = ["rgb"]
    on_off = [name for name, spec in channels.items() if not dimmable(spec)]
    if on_off:
        caps["on_off"] = on_off
    return caps


def dimmable(spec):
    """False for a channel marked "dimmable": False: its output is only ever fully on or off."""
    return info(spec).get("dimmable", True) is not False


def on_off_only(channels, rgb_light=True):
    """True when nothing the HA light controls can dim or change colour: then HA gets a plain
    on/off light (no brightness, no colour). Effect-only channels don't count: HA can't light them."""
    if rgb_light:
        return False
    lights = [spec for spec in channels.values() if info(spec).get("light", "effect") != "effect"]
    return not any(dimmable(spec) for spec in lights)


def hue_distance(a, b):
    d = abs(a - b) % 360
    return 360 - d if d > 180 else d


def hs_to_rgb(h, s):
    """HA hs (0-360, 0-100) at full value -> (r, g, b) 0-255."""
    s = s / 100
    h = (h % 360) / 60
    i = int(h)
    f = h - i
    p, q, t = 1 - s, 1 - s * f, 1 - s * (1 - f)
    r, g, b = ((1, t, p), (q, 1, p), (p, 1, t), (p, q, 1), (t, p, 1), (1, p, q))[i % 6]
    return (int(r * 255 + 0.5), int(g * 255 + 0.5), int(b * 255 + 0.5))


def kelvin_to_rgb(k):
    """Rough black-body colour (Tanner Helland's fit), good enough for an LED tint."""
    import math
    t = max(1000, min(12000, k)) / 100
    if t <= 66:
        r = 255
        g = 99.47 * math.log(t) - 161.12
        b = 0 if t <= 19 else 138.52 * math.log(t - 10) - 305.04
    else:
        r = 329.70 * (t - 60) ** -0.1332
        g = 288.12 * (t - 60) ** -0.0755
        b = 255
    clamp = lambda v: int(max(0, min(255, v)))
    return (clamp(r), clamp(g), clamp(b))


def white_mix(kelvin):
    """(warm, cool) weights 0-1 for a colour temperature."""
    if kelvin <= WARM_K:
        return 1.0, 0.0
    if kelvin >= COOL_K:
        return 0.0, 1.0
    cool = (kelvin - WARM_K) / (COOL_K - WARM_K)
    return 1.0 - cool, cool


def plan(channels, hs=None, kelvin=None, level=1.0, rgb_light=True, palette=None):
    """
    The look for one intent. Give hs=(hue, sat) or kelvin=..., and level 0-1.
    Returns {"rgb": (r, g, b) or None, "level": level, "channels": {name: level}};
    channels not listed stay dark.

    palette: names of fixed lights that must always take part (HA's "Vibe" effect). The one
    nearest the colour always comes on, and any other within PALETTE_SPREAD degrees joins it,
    so a colour between two of them lights both.
    """
    out = {}
    if hs is not None and hs[1] < WHITE_BELOW:
        kelvin = 4000                      # "white": both whites, a neutral tint
        hs = None
    if kelvin is not None:
        warm, cool = white_mix(kelvin)
        rgb = kelvin_to_rgb(kelvin)
    else:
        warm = cool = 0.0
        rgb = hs_to_rgb(hs[0], hs[1])

    for name, spec in channels.items():
        spec = info(spec)
        kind = spec.get("light", "effect")
        weight = 0.0
        if kind == "warm":
            weight = warm
        elif kind == "cool":
            weight = cool
        elif kind == "white":
            weight = 1.0 if kelvin is not None else 0.0
        elif kind == "fixed" and hs is not None:
            tolerance = spec.get("tolerance", HUE_TOLERANCE)
            if hue_distance(hs[0], spec["hue"]) <= tolerance and hs[1] >= spec.get("min_sat", 0):
                weight = 1.0
        if weight > 0:
            out[name] = round(weight * level, 3)

    if palette and hs is not None:
        hues = [(hue_distance(hs[0], info(channels[n])["hue"]), n) for n in palette if n in channels]
        if hues:
            nearest = min(hues)[0]
            for d, name in hues:
                if d == nearest or d <= PALETTE_SPREAD:
                    out[name] = round(level, 3)

    return {"rgb": rgb if rgb_light else None, "level": level, "channels": out}
