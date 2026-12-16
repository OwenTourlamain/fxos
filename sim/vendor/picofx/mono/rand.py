# SPDX-FileCopyrightText: 2026 Christopher Parrott for Pimoroni Ltd
#
# SPDX-License-Identifier: MIT

import random

from picofx import Updateable


class RandomFX(Updateable):
    """A new random brightness applied to every output each interval."""

    NAME = "random"
    CALLED = None
    TAKES = ("interval", "brightness_min", "brightness_max")

    def __init__(self, interval=0.05, brightness_min=0.0, brightness_max=1.0):
        self.interval = interval
        self.brightness_min = brightness_min
        self.brightness_max = brightness_max
        self._u_time = 0
        self._u_brightness = random.uniform(self.brightness_min, self.brightness_max)

    def __call__(self):
        return self._u_brightness

    def tick(self, delta_ms):
        self._u_time += delta_ms

        # Check if the interval has elapsed
        if self._u_time >= (self.interval * 1000):
            self._u_time -= (self.interval * 1000)

            self._u_brightness = random.uniform(self.brightness_min, self.brightness_max)


class RandomEachFX(Updateable):
    """A new random brightness for each individual output every interval."""

    NAME = "random_each"
    CALLED = "position"
    TAKES = ("interval", "brightness_min", "brightness_max")

    def __init__(self, interval=0.05, brightness_min=0.0, brightness_max=1.0):
        self.interval = interval
        self.brightness_min = brightness_min
        self.brightness_max = brightness_max
        self._u_time = 0
        # The brightness of each output, added to as each output requests its callable
        self._u_brightness = []

    def __call__(self, pos):
        # Add a brightness for every position up to this one, as positions may be requested out of order
        while len(self._u_brightness) <= pos:
            self._u_brightness.append(random.uniform(self.brightness_min, self.brightness_max))

        def fx():
            nonlocal pos
            return self._u_brightness[pos]
        return self, fx

    def tick(self, delta_ms):
        self._u_time += delta_ms

        # Check if the interval has elapsed
        if self._u_time >= (self.interval * 1000):
            self._u_time -= (self.interval * 1000)

            brightness = self._u_brightness
            for pos in range(len(brightness)):
                brightness[pos] = random.uniform(self.brightness_min, self.brightness_max)
