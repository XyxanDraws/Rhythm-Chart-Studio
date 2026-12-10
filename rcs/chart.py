"""Charts for the three performers, plus the song's tempo and info.

A note is [time, type, end, flag].
  type 0 / 1: left (Z) / right (X) button. type 2: Susie's cymbal or Ralsei's clap.
  end == time for a tap, end > time for a hold.
  flag: extra value some charts carry (Kris's high note). Kept as-is for now.
"""

import json
import os

from .tempo import Tempo

PERFORMERS = ("susie", "kris", "ralsei")


class Chart:
    def __init__(self, notes=None):
        self.notes = notes or []

    def add(self, t, kind, end=None, flag=0):
        t = round(t, 3)
        end = t if end is None else round(max(end, t), 3)
        if self.at(t, kind) is not None:
            return None
        note = [t, kind, end, flag]
        self.notes.append(note)
        self.notes.sort()
        return note

    def at(self, t, kind, within=0.005, tails=False):
        """Index of the note of this type at time t (or whose hold covers t)."""
        best, best_d = None, within
        for i, n in enumerate(self.notes):
            if n[1] != kind:
                continue
            d = abs(n[0] - t)
            if tails and n[0] <= t <= n[2]:
                d = 0
            if d <= best_d:
                best, best_d = i, d
        return best

    def remove(self, i):
        del self.notes[i]


def _note(n):
    t, kind, end = float(n[0]), int(n[1]), float(n[2])
    return [t, kind, max(end, t), int(n[3]) if len(n) > 3 else 0]


class Project:
    """Everything saved for one song."""

    def __init__(self):
        self.name = ""
        self.audio = ""  # path to the .ogg
        self.tempo = Tempo()
        self.charts = {p: Chart() for p in PERFORMERS}
        self.ranks = None  # score needed for C, B, A, S, T
        # Enhanced Rhythm Songs: slot number, the original info lines and any files we don't
        # edit yet (lyrics, events, hard charts), so exporting doesn't lose them
        self.ers = {}
        self.neo = {}  # Lightner's Live NEO: header lines, version, and the text after the charts

    def to_json(self):
        return {
            "version": 4,
            "name": self.name,
            "audio": self.audio,
            "tempo": self.tempo.to_json(),
            "charts": {p: c.notes for p, c in self.charts.items()},
            "ranks": self.ranks,
            "ers": self.ers,
            "neo": self.neo,
        }

    def from_json(self, d):
        version = d.get("version", 1)
        self.charts = {p: Chart() for p in PERFORMERS}
        if version == 1:
            # v0.1 only had Kris's taps: [time, lane]
            self.charts["kris"].notes = sorted(_note([t, b, t]) for t, b in d["notes"])
            return
        self.name = d.get("name", "")
        self.audio = d.get("audio", "")
        self.tempo = Tempo.from_json(d.get("tempo", {}))
        for p in PERFORMERS:
            self.charts[p].notes = sorted(_note(n) for n in d["charts"].get(p, []))
        self.ranks = d.get("ranks")
        self.ers = d.get("ers", {})
        self.neo = d.get("neo", {})

    def save(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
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
