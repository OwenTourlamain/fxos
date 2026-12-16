"""
fxos.effects - reusable effects on top of PicoFX.

Mono (brightness) effects:
  RampFX       rise from one level to another, then hand over to another effect
  SequenceFX   a scripted list of (level, seconds) steps
  delay()      stay dark, then start an effect
  LightningFX  random one-to-three-flash strikes; counts `strikes` for syncing
  TugSideFX    one side of a Tug (two channels fighting over who's brighter)
  BrownoutFX   lights that sag and drop out whenever a SpellFX fires

Colour effects (for the RGB output):
  SpellFX        charge / fire / burn / rest cycle; exposes stage, progress, shots
  ColourCycleFX  any mono effect, stepping or jumping through colours
"""

import math
import random

from picofx import Updateable, rgb_from_hsv

SPELL_GOLD = (255, 160, 0)

class RampFX(Updateable):
    """Rises from start to end over `duration` seconds, then hands over to `then` (or holds at end)."""

    def __init__(self, duration, then=None, start=0.0, end=1.0):
        self.duration_ms = int(duration * 1000)
        self.then = then
        self.start = start
        self.end = end
        self.__time = 0

    def tick(self, delta_ms):
        self.__time += delta_ms
        if self.__time >= self.duration_ms and isinstance(self.then, Updateable):
            self.then.tick(delta_ms)

    def reset(self):
        self.__time = 0

    def __call__(self):
        if self.__time < self.duration_ms:
            return self.start + (self.end - self.start) * self.__time / self.duration_ms
        return self.then() if self.then is not None else self.end


class SequenceFX(Updateable):
    """Plays a list of (level, seconds) steps once, then holds the last level or hands over to `then`."""

    def __init__(self, steps, then=None):
        self.steps = steps
        self.then = then
        self.reset()

    def reset(self):
        self.__index = 0
        self.__time = 0

    def tick(self, delta_ms):
        if self.__index < len(self.steps):
            self.__time += delta_ms
            while self.__index < len(self.steps) and self.__time >= int(self.steps[self.__index][1] * 1000):
                self.__time -= int(self.steps[self.__index][1] * 1000)
                self.__index += 1
        elif isinstance(self.then, Updateable):
            self.then.tick(delta_ms)

    def __call__(self):
        if self.__index < len(self.steps):
            return self.steps[self.__index][0]
        if self.then is not None:
            return self.then()
        return self.steps[-1][0]


def delay(seconds, effect):
    """Stay dark for `seconds`, then run `effect`."""
    return SequenceFX([(0.0, seconds)], then=effect)


class Tug:
    """
    A tug of war between two channels. p runs from -1 (fully one side) to +1 (fully the other).
    speed is how fast the struggle swings, strength how far, bias who's winning overall.
    """

    def __init__(self, speed=0.3, strength=0.3, bias=0.0):
        self.speed = speed
        self.strength = strength
        self.bias = bias
        self.p = 0.0
        self.__phase = 0.0
        self.__jitter = 0.0

    def advance(self, delta_ms):
        self.__phase = (self.__phase + self.speed * delta_ms / 1000) % 1.0
        self.__jitter = (self.__jitter + random.uniform(-0.08, 0.08)) * 0.9   # wobbly, not mechanical
        p = self.bias + self.strength * math.sin(2 * math.pi * self.__phase) + self.__jitter
        self.p = max(-1.0, min(1.0, p))


class TugSideFX(Updateable):
    """One side of a Tug: bright when this side is pushing, dimmed when it's being pushed back."""

    def __init__(self, tug, side, floor=0.1, lead=False):
        self.tug = tug
        self.side = side          # +1 or -1
        self.floor = floor        # never quite goes out
        self.lead = lead          # exactly one side moves the tug on, so it isn't ticked twice
        self.__shimmer = 1.0

    def tick(self, delta_ms):
        if self.lead:
            self.tug.advance(delta_ms)
        self.__shimmer = random.uniform(0.8, 1.0)

    def __call__(self):
        push = max(0.0, min(1.0, 0.5 + 0.5 * self.side * self.tug.p))
        return (self.floor + (1 - self.floor) * push * push) * self.__shimmer


