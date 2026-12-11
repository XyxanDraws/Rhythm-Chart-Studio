"""Beat math that mirrors the game's tempo map (bpm changes + time signature changes)."""

import math


def round_to_beat(t, bpm, div=4, offset=0.0):
    """Snap t to the nearest 1/div of a beat, counted from offset."""
    if bpm <= 0:
        return t
    step = 60.0 / bpm / div
    return round((t - offset) / step) * step + offset


class TempoMap:
    def __init__(self, bpm, signature, bpm_changes=None, ts_changes=None, length=0.0):
        self.bpm = float(bpm)
        self.signature = float(signature)
        self.bpm_changes = sorted([list(map(float, x)) for x in (bpm_changes or [])])  # [time, bpm]
        self.ts_changes = sorted([list(map(float, x)) for x in (ts_changes or [])])  # [time, sig]
        self.length = float(length)
        self._build()

    def _build(self):
        times = {0.0}
        times.update(t for t, _ in self.bpm_changes)
        times.update(t for t, _ in self.ts_changes)
        segs = []
        for s in sorted(times):
            segs.append([s, self.bpm_at(s), self.sig_at(s)])
        # merge segments where nothing actually changes
        explicit = {t for t, _ in self.bpm_changes} | {t for t, _ in self.ts_changes}
        merged = []
        for s in segs:
            # an explicit change restarts the bar count even if nothing else changes (first beat)
            if merged and merged[-1][1] == s[1] and merged[-1][2] == s[2] and s[0] not in explicit:
                continue
            merged.append(s)
        self.segments = merged  # [start, bpm, sig]

    def bpm_at(self, t):
        b = self.bpm
        for ct, cb in self.bpm_changes:
            if t + 1e-9 >= ct:
                b = cb
        return b

    def sig_at(self, t):
        s = self.signature
        for ct, cs in self.ts_changes:
            if t + 1e-9 >= ct:
                s = cs
        return s

    def segment_at(self, t):
        seg = self.segments[0]
        for s in self.segments:
            if t + 1e-9 >= s[0]:
                seg = s
        return seg

    def snap(self, t, div=4):
        seg = self.segment_at(t)
        return round_to_beat(t, seg[1], div, seg[0])

    def meter_at(self, t):
        seg = self.segment_at(t)
        return 60.0 / seg[1] * seg[2]

    def lines(self, t0, t1):
        """Yield (time, is_bar, bar_number) for grid lines between t0 and t1."""
        bar_no = 0
        segs = self.segments
        for i, (s, bpm, sig) in enumerate(segs):
            e = segs[i + 1][0] if i + 1 < len(segs) else max(self.length, t1) + 60
            beat = 60.0 / bpm
            bar = beat * sig
            nbars = math.ceil((e - s) / bar - 1e-6)
            if e < t0:
                bar_no += nbars
                continue
            if s > t1:
                break
            k0 = max(0, int((t0 - s) / beat) - 1)
            k = k0
            while True:
                t = s + k * beat
                if t >= e - 1e-6 or t > t1:
                    break
                if t >= t0:
                    rel = (t - s) / bar
                    is_bar = abs(rel - round(rel)) < 1e-6
                    yield t, is_bar, bar_no + int(round(rel)) + 1 if is_bar else 0
                k += 1
            # bar lines that fall on half beats (11/8 etc.)
            if sig % 1:
                j = max(0, int((t0 - s) / bar) - 1)
                while True:
                    t = s + j * bar
                    if t >= e - 1e-6 or t > t1:
                        break
                    if t >= t0 and abs(((t - s) / beat) % 1 - 0.5) < 1e-6:
                        yield t, True, bar_no + j + 1
                    j += 1
            bar_no += nbars

    def bar_count(self, t):
        n = 0
        segs = self.segments
        for i, (s, bpm, sig) in enumerate(segs):
            e = segs[i + 1][0] if i + 1 < len(segs) else float("inf")
            bar = 60.0 / bpm * sig
            if t < e:
                return n + int((t - s) // bar) + 1
            n += math.ceil((e - s) / bar - 1e-6)
        return n
