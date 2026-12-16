"""
fxos.mqtt - an MQTT connection that looks after itself.

    mqtt = Mqtt("client-id", host, user, password, will=("my/status", "offline"))
    mqtt.subscribe("my/topic/set", handler)      # handler(payload_str)
    mqtt.on_connect = announce                   # runs after every (re)connect
    mqtt.poll(wifi_up)                           # every frame

Subscriptions are remembered and renewed on reconnect. Drops are caught and
retried, so a broker restart never takes the board down.
"""

import sys
import time

from umqtt.simple import MQTTClient


class Mqtt:
    RETRY_MS = 10000
    CONNECT_TIMEOUT = 3          # seconds; well inside the 8 s watchdog, so a dead broker can't reset the board

    def __init__(self, client_id, host, user="", password="", will=None, keepalive=60):
        self.client_id = client_id
        self.host = host
        self.user = user or None
        self.password = password or None
        self.will = will                 # (topic, payload), sent retained by the broker if we vanish
        self.keepalive = keepalive
        self.on_connect = None
        self.connected = False
        self.__client = None
        self.__handlers = {}
        self.__last_try = None
        self.__last_ping = 0

    def subscribe(self, topic, handler):
        self.__handlers[topic] = handler
        if self.connected:
            try:
                self.__client.subscribe(topic)
            except OSError as e:
                self.__lost(e)

    def publish(self, topic, payload, retain=False):
        """Returns False (and drops the message) while disconnected."""
        if not self.connected:
            return False
        try:
            self.__client.publish(topic, payload, retain=retain)
            return True
        except OSError as e:
            self.__lost(e)
            return False

    def poll(self, network_up=True):
        if not self.host:
            return
        now = time.ticks_ms()

        if not self.connected:
            if network_up and (self.__last_try is None or time.ticks_diff(now, self.__last_try) >= self.RETRY_MS):
                self.__last_try = now
                try:
                    self.__connect()
                except OSError as e:
                    print("mqtt: connect failed -", e)
            return

        try:
            self.__client.check_msg()            # non-blocking: runs handlers for anything waiting
            if time.ticks_diff(now, self.__last_ping) >= self.keepalive * 500:
                self.__client.ping()
                self.__last_ping = now
        except OSError as e:
            self.__lost(e)

    # ---- internals --------------------------------------------------------
    def __connect(self):
        client = MQTTClient(self.client_id, self.host, user=self.user, password=self.password,
                            keepalive=self.keepalive)
        client.set_callback(self.__dispatch)
        if self.will:
            client.set_last_will(self.will[0], self.will[1], retain=True)
        client.connect(timeout=self.CONNECT_TIMEOUT)
        self.__client = client
        self.connected = True
        self.__last_ping = time.ticks_ms()
        for topic in self.__handlers:
            client.subscribe(topic)
        print("mqtt: connected to", self.host)
        if self.on_connect:
            self.on_connect()

    def __dispatch(self, topic, msg):
        handler = self.__handlers.get(topic.decode())
        if handler is None:
            return
        try:
            handler(msg.decode())
        except Exception as e:                   # a bad handler mustn't look like a dropped connection
            print("mqtt: handler for", topic.decode(), "failed:")
            sys.print_exception(e)

    def __lost(self, e):
        print("mqtt: connection lost -", e)
        self.connected = False
        try:
            self.__client.sock.close()
        except Exception:
            pass
