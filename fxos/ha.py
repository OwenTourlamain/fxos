"""
fxos.ha - presents the board to Home Assistant over MQTT discovery, and turns HA's
commands into runtime requests. The runtime knows nothing about MQTT.

One device, base topic fxos/<machine uid> (unchanged from the prototype, so the
Sanctum's entity IDs stay the same):

  light   Display          power + brightness                     -> runtime.power / set_brightness
  select  Mode             loop scene NAMEs                       -> request("mode", key)
  button  <once scene>     one per once scene                     -> request("once", key)
  light   Colour override  hs + brightness (JSON schema)          -> request("intent", "colour", ...)
  number  Volume           0-100
  sensor  Scene            NAME of what's playing, or "Off"
  diagnostics: sensor Firmware, sensor Last error, button Restart (restarting also checks for updates)
"""

import json

import machine

from fxos.health import status

try:
    from fxos.intents import plan          # from the light intents work, when it's installed
except ImportError:
    plan = None

try:
    from picofx import rgb_from_hsv
except ImportError:
    rgb_from_hsv = None


def board_uid():
    """fxos_<machine uid>: the MQTT client id and the prefix of every unique_id."""
    return "fxos_" + "".join("{:02x}".format(b) for b in machine.unique_id())


class HomeAssistant:
    def __init__(self, runtime, mqtt, settings, sound):
        self.runtime = runtime
        self.mqtt = mqtt
        self.settings = settings
        self.sound = sound
        self.uid = board_uid()
        self.base = "fxos/" + self.uid[5:]
        # The override light's own state, so HA's colour picker shows what it last set
        self.hue, self.sat, self.level = 280.0, 90.0, 128

        mqtt.will = (self.base + "/status", "offline")
        mqtt.on_connect = self.announce
        for topic, handler in (("power/set", self.on_power), ("brightness/set", self.on_brightness),
                               ("mode/set", self.on_mode), ("play", self.on_play),
                               ("volume/set", self.on_volume), ("override/set", self.on_override),
                               ("restart", self.on_restart)):
            mqtt.subscribe(self.base + "/" + topic, handler)
        mqtt.subscribe("homeassistant/status", self.on_ha_status)
        runtime.listeners.append(lambda rt: self.publish_state())

    # ---- commands --------------------------------------------------------
    def on_power(self, payload):
        self.runtime.power(payload == "ON")

    def on_brightness(self, payload):
        self.runtime.set_brightness(int(payload))

    def on_mode(self, payload):
        key = self.__key_for_name(payload, "loop")
        if key is not None:
            self.runtime.request("mode", key)

    def on_play(self, payload):
        self.runtime.request("once", payload)

    def on_volume(self, payload):
        self.sound.volume = max(0, min(100, float(payload))) / 100
        self.publish_state()

    def on_override(self, payload):
        """HA's JSON light schema: {"state": "ON", "color": {"h": .., "s": ..}, "brightness": ..}"""
        data = json.loads(payload)
        colour = data.get("color") or {}
        if "h" in colour:
            self.hue = float(colour["h"])
            self.sat = float(colour["s"])
        if "brightness" in data:
            self.level = max(1, min(255, int(data["brightness"])))
        if data.get("state") != "ON":
            self.runtime.clear("intent")
            self.publish_state()
            return
        level = self.level / 255
        if plan is not None:
            params = plan(self.settings["CHANNELS"], hs=(self.hue, self.sat), level=level,
                          rgb_light=self.settings["RGB_LIGHT"])
        else:                                   # RGB only, as the prototype did
            r, g, b = rgb_from_hsv(self.hue / 360, self.sat / 100, 1.0)
            params = {"rgb": (int(r * 255), int(g * 255), int(b * 255)), "level": level, "channels": {}}
        self.runtime.request("intent", "colour", params)

    def on_restart(self, payload):
        print("ha: restart requested")
        machine.reset()                         # the boot loader checks for updates on every boot

    def on_ha_status(self, payload):
        if payload == "online":                 # HA restarted: introduce ourselves again
            self.announce()

    def __key_for_name(self, name, mode):
        for key, scene in self.runtime.scenes.items():
            if scene.name == name and scene.mode == mode:
                return key
        print("ha: no {} scene called {!r}".format(mode, name))
        return None

    # ---- telling HA ------------------------------------------------------
    def announce(self):
        """MQTT discovery for every entity, then the current state."""
        b = self.base
        st = status()
        device = {"identifiers": [self.uid], "name": self.settings["DEVICE_NAME"],
                  "manufacturer": "Pimoroni", "model": "Tiny FX W",
                  "sw_version": "fxos {}".format(st.get("version", "?"))}
        common = {"availability_topic": b + "/status", "device": device}

        def config(component, object_id, body):
            body.update(common)
            body["unique_id"] = "{}_{}".format(self.uid, object_id)
            self.mqtt.publish("homeassistant/{}/{}/{}/config".format(component, self.uid, object_id),
                              json.dumps(body), retain=True)

        config("light", "display", {
            "name": "Display", "icon": "mdi:home-lightbulb",
            "command_topic": b + "/power/set", "state_topic": b + "/power",
            "brightness_command_topic": b + "/brightness/set", "brightness_state_topic": b + "/brightness",
            "brightness_scale": 255, "on_command_type": "brightness"})

        scenes = self.runtime.scenes.values()
        loops = sorted(s.name for s in scenes if s.mode == "loop")
        if loops:
            config("select", "mode", {
                "name": "Mode", "icon": "mdi:theater",
                "command_topic": b + "/mode/set", "state_topic": b + "/mode", "options": loops})

        for scene in scenes:
            if scene.mode == "once":
                config("button", "play_" + scene.key, {
                    "name": scene.name, "icon": scene.icon or "mdi:play-circle",
                    "command_topic": b + "/play", "payload_press": scene.key})

        config("number", "volume", {
            "name": "Volume", "icon": "mdi:volume-high", "min": 0, "max": 100, "step": 5,
            "unit_of_measurement": "%",
            "command_topic": b + "/volume/set", "state_topic": b + "/volume"})

        config("sensor", "scene", {"name": "Scene", "icon": "mdi:movie-open", "state_topic": b + "/scene"})

        if "colour" in self.runtime.scenes:
            config("light", "override", {
                "name": "Colour override", "icon": "mdi:palette", "schema": "json",
                "command_topic": b + "/override/set", "state_topic": b + "/override",
                "supported_color_modes": ["hs"], "brightness": True, "brightness_scale": 255})

        config("sensor", "firmware", {
            "name": "Firmware", "icon": "mdi:chip", "entity_category": "diagnostic",
            "state_topic": b + "/firmware", "json_attributes_topic": b + "/firmware_attrs"})
        config("sensor", "last_error", {
            "name": "Last error", "icon": "mdi:alert-circle-outline", "entity_category": "diagnostic",
            "state_topic": b + "/last_error", "json_attributes_topic": b + "/runtime"})
        config("button", "restart", {
            "name": "Restart", "icon": "mdi:restart", "entity_category": "diagnostic",
            "command_topic": b + "/restart", "payload_press": "restart"})

        self.mqtt.publish(b + "/status", "online", retain=True)
        self.mqtt.publish(b + "/firmware", str(st.get("version", "?"))[:12], retain=True)
        self.mqtt.publish(b + "/firmware_attrs", json.dumps(st), retain=True)
        self.publish_state()

    def publish_state(self):
        if not self.mqtt.connected:
            return
        b = self.base
        rt = self.runtime
        playing = rt.playing()
        mode = rt.mode_scene()
        for topic, value in (("power", "ON" if rt.on else "OFF"),
                             ("brightness", str(rt.brightness)),
                             ("mode", mode.name if mode else ""),
                             ("volume", str(int(self.sound.volume * 100 + 0.5))),
                             ("scene", playing.name if playing else "Off")):
            self.mqtt.publish(b + "/" + topic, value, retain=True)
        intent = rt.layers["intent"]
        self.mqtt.publish(b + "/override", json.dumps({
            "state": "ON" if intent and intent[0] == "colour" else "OFF", "color_mode": "hs",
            "brightness": self.level, "color": {"h": self.hue, "s": self.sat}}), retain=True)
        err = rt.last_error
        self.mqtt.publish(b + "/last_error", "{}: {}".format(*err)[:250] if err else "none", retain=True)
        self.mqtt.publish(b + "/runtime", json.dumps(rt.state()), retain=True)
