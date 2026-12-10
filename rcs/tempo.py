"""BPM, time signature and beat snapping. One tempo for the whole song for now."""

import math


class Tempo:
    def __init__(self, bpm=120.0, offset=0.0, beats_per_bar=4):
        self.bpm = bpm
        self.offset = offset  # time of the first beat, in seconds
        self.beats_per_bar = beats_per_bar

    @property
    def beat(self):
        return 60.0 / self.bpm

    def snap(self, t, div):
        """Round t to the nearest 1/div of a beat."""
        step = self.beat / div
        return self.offset + round((t - self.offset) / step) * step

    def lines(self, t0, t1, div):
        """(time, kind) for every grid line between t0 and t1. kind: 2 bar, 1 beat, 0 subdivision."""
        step = self.beat / div
        i = math.floor((t0 - self.offset) / step)
        while True:
            t = self.offset + i * step
            if t > t1:
                break
            if i % div == 0:
                beat_no = i // div
                yield t, 2 if beat_no % self.beats_per_bar == 0 else 1
            else:
                yield t, 0
            i += 1

    def bar_beat(self, t):
        """1-based bar and beat number at time t."""
        b = math.floor((t - self.offset) / self.beat + 1e-6)
        return b // self.beats_per_bar + 1, b % self.beats_per_bar + 1

    def to_json(self):
        return {"bpm": self.bpm, "offset": self.offset, "beats_per_bar": self.beats_per_bar}

    @classmethod
    def from_json(cls, d):
        return cls(float(d.get("bpm", 120)), float(d.get("offset", 0)), int(d.get("beats_per_bar", 4)))