class SpellFX(Updateable):
    """
    Strange's spell, for the RGB output: rest (embers), charge (gold, building),
    fire (a white flash), burn (orange crackle, dying away). Loops.
    `shots`, `stage` and `progress` are public so other effects and the sound can follow it.
    """

    CHROMATIC = True

    def __init__(self, charge=1.2, burn=0.7, rest=0.8, rest_max=None,
                 ember=(50, 18, 0), gold=SPELL_GOLD, flash=(255, 255, 220), fire=(255, 80, 0)):
        self.charge = charge
        self.burn = burn
        self.rest = rest
        self.rest_max = rest_max
        self.ember, self.gold, self.flash, self.fire = ember, gold, flash, fire
        self.shots = 0
        self.stage = "rest"
        self.progress = 0.0
        self.__time = 0
        self.__length = self.__duration("rest")
        self.__shimmer = 1.0

    def __duration(self, stage):
        if stage == "rest":
            top = self.rest_max if self.rest_max is not None else self.rest
            return int(random.uniform(self.rest, top) * 1000)
        return int({"charge": self.charge, "fire": 0.1, "burn": self.burn}[stage] * 1000)

    def tick(self, delta_ms):
        self.__time += delta_ms
        while self.__time >= self.__length:
            self.__time -= self.__length
            self.stage = {"rest": "charge", "charge": "fire", "fire": "burn", "burn": "rest"}[self.stage]
            if self.stage == "fire":
                self.shots += 1
            self.__length = max(1, self.__duration(self.stage))
        self.progress = self.__time / self.__length
        self.__shimmer = random.uniform(0.5, 1.0)

    def __call__(self):
        if self.stage == "charge":
            k = self.progress * self.progress * (0.8 + 0.2 * self.__shimmer)
            return tuple(int(e + (g - e) * k) for e, g in zip(self.ember, self.gold))
        if self.stage == "fire":
            return self.flash
        if self.stage == "burn":
            k = (1 - self.progress) * self.__shimmer
            return tuple(int(e + (f - e) * k) for e, f in zip(self.ember, self.fire))
        return self.ember


class BrownoutFX(Updateable):
    """
    Lights on the same 'mains' as a SpellFX. Doesn't tick the spell, just watches it.

    sag      how far they droop while the spell charges (0.35 = to 65%)
    dip      the level they drop to the instant it fires, then flicker back over `recover` seconds
    duck     the level they settle to the whole time the spell is active (charge, fire, burn),
             so the spell isn't lost in their light; they ease down over `attack` seconds and
             back up over `release` seconds once it rests. 1.0 = no ducking.
    """

    def __init__(self, spell, base=1.0, dip=0.1, recover=0.6, sag=0.35, duck=1.0, attack=0.3, release=1.5):
        self.spell = spell
        self.base = base
        self.dip = dip
        self.recover = recover
        self.sag = sag
        self.duck = duck
        self.attack = attack
        self.release = release
        self.__seen = spell.shots
        self.__since = 99999
        self.__flicker = 1.0
        self.__ducked = 1.0

    def tick(self, delta_ms):
        if self.spell.shots != self.__seen:
            self.__seen = self.spell.shots
            self.__since = 0
        else:
            self.__since += delta_ms
        self.__flicker = random.uniform(0.7, 1.0)

        # Ease the duck towards where it should be
        if self.spell.stage == "rest":
            target, seconds = 1.0, self.release
        else:
            target, seconds = self.duck, self.attack
        step = (1.0 - self.duck) * delta_ms / (max(seconds, 0.01) * 1000)
        if self.__ducked < target:
            self.__ducked = min(target, self.__ducked + step)
        else:
            self.__ducked = max(target, self.__ducked - step)

    def __call__(self):
        level = self.base * self.__ducked
        s = self.__since / 1000
        if s < 0.08:
            return level * self.dip
        if s < self.recover:
            return level * (self.dip + (1 - self.dip) * s / self.recover) * self.__flicker
        if self.spell.stage == "charge":
            return level * (1 - self.sag * self.spell.progress)
        return level


