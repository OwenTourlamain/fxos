"""
fxos.net - Wi-Fi that never blocks.

poll() is called every frame: it notices drops and retries in the background,
so the lights and scenes keep running whatever the network is doing.
"""

import time

import network


class Wifi:
    RETRY_MS = 20000

    def __init__(self, ssid, password):
        self.ssid = ssid
        self.password = password
        self.wlan = network.WLAN(network.STA_IF)
        self.wlan.active(True)
        self.__last_try = None
        self.__was_up = False

    def is_up(self):
        return self.wlan.isconnected()

    def ip(self):
        return self.wlan.ifconfig()[0]

    def poll(self):
        """Returns True while connected. Starts or retries a connection when it isn't."""
        up = self.wlan.isconnected()
        if up != self.__was_up:
            print("wifi:", "up at " + self.ip() if up else "lost")
            self.__was_up = up
            if up:
                # Power saving off, so HA commands land promptly. Done once connected:
                # straight after active(True) the radio isn't ready and the call times out
                try:
                    self.wlan.config(pm=0xA11140)
                except Exception as e:
                    print("wifi: couldn't turn power saving off -", e)
        if up or not self.ssid:
            return up

        now = time.ticks_ms()
        if self.__last_try is None or time.ticks_diff(now, self.__last_try) >= self.RETRY_MS:
            self.__last_try = now
            print("wifi: connecting to", self.ssid)
            try:
                self.wlan.connect(self.ssid, self.password)   # returns at once; joins in the background
            except OSError as e:
                print("wifi:", e)
        return False