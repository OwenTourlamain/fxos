"""
fxos.loop - the main loop, the same on every board. Started by fxos.runtime.run().

Every frame (FPS, default 25): network housekeeping (never blocks), the Boot button,
one step of the playing scene, sound fades, the watchdog. After HEALTHY_AFTER seconds
of clean running it tells the boot loader this update is good.
"""

import gc
import time

from fxos import catalog, health
from fxos.config import settings
from fxos.runtime import Runtime
from fxos.stage import Stage


def _watchdog(log):
    if not settings["WATCHDOG"]:
        return None
    try:
        from machine import WDT
        return WDT(timeout=8000)
    except Exception as e:
        log("loop: no watchdog: {!r}".format(e))
        return None


def build(tiny, log=print):
    """Stage + scenes + runtime, without the network. The simulator uses this too."""
    stage = Stage(tiny, settings["CHANNELS"], settings["SOUND_DIR"], settings["VOLUME"],
                  settings["CHANNEL_GAIN"], settings["SHOWCASE_VOLUME"])
    stage.sound.enabled = settings["SPEAKER"]
    scenes, errors = catalog.load(log=log)
    rt = Runtime(scenes, stage, settings["DEFAULT_SCENE"], log=log)
    if errors:
        key, err = sorted(errors.items())[0]
        rt.last_error = (key, "failed to load: " + err)
    return stage, rt


def main():
    from tiny_fx import TinyFX
    from timing import Pacer

    from fxos.ha import HomeAssistant, board_uid
    from fxos.mqtt import Mqtt
    from fxos.net import Wifi

    stage, rt = build(TinyFX())
    wifi = Wifi(settings["WIFI_SSID"], settings["WIFI_PASSWORD"])
    mqtt = Mqtt(board_uid(), settings["MQTT_HOST"], settings["MQTT_USER"], settings["MQTT_PASSWORD"])
    ha = HomeAssistant(rt, mqtt, settings, stage.sound)

    frame_ms = int(1000 / settings["FPS"])
    healthy_ms = int(settings["HEALTHY_AFTER"] * 1000)
    wdt = _watchdog(print)
    started = last = last_gc = time.ticks_ms()
    marked = False
    try:
        rt.resume()
        pacer = Pacer(frame_ms / 1000)
        while True:
            now = time.ticks_ms()
            delta = time.ticks_diff(now, last) / 1000
            last = now
            if wdt:
                wdt.feed()

            mqtt.poll(wifi.poll())
            if stage.tiny.boot_taps() % 2:
                action = settings["BOOT_BUTTON"]
                if action == "toggle":
                    rt.power(not rt.on)
                else:
                    rt.request("once", action)
            rt.step()
            stage.update(delta)

            if not marked and time.ticks_diff(now, started) >= healthy_ms:
                marked = True
                health.mark_good()
                print("loop: healthy after {} s".format(settings["HEALTHY_AFTER"]))
            if time.ticks_diff(now, last_gc) >= 5000:
                last_gc = now
                gc.collect()
            pacer.hold()
    finally:
        stage.shutdown()
