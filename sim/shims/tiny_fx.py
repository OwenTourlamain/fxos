"""Desktop stand-in for Pimoroni's tiny_fx.TinyFX: LEDs that remember their brightness, a silent WAV player."""

from picofx import RGBLED, PseudoLED


class SimLED(PseudoLED):
    def __init__(self):
        super().__init__()
        self.level = 0.0

    def brightness(self, b):
        self.level = min(1.0, max(0.0, b))


class SimWav:
    def __init__(self):
        self.playing = None
        self._volume = 1.0
        self.log = []
        self.peaks = {}          # file -> loudest volume it was played at

    @property
    def volume(self):
        return self._volume

    @volume.setter
    def volume(self, v):
        self._volume = v
        if self.playing:
            self.peaks[self.playing] = max(self.peaks.get(self.playing, 0.0), v)

    def play_wav(self, path, loop=False):
        self.playing = path
        self.log.append(path)

    def stop(self):
        self.playing = None

    def is_playing(self):
        return self.playing is not None


class TinyFX:
    def __init__(self, *a, **k):
        self.outputs = [SimLED() for _ in range(6)]
        self.rgb = RGBLED(SimLED(), SimLED(), SimLED())
        self.wav = SimWav()
        self.taps = 0

    def boot_taps(self):
        t, self.taps = self.taps, 0
        return t

    def clear(self):
        for o in self.outputs:
            o.off()
        self.rgb.off()

    def shutdown(self):
        self.clear()
        self.wav.stop()
