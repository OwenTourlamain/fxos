"""
fxos.stage - the hardware, as scenes see it.

Channels are addressed by the names in CHANNELS (board/config.py), so scenes
never deal in output numbers. A channel is {"name": output} or {"name": {"out": n, ...}};
the extra fields (e.g. "light": "fixed", "hue": 240, used by colour intents) are kept
in stage.channel_info. The RGB output is always "rgb".

    stage.scene(house=StaticFX(0.9), street=StaticFX(0.8))   # a fresh look: anything unnamed turns off
    stage.set(street=FlickerFX())                            # change some channels, leave the rest
    stage.set(rgb=PulseFX(), tint=(255, 120, 40))            # the RGB output (tint colours a mono effect)
    stage.set(curve={"house": ease(1, 1)}, level={"house": 0.5})
    stage.sound.cue("elec_sparks.wav")

Inside a scene's run(), time passes with:
    yield from stage.wait(5)                     # 5 seconds
    yield from stage.wait(5, during=fn)          # fn(t, secs) every frame, t going 0 to 1
    yield from stage.forever()                   # until the manager switches scene
    yield from stage.play("strange_volley")      # run another scene inside this one, silently
    yield from stage.play("strange_volley", sound=0.4)   # ...or with sound, at 40% of master volume

Long random gaps (for ambient and showcase modes):
    timer = RandomTimer(15, 60)                  # due somewhere between 15 and 60 minutes from now
    if timer.due(): ...; timer.reset()
"""

import random
import sys
import time

from picofx import ColourPlayer, MonoPlayer, ease, fade
from picofx.mono import NoneFX

from fxos.sound import Soundtrack

OFF = NoneFX()


class RandomTimer:
    """Comes due at a random point between min and max minutes after each reset()."""

    def __init__(self, min_minutes, max_minutes):
        self.min_minutes = min_minutes
        self.max_minutes = max_minutes
        self.reset()

    def reset(self):
        minutes = random.uniform(self.min_minutes, self.max_minutes)
        self.deadline = time.ticks_add(time.ticks_ms(), int(minutes * 60000))

    def due(self):
        return time.ticks_diff(time.ticks_ms(), self.deadline) >= 0
DEFAULT_CURVE = ease(0.6, 0.6)       # so scene changes blend rather than snap


def normalise_channels(channels):
    """{"name": 3} or {"name": {"out": 3, ...}} -> ({"name": 3}, {"name": {"out": 3, ...}})."""
    numbers, info = {}, {}
    for name, value in channels.items():
        if isinstance(value, dict):
            entry = dict(value)
        else:
            entry = {"out": value, "light": "effect"}
        number = entry.get("out")
        if not isinstance(number, int) or not 1 <= number <= 6:
            raise ValueError("CHANNELS: {} = {!r}, but outputs are numbered 1-6".format(name, value))
        numbers[name] = number
        info[name] = entry
    return numbers, info


class Switched:
    """An output for a light that's only on or off: any level from half up is full on."""

    def __init__(self, led):
        self.led = led

    def brightness(self, b):
        self.led.brightness(1.0 if b >= 0.5 else 0.0)


