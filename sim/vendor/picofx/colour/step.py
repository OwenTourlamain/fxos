# SPDX-FileCopyrightText: 2026 Christopher Parrott for Pimoroni Ltd
#
# SPDX-License-Identifier: MIT

from picofx import Updateable, rgb_from_hsv


class HueStepFX(Updateable):
    """A colour that jumps to the next of its evenly spaced hues each interval."""

    NAME = "hue_step"
    CHROMATIC = True
    CALLED = None
    TAKES = ("interval", "hue", "sat", "val", "steps")

    def __init__(self, interval=1.0, hue=0.0, sat=1.0, val=1.0, steps=6):
        self.interval = interval
        self._u_start_hue = hue
        self._u_sat = sat
        self._u_val = val
        self._u_steps = steps
        self._u_current_step = 0
        self._u_time = 0

        self._u_stale = False
        self._u_mix()

    # Mix HSV into RGB, calculated whenever the step or a setting changes
    def _u_mix(self):
        hue = (self._u_start_hue + (self._u_current_step / self._u_steps)) % 1.0
        r, g, b = rgb_from_hsv(hue, self._u_sat, self._u_val)
        self._u_rgb = (int(r * 255), int(g * 255), int(b * 255))

    @property
    def start_hue(self):
        return self._u_start_hue

    @start_hue.setter
    def start_hue(self, value):
        self._u_start_hue = value
        self._u_stale = True

    @property
    def sat(self):
        return self._u_sat

    @sat.setter
    def sat(self, value):
        self._u_sat = value
        self._u_stale = True

    @property
    def val(self):
        return self._u_val

    @val.setter
    def val(self, value):
        self._u_val = value
        self._u_stale = True

    def __call__(self):
        return self._u_rgb

    def tick(self, delta_ms):
        self._u_time += delta_ms

        # Check if the interval has elapsed
        if self._u_time >= (self.interval * 1000):
            self._u_time -= (self.interval * 1000)

            self._u_current_step = (self._u_current_step + 1) % self._u_steps
            self._u_stale = True

        # A player ticks before it shows, so one mix here covers however many
        # settings moved since the last frame
        if self._u_stale:
            self._u_mix()
            self._u_stale = False
