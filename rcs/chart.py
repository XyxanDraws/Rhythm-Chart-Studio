"""Charts for the three performers, plus the song's tempo.

A note is [time, button, end]. button 0 is the left button (Z), 1 the right one (X).
end == time for a tap, end > time for a hold.
"""

import json
import os

from .tempo import Tempo

PERFORMERS = ("susie", "kris", "ralsei")


class Chart:
    def __init__(self, notes=None):
        self.notes = notes or []

    def add(self, t, button, end=None):
        t = round(t, 3)
        end = t if end is None else round(max(end, t), 3)
        if self.at(t, button) is not None:
            return None
        note = [t, button, end]
        self.notes.append(note)
        self.notes.sort()
        return note

    def at(self, t, button, within=0.005, tails=False):
        """Index of the note on this button at time t (or whose hold covers t)."""
        best, best_d = None, within
        for i, (nt, nb, ne) in enumerate(self.notes):
            if nb != button:
                continue
            d = abs(nt - t)
            if tails and nt <= t <= ne:
                d = 0
            if d <= best_d:
                best, best_d = i, d
        return best

    def remove(self, i):
        del self.notes[i]


class Project:
    """Everything saved for one song."""

    def __init__(self):
        self.tempo = Tempo()
        self.charts = {p: Chart() for p in PERFORMERS}

    def to_json(self):
        return {
            "version": 2,
            "tempo": self.tempo.to_json(),
            "charts": {p: c.notes for p, c in self.charts.items()},
        }

    def from_json(self, d):
        if d.get("version", 1) == 1:
            # v0.1 only had Kris's taps: [time, lane]
            self.charts = {p: Chart() for p in PERFORMERS}
            self.charts["kris"].notes = sorted([float(t), int(b), float(t)] for t, b in d["notes"])
            return
        self.tempo = Tempo.from_json(d.get("tempo", {}))
        self.charts = {
            p: Chart(sorted([float(t), int(b), float(e)] for t, b, e in d["charts"].get(p, [])))
            for p in PERFORMERS
        }

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_json(), f)

    @classmethod
    def load(cls, path):
        p = cls()
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                p.from_json(json.load(f))
        return p


def chart_path(song_path):
    return os.path.splitext(song_path)[0] + ".chart.json"
