"""
fxos.ha - presents the board to Home Assistant over MQTT discovery, and turns HA's
commands into runtime requests. The runtime knows nothing about MQTT.

One device, base topic fxos/<machine uid> (unchanged from the prototype, so the
Sanctum's entity IDs stay the same):

  light   (the diorama)    JSON schema: on/off, brightness, hs, colour temperature, effect
                           colour or temperature -> request("intent", "colour", plan(...))
                           effect = a loop scene NAME -> drop the colour, request("mode", key)
                           plain on -> drop the colour, resume the mode
  select  Mode             loop scene NAMEs                       -> request("mode", key)
  button  <once scene>     one per once scene                     -> request("once", key)
  number  Volume           0-100, master volume
  number  Showcase volume  0-100, scenes Showcase plays on its own, as a share of Volume
  (HA sends both numbers retained, so the board gets them back after a restart;
  a board with SPEAKER = False has neither)
  sensor  Scene            NAME of what's playing, or "Off"
  diagnostics: sensor Firmware, sensor Last error, button Restart (restarting also checks for updates)

The light is a normal colour light, so HA can target it by area or label like any other
("turn the bedroom lights blue"). The board decides what a colour means for its outputs
(fxos.intents) and advertises what it has on <base>/capabilities, which HA shows as the
light's attributes. One brightness covers both scenes and colours. A board whose lights are
all on/off only (fxos.intents.on_off_only) gets a plain on/off light: no brightness or colour.
The light keeps the prototype's "display" unique_id, so its entity ID doesn't change; the
old Colour override light is removed from HA.
"""

import json

import machine

from fxos.health import status

from fxos.intents import capabilities, on_off_only, plan

COLOUR_EFFECT = "Solid colour"           # the light's effect while a colour is showing
VIBE_EFFECT = "Vibe"                     # a colour, with the board's VIBE lights always taking part
MIN_KELVIN, MAX_KELVIN = 2000, 6500


def board_uid():
    """fxos_<machine uid>: the MQTT client id and the prefix of every unique_id."""
    return "fxos_" + "".join("{:02x}".format(b) for b in machine.unique_id())


def _percent(payload, current):
    """HA's 0-100 as 0-1; a payload that isn't a number keeps the current value."""
    try:
        return max(0.0, min(100.0, float(payload))) / 100
    except ValueError:
        return current


