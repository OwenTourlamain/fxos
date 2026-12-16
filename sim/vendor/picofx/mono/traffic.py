# SPDX-FileCopyrightText: 2026 Christopher Parrott for Pimoroni Ltd
#
# SPDX-License-Identifier: MIT

from picofx import Updateable


class TrafficLightFX(Updateable):
    """A traffic light that steps from red through red and amber to green and then amber."""

    NAME = "traffic_light"
    CALLED = ("red", "amber", "green")
    TAKES = ("red_interval", "red_amber_interval", "green_interval", "amber_interval")

    def __init__(self, red_interval=10, red_amber_interval=5, green_interval=10, amber_interval=5):
        self._u_states = [
            ((1, 0, 0), int(red_interval * 1000)),          # Red
            ((1, 1, 0), int(red_amber_interval * 1000)),    # Red + Amber
            ((0, 0, 1), int(green_interval * 1000)),        # Green
            ((0, 1, 0), int(amber_interval * 1000))         # Amber
        ]
        self._u_index = 0  # Start with Red state
        self._u_time = 0  # Track time since the last state change
        self._u_state = list(self._u_states[self._u_index][0])
        self._u_interval = self._u_states[self._u_index][1]

    def red(self):
        def fx():
            return self._u_state[0]
        return self, fx

    def amber(self):
        def fx():
            return self._u_state[1]
        return self, fx

    def green(self):
        def fx():
            return self._u_state[2]
        return self, fx

    def tick(self, delta_ms):
        self._u_time += delta_ms

        # Check if the interval has elapsed
        if self._u_time >= self._u_interval:
            self._u_time -= self._u_interval

            self._u_index = (self._u_index + 1) % len(self._u_states)
            self._u_state = list(self._u_states[self._u_index][0])
            self._u_interval = self._u_states[self._u_index][1]