class LightningFX(Updateable):
    """Sits at a base level, then at random moments strikes with one to three sharp flashes."""

    def __init__(self, base=0.1, gap_min=0.6, gap_max=2.5):
        self.base = base
        self.gap_min = gap_min
        self.gap_max = gap_max
        self.strikes = 0                 # counts up on every strike, for syncing sound
        self.__level = base
        self.__queue = []
        self.__time = 0
        self.__wait = self.__gap()

    def __gap(self):
        return int(random.uniform(self.gap_min, self.gap_max) * 1000)

    def tick(self, delta_ms):
        self.__time += delta_ms
        while self.__time >= self.__wait:
            self.__time -= self.__wait
            if not self.__queue:
                # Build a strike: flash, gap, flash... then back to base for a while
                for _ in range(random.randrange(1, 4)):
                    self.__queue.append((1.0, random.randrange(30, 80)))
                    self.__queue.append((self.base, random.randrange(40, 140)))
                self.__queue[-1] = (self.base, self.__gap())
                self.strikes += 1
            self.__level, self.__wait = self.__queue.pop(0)

    def __call__(self):
        return self.__level


class ColourCycleFX(Updateable):
    """
    Runs any mono effect on the RGB output, changing its colour over time.

    effect       any mono effect: FlickerFX(), PulseFX(), StaticFX(), ...
    colours      list of (r, g, b) tuples, or None for any random hue
    order        "cycle" steps through the list in order,
                 "random" picks from it at random (never the same colour twice running)
    interval     seconds per colour
    interval_max if given, each colour lasts a random time between interval and interval_max
    sat, val     saturation and value used when colours is None
    """

    CHROMATIC = True    # returns its own colour, so the player won't apply a tint or curve

    def __init__(self, effect, colours=None, order="cycle", interval=1.0, interval_max=None, sat=1.0, val=1.0):
        if order not in ("cycle", "random"):
            raise ValueError("order must be 'cycle' or 'random'")
        if colours is None and order == "cycle":
            order = "random"            # nothing to cycle through, so any hue at random

        self.effect = effect
        self.colours = colours
        self.order = order
        self.interval = interval
        self.interval_max = interval_max
        self.sat = sat
        self.val = val
        self.reset()

    def __next_duration(self):
        if self.interval_max is None:
            return int(self.interval * 1000)
        return int(random.uniform(self.interval, self.interval_max) * 1000)

    def __next_colour(self):
        if self.colours is None:
            r, g, b = rgb_from_hsv(random.random(), self.sat, self.val)
            self.__colour = (r * 255, g * 255, b * 255)
            return

        count = len(self.colours)
        if self.order == "cycle":
            self.__index = (self.__index + 1) % count
        elif count > 1:
            # Pick from the others, so the colour always visibly changes
            self.__index = (self.__index + random.randrange(1, count)) % count
        self.__colour = self.colours[self.__index]

    def reset(self):
        self.__time = 0
        self.__index = -1
        self.__duration = self.__next_duration()
        self.__next_colour()
        if isinstance(self.effect, Updateable):
            self.effect.reset()

    def tick(self, delta_ms):
        # The player only ticks this wrapper, so pass the tick on to the inner effect
        if isinstance(self.effect, Updateable):
            self.effect.tick(delta_ms)

        self.__time += delta_ms
        if self.__time >= self.__duration:
            self.__time -= self.__duration
            self.__duration = self.__next_duration()
            self.__next_colour()

    def __call__(self):
        level = self.effect()
        r, g, b = self.__colour
        return (int(r * level), int(g * level), int(b * level))