class HomeAssistant:
    def __init__(self, runtime, mqtt, settings, sound):
        self.runtime = runtime
        self.mqtt = mqtt
        self.settings = settings
        self.sound = sound
        self.uid = board_uid()
        self.base = "fxos/" + self.uid[5:]
        # The last colour HA set, so its picker shows it and "Solid colour" can bring it back
        self.colour_mode = "hs"
        self.vibe = False                    # is the colour showing as Vibe?
        self.hue, self.sat, self.kelvin = 280.0, 90.0, 2700
        self.on_off = on_off_only(settings["CHANNELS"], settings["RGB_LIGHT"])
        self.speaker = settings["SPEAKER"]

        mqtt.will = (self.base + "/status", "offline")
        mqtt.on_connect = self.announce
        handlers = [("light/set", self.on_light), ("mode/set", self.on_mode), ("play", self.on_play),
                    ("restart", self.on_restart)]
        if self.speaker:
            handlers += [("volume/set", self.on_volume), ("showcase_volume/set", self.on_showcase_volume)]
        for topic, handler in handlers:
            mqtt.subscribe(self.base + "/" + topic, handler)
        mqtt.subscribe("homeassistant/status", self.on_ha_status)
        runtime.listeners.append(lambda rt: self.publish_state())

    # ---- commands --------------------------------------------------------
    def on_light(self, payload):
        """HA's JSON light schema: {"state", "brightness", "color": {"h", "s"}, "color_temp", "effect"}"""
        data = json.loads(payload)
        rt = self.runtime
        if data.get("state") == "OFF":
            rt.power(False)
            return
        was_on = rt.on
        rt.power(True)
        if "brightness" in data:
            rt.set_brightness(int(data["brightness"]))
        colour = data.get("color") or {}
        effect = data.get("effect")
        if "h" in colour:
            self.colour_mode, self.hue, self.sat = "hs", float(colour["h"]), float(colour["s"])
            self.vibe = effect == VIBE_EFFECT and bool(self.settings["VIBE"])
            self.show_colour()
        elif "color_temp" in data:
            self.colour_mode, self.kelvin = "color_temp", int(data["color_temp"])
            self.vibe = False
            self.show_colour()
        elif effect is not None:
            if effect == COLOUR_EFFECT:
                self.vibe = False
                self.show_colour()
            elif effect == VIBE_EFFECT and self.settings["VIBE"]:
                self.vibe = True
                if self.colour_mode != "hs":
                    self.colour_mode = "hs"         # Vibe is about colour: back to the last hs
                self.show_colour()
            else:
                key = self.__key_for_name(effect, "loop")
                if key is not None:
                    rt.request("mode", key)         # mode first, so dropping the colour starts it once
                    rt.clear("intent")
        elif "brightness" not in data or not was_on:
            rt.clear("intent")                  # plain "on": back to the scene
        self.publish_state()

    def show_colour(self):
        """Play the last colour HA set, mapped onto this board's lights."""
        if self.colour_mode == "hs":
            params = plan(self.settings["CHANNELS"], hs=(self.hue, self.sat),
                          rgb_light=self.settings["RGB_LIGHT"],
                          palette=self.settings["VIBE"] if self.vibe else None)
        else:
            params = plan(self.settings["CHANNELS"], kelvin=self.kelvin,
                          rgb_light=self.settings["RGB_LIGHT"])
        self.runtime.request("intent", "colour", params)

    def showing_colour(self):
        intent = self.runtime.layers["intent"]
        return bool(intent) and intent[0] == "colour"

    def on_mode(self, payload):
        key = self.__key_for_name(payload, "loop")
        if key is not None:
            self.runtime.request("mode", key)

    def on_play(self, payload):
        self.runtime.request("once", payload)

    def on_volume(self, payload):
        self.sound.volume = _percent(payload, self.sound.volume)
        self.publish_state()

    def on_showcase_volume(self, payload):
        self.sound.showcase = _percent(payload, self.sound.showcase)
        self.publish_state()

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

        scenes = self.runtime.scenes.values()
        loops = sorted(s.name for s in scenes if s.mode == "loop")

        light = {
            "name": None, "icon": "mdi:home-lightbulb", "schema": "json",   # named after the device
            "command_topic": b + "/light/set", "state_topic": b + "/light",
            "json_attributes_topic": b + "/capabilities"}
        if self.on_off:
            light.update({"supported_color_modes": ["onoff"], "effect": bool(loops), "effect_list": loops})
        else:
            light.update({
                "brightness": True, "brightness_scale": 255,
                "supported_color_modes": ["hs", "color_temp"], "color_temp_kelvin": True,
                "min_kelvin": MIN_KELVIN, "max_kelvin": MAX_KELVIN,
                "effect": True,
                "effect_list": loops + [COLOUR_EFFECT] + ([VIBE_EFFECT] if self.settings["VIBE"] else [])})
        config("light", "display", light)
        if loops:
            config("select", "mode", {
                "name": "Mode", "icon": "mdi:theater",
                "command_topic": b + "/mode/set", "state_topic": b + "/mode", "options": loops})

        for scene in scenes:
            if scene.mode == "once":
                config("button", "play_" + scene.key, {
                    "name": scene.name, "icon": scene.icon or "mdi:play-circle",
                    "command_topic": b + "/play", "payload_press": scene.key})

        # retain: HA's last setting waits on the broker and comes back when the board restarts.
        # With no speaker there are no volume controls (an empty config removes any HA has)
        if self.speaker:
            config("number", "volume", {
                "name": "Volume", "icon": "mdi:volume-high", "min": 0, "max": 100, "step": 5,
                "unit_of_measurement": "%", "retain": True,
                "command_topic": b + "/volume/set", "state_topic": b + "/volume"})
        else:
            for key in ("volume", "showcase_volume"):
                self.mqtt.publish("homeassistant/number/{}/{}/config".format(self.uid, key), "", retain=True)
        if (self.speaker and any(s.mode == "once" and s.auto for s in scenes)
                and "showcase" in self.runtime.scenes):
            config("number", "showcase_volume", {
                "name": "Showcase volume", "icon": "mdi:theater", "min": 0, "max": 100, "step": 5,
                "unit_of_measurement": "%", "retain": True,
                "command_topic": b + "/showcase_volume/set", "state_topic": b + "/showcase_volume"})

        config("sensor", "scene", {"name": "Scene", "icon": "mdi:movie-open", "state_topic": b + "/scene"})

        # The prototype's separate Colour override light is now part of the light above
        self.mqtt.publish("homeassistant/light/{}/override/config".format(self.uid), "", retain=True)

        config("sensor", "firmware", {
            "name": "Firmware", "icon": "mdi:chip", "entity_category": "diagnostic",
            "state_topic": b + "/firmware", "json_attributes_topic": b + "/firmware_attrs"})
        config("sensor", "last_error", {
            "name": "Last error", "icon": "mdi:alert-circle-outline", "entity_category": "diagnostic",
            "state_topic": b + "/last_error", "json_attributes_topic": b + "/runtime"})
        config("button", "restart", {
            "name": "Restart", "icon": "mdi:restart", "entity_category": "diagnostic",
            "command_topic": b + "/restart", "payload_press": "restart"})

        self.mqtt.publish(b + "/capabilities", json.dumps(
            capabilities(self.settings["CHANNELS"], self.settings["RGB_LIGHT"])), retain=True)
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
        light = {"state": "ON" if rt.on else "OFF",
                 "effect": ((VIBE_EFFECT if self.vibe else COLOUR_EFFECT) if self.showing_colour()
                            else (mode.name if mode else None))}
        if self.on_off:
            light["color_mode"] = "onoff"
        else:
            light.update({"brightness": rt.brightness, "color_mode": self.colour_mode,
                          "color": {"h": self.hue, "s": self.sat}, "color_temp": self.kelvin})
        self.mqtt.publish(b + "/light", json.dumps(light), retain=True)
        values = [("mode", mode.name if mode else ""), ("scene", playing.name if playing else "Off")]
        if self.speaker:
            values += [("volume", str(int(self.sound.volume * 100 + 0.5))),
                       ("showcase_volume", str(int(self.sound.showcase * 100 + 0.5)))]
        for topic, value in values:
            self.mqtt.publish(b + "/" + topic, value, retain=True)
        err = rt.last_error
        self.mqtt.publish(b + "/last_error", "{}: {}".format(*err)[:250] if err else "none", retain=True)
        self.mqtt.publish(b + "/runtime", json.dumps(rt.state()), retain=True)
