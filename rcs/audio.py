"""Seekable two-stem playback on top of pygame.mixer (sample arrays, so seeking is exact)."""

import time

import numpy as np
import pygame


class Track:
    def __init__(self, path):
        self.path = path
        snd = pygame.mixer.Sound(path)
        self.data = pygame.sndarray.array(snd)  # (n, ch) int16
        freq, _, ch = pygame.mixer.get_init()
        self.freq = freq
        if self.data.ndim == 1:
            self.data = self.data[:, None]
        self.length = len(self.data) / freq

    def segment(self, start, speed=1.0):
        i = int(max(0.0, start) * self.freq)
        seg = self.data[i:]
        if speed != 1.0 and len(seg) > 1:
            idx = np.arange(0, len(seg) - 1, speed)
            lo = idx.astype(np.int64)
            fr = (idx - lo)[:, None]
            seg = (seg[lo] * (1 - fr) + seg[lo + 1] * fr).astype(np.int16)
        if len(seg) == 0:
            seg = np.zeros((1, self.data.shape[1]), np.int16)
        return pygame.sndarray.make_sound(np.ascontiguousarray(seg))


class Player:
    def __init__(self):
        self.main = None  # track with guitar (track2 in the game)
        self.alt = None  # track without guitar (track1)
        self.stem_on = True
        self.speed = 1.0
        self.playing = False
        self.pos = 0.0
        self._t0 = 0.0
        self._start = 0.0
        self._ch = []
        self.volume = 1.0
        self.loop = True  # at the end, jump back to 0 and keep playing
        # layered: main is only the guitar and alt is the rest, so both always play together
        # (TV Time). Otherwise main is the full mix and alt the mix without guitar.
        self.layered = False
        self._pending = False  # counting in (negative time) before the audio starts

    @property
    def length(self):
        return self.main.length if self.main else 0.0

    def load(self, main_path, alt_path=None):
        self.stop()
        self.main = Track(main_path)
        self.alt = Track(alt_path) if alt_path and alt_path != main_path else None
        self.pos = 0.0

    def stop(self):
        for c in self._ch:
            c.stop()
        self._ch = []
        self.playing = False

    def position(self):
        if self.playing:
            p = self._start + (time.perf_counter() - self._t0) * self.speed
            if self._pending:
                if p < 0:
                    return p
                self._pending = False  # count-in done: start the audio right where we are
                self._start_audio(p)
                return p
            if p >= self.length:
                if self.loop and self.length > 0:
                    self.play(0.0)  # loop back to 0 (never back into the count-in)
                    return 0.0
                self.pause()
                self.pos = self.length
                return self.pos
            return p
        return self.pos

    def play(self, start=None):
        """Start playing. A negative start counts in silently for that long, then the song starts."""
        if not self.main:
            return
        if start is not None:
            self.pos = start
        self.stop()
        if self.pos < 0:
            self._pending = True
            self._start = self.pos
            self._t0 = time.perf_counter()
            self.playing = True
            return
        self._start_audio(min(self.pos, self.length))

    def _start_audio(self, at):
        for c in self._ch:
            c.stop()
        self.pos = at
        sounds = [self.main.segment(self.pos, self.speed)]
        if self.alt:
            sounds.append(self.alt.segment(self.pos, self.speed))
        self._ch = []
        for s in sounds:
            ch = s.play()
            if ch:
                self._ch.append(ch)
        self._start = self.pos
        self._t0 = time.perf_counter()
        self.playing = True
        self._apply_volume()

    def pause(self):
        if self.playing:
            self.pos = self._start + (time.perf_counter() - self._t0) * self.speed
            self.stop()
            self._pending = False
            self.pos = max(0.0, self.pos)  # pausing during the count-in lands on 0

    def seek(self, t):
        was = self.playing
        self.stop()
        self._pending = False
        self.pos = min(max(0.0, t), self.length)
        if was:
            self.play()

    def set_stem(self, on):
        self.stem_on = on
        self._apply_volume()

    def set_speed(self, s):
        p = self.position()
        was = self.playing
        self.stop()
        self.speed = s
        self.pos = p
        if was:
            self.play()

    def _apply_volume(self):
        if not self._ch:
            return
        if self.alt and len(self._ch) > 1 and self.layered:
            self._ch[0].set_volume(self.volume if self.stem_on else 0)
            self._ch[1].set_volume(self.volume)
        elif self.alt and len(self._ch) > 1:
            self._ch[0].set_volume(self.volume if self.stem_on else 0)
            self._ch[1].set_volume(0 if self.stem_on else self.volume)
        else:
            self._ch[0].set_volume(self.volume)


def detect_bpm(track, lo=70.0, hi=200.0):
    """Rough tempo and first-beat estimate from the audio (spectral-flux autocorrelation).

    Returns (bpm, first_beat_seconds). Good enough to start charting; double/half tempo
    mistakes are possible, so the editor always lets the user type the real BPM."""
    data = track.data.astype(np.float32).mean(axis=1)
    step = max(1, track.freq // 11025)
    x = data[::step]
    sr = track.freq / step
    n, hop = 1024, 256
    frames = 1 + (len(x) - n) // hop
    if frames < 64:
        return 120.0, 0.0
    idx = np.arange(n)[None, :] + hop * np.arange(frames)[:, None]
    win = np.hanning(n).astype(np.float32)
    mag = np.abs(np.fft.rfft(x[idx] * win, axis=1))
    flux = np.maximum(0.0, np.diff(np.log1p(mag), axis=0)).sum(axis=1)
    flux -= np.convolve(flux, np.ones(16) / 16, mode="same")
    flux = np.maximum(flux, 0)
    fps = sr / hop
    ac = np.correlate(flux, flux, mode="full")[len(flux) - 1 :]
    lags = np.arange(len(ac))
    with np.errstate(divide="ignore"):
        bpms = 60.0 * fps / np.maximum(lags, 1)
    ok = (bpms >= lo) & (bpms <= hi)
    # prefer tempos around 120 a little, to settle half/double ambiguity
    weight = np.exp(-0.5 * (np.log2(np.maximum(bpms, 1) / 120.0) / 0.9) ** 2)
    score = np.where(ok, ac * weight, 0)
    lag = int(np.argmax(score))
    # refine to a fractional lag with a parabola
    if 1 <= lag < len(ac) - 1:
        a, b, c = ac[lag - 1], ac[lag], ac[lag + 1]
        d = (a - c) / (2 * (a - 2 * b + c)) if (a - 2 * b + c) != 0 else 0
        lagf = lag + d
    else:
        lagf = float(lag)
    bpm = 60.0 * fps / lagf
    bpm = round(bpm * 2) / 2
    # phase: offset that lines beats up with the strongest onsets
    period = 60.0 / bpm * fps
    best, best_off = -1, 0.0
    for off in np.linspace(0, period, 48, endpoint=False):
        pos = np.arange(off, len(flux), period).astype(int)
        sc = flux[pos].sum()
        if sc > best:
            best, best_off = sc, off
    return float(bpm), float(best_off / fps)
