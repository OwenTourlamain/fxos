"""
fxos.sound - one WAV loop at a time, never cut off mid-sound.

    sound.cue("amb_city_traffic.wav", level=0.7, fade=2)   # crossfade to a loop
    sound.level(1.0, fade=0.2)                             # swell or dip the current loop
    sound.cue(None)                                        # fade to silence
    sound.cut()                                            # instant silence, for drama
    sound.volume = 0.5                                     # master volume (HA's volume control)
    sound.muted = True                                     # cues fade to silence until un-muted
    sound.gain = 0.5                                       # this scene plays at half the master volume
    sound.showcase = 0.5                                   # Showcase's own volume (HA), relative to master

update(dt) must run every frame; the stage does that for you.
A cue for a file that isn't on the board just fades to silence.
On a board with no speaker (enabled = False) every cue is silence.
"""

import os


class Soundtrack:
    def __init__(self, wav, directory="", volume=1.0, showcase=0.5):
        self.wav = wav
        self.directory = directory
        self.volume = volume     # master volume, 0-1 (HA's Volume)
        self.showcase = showcase # scenes Showcase plays on its own, 0-1 of master (HA's Showcase volume)
        self.gain = 1.0          # the playing scene's share of master; Showcase lowers it for its scenes
        self.file = None
        self.next = None
        self.vol = 0.0
        self.target = 0.0
        self.rate = 2.0
        self.muted = False       # while True, cues fade to silence instead (for auto-played scenes)
        self.enabled = True      # False on a board with no speaker (SPEAKER = False): nothing ever plays

    def has(self, name):
        try:
            os.stat(self.directory + name)
            return True
        except OSError:
            return False

    def cue(self, name, level=1.0, fade=0.6):
        if self.muted or not self.enabled:
            name = None
        if name is not None and not self.has(name):
            print("sound: missing", self.directory + name)
            name = None
        self.next = name
        self.level(level, fade)

    def level(self, level, fade=None):
        self.target = max(0.0, min(1.0, level))
        self.rate = 1 / fade if fade else 1000

    def cut(self):
        self.wav.stop()
        self.file = self.next = None
        self.vol = 0.0

    def update(self, delta_s):
        step = self.rate * delta_s
        if self.next != self.file:
            self.vol = max(0.0, self.vol - step) if self.file else 0.0
            if self.vol <= 0.0:                       # old loop has faded out: swap
                self.file = self.next
                if self.file:
                    self.wav.volume = 0.0
                    self.wav.play_wav(self.directory + self.file, loop=True)
                else:
                    self.wav.stop()
        elif self.vol < self.target:
            self.vol = min(self.target, self.vol + step)
        else:
            self.vol = max(self.target, self.vol - step)
        if self.file:
            self.wav.volume = max(0.0, min(1.0, self.vol * self.volume * self.gain))
