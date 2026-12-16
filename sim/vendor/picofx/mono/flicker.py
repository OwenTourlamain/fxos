# SPDX-FileCopyrightText: 2026 Christopher Parrott for Pimoroni Ltd
#
# SPDX-License-Identifier: MIT

import random

from picofx import Updateable


class FlickerFX(Updateable):
    """A flicker shared by every output it drives, all dimming at the same moments."""

    NAME = "flicker"
    CALLED = None
    TAKES = ("brightness", "dimness", "bright_min", "bright_max", "dim_min", "dim_max")

    def __init__(self, brightness=1.0, dimness=0.5, bright_min=0.05, bright_max=0.1, dim_min=0.02, dim_max=0.04):
        self.brightness = brightness
        self.dimness = dimness
        self.bright_min = bright_min
        self.bright_max = bright_max
        self.dim_min = dim_min
        self.dim_max = dim_max

        self._u_is_dim = False
        self._u_bright_dur = 0
        self._u_dim_dur = 0
        self._u_time = 0
        self._u_dim = brightness * (1.0 - dimness)

    def __call__(self):
        return self._u_dim if self._u_is_dim else self.brightness

    def tick(self, delta_ms):
        self._u_time += delta_ms

        if self._u_is_dim:
            # Check if the dim duration has elapsed
            if self._u_time >= self._u_dim_dur:
                self._u_time -= self._u_dim_dur

                self._u_bright_dur = int(random.uniform(self.bright_min, self.bright_max) * 1000)
                self._u_is_dim = False

        else:
            # Only attempt to flicker if not in bright period
            if self._u_time >= self._u_bright_dur:
                self._u_time -= self._u_bright_dur

                self._u_dim_dur = int(random.uniform(self.dim_min, self.dim_max) * 1000)
                self._u_is_dim = True

        # Calculated once a frame, where __call__ would be once a channel
        self._u_dim = self.brightness * (1.0 - self.dimness)


class FlickerEachFX(Updateable):
    """A flicker for every output, each dimming at its own moments."""

    NAME = "flicker_each"
    CALLED = "position"
    TAKES = ("brightness", "dimness", "bright_min", "bright_max", "dim_min", "dim_max")

    def __init__(self, brightness=1.0, dimness=0.5, bright_min=0.05, bright_max=0.1, dim_min=0.02, dim_max=0.04):
        self.brightness = brightness
        self.dimness = dimness
        self.bright_min = bright_min
        self.bright_max = bright_max
        self.dim_min = dim_min
        self.dim_max = dim_max

        # The state of each output, added to as each output requests its callable
        self._u_is_dim = []
        self._u_time = []
        self._u_duration = []
        self._u_dim = brightness * (1.0 - dimness)

    def __call__(self, pos):
        # Add state for every position up to this one, as positions may be requested out of order
        while len(self._u_is_dim) <= pos:
            self._u_is_dim.append(False)
            self._u_time.append(0)
            # Start with a random bright period, so the outputs do not all flicker together
            self._u_duration.append(int(random.uniform(0, self.bright_max) * 1000))

        def fx():
            nonlocal pos
            return self._u_dim if self._u_is_dim[pos] else self.brightness
        return self, fx

    def tick(self, delta_ms):
        # Held locally, so each list is looked up once a frame
        is_dim = self._u_is_dim
        time = self._u_time
        duration = self._u_duration

        for pos in range(len(is_dim)):
            elapsed = time[pos] + delta_ms

            # Check if this output's current period has elapsed
            if elapsed >= duration[pos]:
                elapsed -= duration[pos]

                if is_dim[pos]:
                    # A dim period has ended, so a bright one follows
                    duration[pos] = int(random.uniform(self.bright_min, self.bright_max) * 1000)
                else:
                    # A bright period has ended, so a dim one follows
                    duration[pos] = int(random.uniform(self.dim_min, self.dim_max) * 1000)

                is_dim[pos] = not is_dim[pos]

            time[pos] = elapsed

        # Calculated once a frame, where __call__ would be once a channel
        self._u_dim = self.brightness * (1.0 - self.dimness)
