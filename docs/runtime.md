# fxos runtime: the common main loop and scene runtime

The part of FXOS that is the same on every board: it finds the scenes, decides which one
plays, plays it, and presents the board to Home Assistant. Boot, OTA and rollback live in
`fxboot` (`loader/`); colour intents in `fxos/intents.py`.

## Repo -> board

| Repo | On the board |
|---|---|
| `fxos/` | `/fxos/` |
| `boards/<board>/` | `/board/` |
| `loader/main.py`, `loader/fxboot.py` | `/main.py`, `/fxboot.py` |
| `sim/`, `tests/`, `docs/` | not deployed |

## Board filesystem

```
/main.py                 import fxboot; fxboot.main()           (OTA work; immutable)
/fxboot.py               stage-0 loader, rollback                (OTA work; immutable)
/fxos/                   the platform, the same on every board   (OTA'd)
    runtime.py           Runtime: priority layers, crash policy. No hardware. run() = entry point
    loop.py              the main loop: network, Boot button, scene step, watchdog, health
    catalog.py           finds scenes in fxos/scenes + board/scenes
    stage.py             the hardware as scenes see it (ported, + channel metadata)
    ha.py                MQTT discovery + HA commands -> runtime requests
    health.py            thin wrapper over fxboot.mark_good() / fxboot.status()
    rest.py              resting look + vignettes for the standard modes
    config.py defaults.py net.py mqtt.py sound.py effects.py   (ported from the prototype)
    intents.py           colour intent mapper (light intents work)
    scenes/              standard scenes: static, ambient, showcase, colour
/board/                  this board's content                     (OTA'd per board)
    config.py            name, CHANNELS, DEFAULT_SCENE, timers, gains
    scenes/              board scenes; same key as a standard scene replaces it
    sounds/              WAVs (SOUND_DIR = "board/sounds/")
/config/secrets.py       Wi-Fi, MQTT, OTA_URL                     (local, never OTA'd)
/config/device.py        BOARD_ID = 1                        (local, never OTA'd)
/lib/                    umqtt.simple (from this repo's lib/); picofx, tiny_fx, timing come with Pimoroni's firmware
```

Settings layer (later wins): `fxos/defaults.py` < `config/secrets.py` < `config/device.py` < `board/config.py`.

## What plays

Three layers, highest first. The top non-empty one plays.

| Layer | Holds | Set by |
|---|---|---|
| `once` | a one-off scene (`MODE = "once"`); clears itself when it ends | HA scene buttons, Boot button |
| `intent` | a scene driven by parameters, e.g. solid blue (`MODE = "intent"` or `"loop"`) | HA colour commands |
| `mode` | the loop scene the board rests in (`MODE = "loop"`) | HA Mode select; `DEFAULT_SCENE` at start |

```python
rt.request("once", "convergence")
rt.request("intent", "colour", {"rgb": (0, 0, 255), "level": 0.8, "channels": {"blue": 1.0}})
rt.clear("intent")
rt.request("mode", "battle")
rt.power(False)            # dark + silent; clears once and intent
rt.set_brightness(128)
```

Same rules as the prototype: a once scene interrupts anything and hands back when done; a
mode change during a once scene waits its turn; power off clears once + intent, but a once
or intent requested while off still plays, then the board goes dark again.

Crashes: a crashing scene is logged, its layer cleared (a crashing mode falls back to
`DEFAULT_SCENE`), and after 3 crashes it is benched until reboot. HA shows the last error
on a diagnostic sensor. A crash outside scenes (in the loop itself) propagates to fxboot,
which can roll back a fresh update.

## Writing a scene

```python
NAME = "Strange's Volley"     # shown in HA
MODE = "once"                 # loop | once | intent
ICON = "mdi:auto-fix"
AUTO = True                   # once only: Showcase may play it, at the Showcase volume
PARAMS = {"rgb": None}        # optional: then run(stage, params) gets params merged over these

def run(stage):
    stage.scene(house=StaticFX(0.9))
    yield from stage.wait(10)
```

Unchanged from the prototype apart from: board helpers import as `from board.scenes import _base`.
The standard Static / Ambient / Showcase use `board/scenes/_base.py`'s `look(stage)` and
`_vignettes.py`'s `any_one(stage)` if the board has them, else `REST_LOOK` from config.

## Main loop (`fxos/loop.py`)

25 fps (`FPS`). Each frame: feed watchdog, `mqtt.poll(wifi.poll())` (never blocks; MQTT
connect now times out after 3 s so a dead broker can't trip the watchdog), Boot button,
`rt.step()`, sound fades, gc every 5 s. After `HEALTHY_AFTER` (60 s) it calls
`fxboot.mark_good()` once.

**Watchdog:** `WATCHDOG = True` by default (8 s). Set `WATCHDOG = False` in
`board/config.py` while working in Thonny, or stopping the program resets the board a few
seconds later.

## HA entities

One colour light per diorama, plus Mode, scene buttons, Volume, Showcase volume, Scene and diagnostics:
Firmware (version from fxboot), Last error (with the runtime state as attributes) and
Restart (restarting also checks for updates). See `docs/lights.md` for the light.
Note: Mode options are now sorted by name; the Sanctum's "Static" mode key changed from
`resting` to `static` (keys aren't visible in HA for loop scenes, so no entity changes).

### Sound

Scenes you trigger (buttons, Boot) play at **Volume**. Scenes Showcase plays on its own play at
**Showcase volume**, a share of Volume (0 = silent). Both numbers are sent retained by HA, so
the board gets them back after a restart. `stage.play(key, sound=0.4)` plays a scene inside
another at 40% of Volume; `sound=False` (the default) silently.

A board with no speaker sets `SPEAKER = False` in `board/config.py`: nothing plays, and HA
gets no Volume or Showcase volume (any it had are removed).

Flash is tight (about 850 KB for everything), so put a board's sounds through
`tools/prep_sound.py` (16-bit mono, 11.025 kHz, loops kept seamless; needs ffmpeg). The
player takes 16- or 32-bit PCM only, at any rate.

## Desktop simulator and tests

```
python3 sim/simulate.py --board sanctum --until 40 --every 2 --at "4 mode Battle" --at "10 play convergence" \
    --at '25 light {"state":"ON","color":{"h":240,"s":100},"brightness":200}' --at '32 light {"state":"OFF"}'
python3 -m pytest tests/
```

The simulator runs the real runtime, scenes, stage and HA adapter on a virtual clock,
with stand-ins for `machine`, `tiny_fx` and MQTT, and the real picofx (vendored in
`sim/vendor`, MIT, with `__private` names rewritten by `sim/unmangle.py` because MicroPython
doesn't mangle them and picofx relies on that). Every board file also compiles with `mpy-cross`.

## Not done / open

- Not yet run on a real board.
- Sanctum channel kinds confirmed by Owen: house warm, Wanda's hands light for red; output 1 is now Iron Man's pale blue blast (Dec 2026).
- `set_scenes()` exists for hot-reloading scenes without a reboot, but nothing calls it yet
  (fxboot updates by rebooting).
