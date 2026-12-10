"""A chart is just a sorted list of notes: [time, lane]. Lane 0 is left (Z), 1 is right (X)."""

import json
import os


class Chart:
    def __init__(self):
        self.notes = []

    def add(self, t, lane):
        t = round(t, 2)
        if self.at(t, lane) is None:
            self.notes.append([t, lane])
            self.notes.sort()

    def at(self, t, lane, within=0.005):
        for i, (nt, nl) in enumerate(self.notes):
            if nl == lane and abs(nt - t) <= within:
                return i
        return None

    def remove(self, i):
        del self.notes[i]

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "notes": self.notes}, f)

    @classmethod
    def load(cls, path):
        c = cls()
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                c.notes = sorted([float(t), int(lane)] for t, lane in json.load(f)["notes"])
        return c


def chart_path(song_path):
    return os.path.splitext(song_path)[0] + ".chart.json"
