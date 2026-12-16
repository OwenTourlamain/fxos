# SPDX-FileCopyrightText: 2026 Christopher Parrott for Pimoroni Ltd
#
# SPDX-License-Identifier: MIT

from picofx import rgb_from_hsv


class RGBFX:
    """A steady colour set by its red, green and blue."""

    NAME = "rgb"
    CHROMATIC = True
    CALLED = None
    TAKES = ("red", "green", "blue")

    def __init__(self, red=255, green=255, blue=255):
        # Set through the properties, each of which reads the other two, so all
        # three exist before the first is written
        self._u_red = self._u_green = self._u_blue = 0
        self.red = red
        self.green = green
        self.blue = blue

    @property
    def red(self):
        return self._u_red

    @red.setter
    def red(self, value):
        self._u_red = int(max(min(value, 255), 0))
        self._u_rgb = (self._u_red, self._u_green, self._u_blue)

    @property
    def green(self):
        return self._u_green

    @green.setter
    def green(self, value):
        self._u_green = int(max(min(value, 255), 0))
        self._u_rgb = (self._u_red, self._u_green, self._u_blue)

    @property
    def blue(self):
        return self._u_blue

    @blue.setter
    def blue(self, value):
        self._u_blue = int(max(min(value, 255), 0))
        self._u_rgb = (self._u_red, self._u_green, self._u_blue)

    def __call__(self):
        return self._u_rgb


class HSVFX:
    """A steady colour set by its hue, saturation and value."""

    NAME = "hsv"
    CHROMATIC = True
    CALLED = None
    TAKES = ("hue", "sat", "val")

    def __init__(self, hue=0.0, sat=1.0, val=1.0):
        self._u_hue = hue
        self._u_sat = sat
        self._u_val = val
        self._u_mix()

    # Mix HSV into RGB, calculated whenever a setting changes
    def _u_mix(self):
        r, g, b = rgb_from_hsv(self._u_hue, self._u_sat, self._u_val)
        self._u_rgb = (int(r * 255), int(g * 255), int(b * 255))

    @property
    def hue(self):
        return self._u_hue

    @hue.setter
    def hue(self, value):
        self._u_hue = value
        self._u_mix()

    @property
    def sat(self):
        return self._u_sat

    @sat.setter
    def sat(self, value):
        self._u_sat = value
        self._u_mix()

    @property
    def val(self):
        return self._u_val

    @val.setter
    def val(self, value):
        self._u_val = value
        self._u_mix()

    def __call__(self):
        return self._u_rgb