class Stage:
    def __init__(self, tiny, channels, sound_dir="", volume=1.0, gains=None, showcase_volume=0.5):
        self.tiny = tiny                     # a tiny_fx.TinyFX (or the simulator's stand-in)
        self.channels, self.channel_info = normalise_channels(channels)
        # Per-channel boost for parts that look dimmer than the rest (e.g. dark red elements):
        # levels are multiplied by the gain, capped at full brightness
        self.__gains = [1.0] * 6
        for name, gain in (gains or {}).items():
            self.__gains[self.__index(name)] = gain
        # Lights marked "dimmable": False snap to on/off, and ignore the overall brightness
        self.__switched = [False] * 6
        for name, entry in self.channel_info.items():
            if entry.get("dimmable", True) is False:
                self.__switched[self.channels[name] - 1] = True
        outputs = [Switched(led) if sw else led for led, sw in zip(self.tiny.outputs, self.__switched)]
        self.player = MonoPlayer(outputs)
        self.rgb = ColourPlayer(self.tiny.rgb)
        self.player.pair(self.rgb)
        self.sound = Soundtrack(self.tiny.wav, sound_dir, volume, showcase_volume)
        self.scenes = {}                     # filled in by the runtime
        self.__effects = [OFF] * 6
        self.__curves = [DEFAULT_CURVE] * 6
        self.__levels = [1.0] * 6
        self.__brightness = 1.0
        self.rgb.effects = OFF
        self.__apply()

    # ---- looks ------------------------------------------------------------
    def set(self, rgb=None, tint=None, curve=None, level=None, **channels):
        """Change the named channels; everything else carries on."""
        for name, fx in channels.items():
            self.__effects[self.__index(name)] = fx
        for name, c in (curve or {}).items():
            self.__curves[self.__index(name)] = c
        for name, v in (level or {}).items():
            self.__levels[self.__index(name)] = v
        self.__apply(rgb, tint)

    def scene(self, rgb=OFF, tint=(255, 255, 255), curve=None, level=None, **channels):
        """A fresh look: unnamed channels (and the RGB, unless given) fade off; curves, levels and tint reset."""
        self.__effects = [OFF] * 6
        self.__curves = [DEFAULT_CURVE] * 6
        self.__levels = [1.0] * 6
        self.set(rgb=rgb, tint=tint, curve=curve, level=level, **channels)

    def blackout(self, seconds=1.0):
        """Everything fades to dark, sound included."""
        self.__effects = [OFF] * 6
        self.__curves = [fade(seconds)] * 6
        self.__apply(OFF)
        self.sound.cue(None, fade=seconds)

    def all(self, fx):
        """{name: fx} for every channel, e.g. stage.set(**stage.all(OFF))."""
        return {name: fx for name in self.channels}

    @property
    def brightness(self):
        return self.__brightness

    @brightness.setter
    def brightness(self, value):
        self.__brightness = max(0.0, min(1.0, value))
        self.player.levels = self.__effective_levels()
        self.rgb.levels = self.__brightness

    # ---- time -------------------------------------------------------------
    def wait(self, seconds, during=None):
        start = time.ticks_ms()
        total = int(seconds * 1000)
        while True:
            elapsed = time.ticks_diff(time.ticks_ms(), start)
            if elapsed >= total:
                return
            if during is not None:
                during(elapsed / total, elapsed / 1000)
            yield

    def forever(self):
        while True:
            yield

    def auto_scenes(self):
        """Keys of the once scenes marked AUTO = True."""
        return [key for key, scene in self.scenes.items() if scene.mode == "once" and scene.auto]

    def play(self, key, sound=False):
        """
        Run another scene to its end, inside the current one. Silent unless sound is given:
        True plays it at full (master) volume, a number 0-1 at that share of it.
        """
        scene = self.scenes.get(key)
        if scene is None:
            print("stage: no scene", key)
            return
        gain = 1.0 if sound is True else float(sound or 0)
        print("stage: playing", scene.name, "(sound {}%)".format(int(gain * 100)) if gain else "(silent)")
        was_muted, was_gain = self.sound.muted, self.sound.gain
        self.sound.muted = gain <= 0
        self.sound.gain = gain
        if gain <= 0:
            self.sound.cue(None)
        try:
            yield from scene.start(self)
        except Exception as e:               # a failing guest scene mustn't stop the host
            print("stage:", key, "failed:")
            sys.print_exception(e)
        finally:
            self.sound.muted, self.sound.gain = was_muted, was_gain

    # ---- housekeeping -----------------------------------------------------
    def update(self, delta_s):
        self.sound.update(delta_s)

    def shutdown(self):
        self.sound.cut()
        self.player.stop()
        self.tiny.shutdown()

    def __effective_levels(self):
        return [min(1.0, v * g) * (1.0 if sw else self.__brightness)
                for v, g, sw in zip(self.__levels, self.__gains, self.__switched)]

    def __index(self, name):
        try:
            return self.channels[name] - 1
        except KeyError:
            raise KeyError("no channel called '{}' in CHANNELS (board/config.py)".format(name))

    def __apply(self, rgb=None, tint=None):
        self.player.stop()                  # stops the paired RGB player too
        self.player.curves = list(self.__curves)
        self.player.effects = list(self.__effects)
        self.player.levels = self.__effective_levels()
        if rgb is not None:
            self.rgb.effects = rgb
        if tint is not None:
            self.rgb.colours = tint
        self.rgb.levels = self.__brightness
        self.player.start()
