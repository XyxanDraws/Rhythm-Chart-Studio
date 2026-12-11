"""Small helpers."""

import re

from . import events as evmod, gml
from .constants import HIDDEN_SONGS


def slug(s):
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").lower()
    return s or "song"


def merge(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def fmt_num(x):
    return gml.fmt(x, 2)


def is_game_event(e):
    return e.get("who") not in evmod.PERFORMERS or e.get("prop") not in evmod.PREVIEW_PROPS


def is_hidden_song(name):
    n = name.lower()
    return any(h in n for h in HIDDEN_SONGS)
