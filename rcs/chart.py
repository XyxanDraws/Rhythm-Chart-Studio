"""One performer's notes plus their undo history."""

import copy
import time


class Chart:
    def __init__(self, notes=None, sections=None, uses_range=False):
        self.notes = notes or []  # [time, type, end, anim]
        self.sections = sections or []
        self.uses_range = uses_range
        self.undo = []
        self.redo = []
        self.dirty = False

    def push(self):
        self.last_push = time.time()
        self.undo.append(copy.deepcopy(self.notes))
        if len(self.undo) > 300:
            self.undo.pop(0)
        self.redo.clear()
        self.dirty = True

    def sort(self):
        self.notes.sort(key=lambda n: n[0])

    def to_json(self):
        return {"notes": self.notes, "sections": self.sections, "uses_range": self.uses_range}

    @staticmethod
    def from_json(d):
        return Chart([list(n) for n in d.get("notes", [])], d.get("sections", []), d.get("uses_range", False))
