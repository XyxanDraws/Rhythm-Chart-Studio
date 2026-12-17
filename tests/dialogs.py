"""Checks the in-window dialogs (prompts, yes/no, forms, file browser) by feeding them key presses.
Run:  python tests/dialogs.py"""

import os
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from rcs import app as A  # noqa: E402
from rcs import config  # noqa: E402

pg = A.pygame
work = tempfile.mkdtemp()
config.app_dir = lambda: work
app = A.App()
app.draw()
D = app.dialogs
fails = []


def post(*evs):
    for e in evs:
        pg.event.post(e)


def K(k, uni=""):
    return pg.event.Event(pg.KEYDOWN, key=k, mod=0, unicode=uni)


def T(t):
    return pg.event.Event(pg.TEXTINPUT, text=t)


def check(got, want, what):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + f"{what}: {got!r}")
    if not ok:
        fails.append(what)


post(T("hel"), T("lo"), K(pg.K_BACKSPACE), K(pg.K_RETURN))
check(D.ask_string("Test", "Type"), "hell", "text prompt with backspace")
post(K(pg.K_ESCAPE))
check(D.ask_string("Test", "Type", "x"), None, "Esc cancels")
post(T("12a"), K(pg.K_RETURN))
check(D.ask_int("Test", "num"), 12, "number prompt ignores letters")
post(K(pg.K_RETURN), K(pg.K_BACKSPACE), K(pg.K_BACKSPACE), T("7"), K(pg.K_RETURN))
check(D.ask_int("T", "n", "ab"), 7, "bad number is refused until fixed")
post(K(pg.K_y))
check(D.yes_no("Q", "sure?"), True, "Y = yes")
post(K(pg.K_ESCAPE))
check(D.yes_no("Q", "sure?"), False, "Esc = no")
post(K(pg.K_RETURN))
D.info("Info", "a long message " * 30)
post(T("Fol-low me"), K(pg.K_TAB), T("Fol-low pal"), K(pg.K_RETURN))
check(app.lyric_form("L", "", ""), ("Fol-low me", "Fol-low pal"), "lyric + censored in one box")
e = {"t": 5.0, "who": "kris", "prop": "sprite_index", "value": "spr_kris_guitar_ready", "extra": ["true"]}
post(
    K(pg.K_UP),
    K(pg.K_UP),
    K(pg.K_RIGHT),
    K(pg.K_RIGHT),
    K(pg.K_DOWN),
    *[K(pg.K_RIGHT)] * 3,
    K(pg.K_DOWN),
    *[K(pg.K_BACKSPACE)] * 30,
    T("6a"),
    K(pg.K_RETURN),
)
check(
    (app.ask_event(e), e["who"], e["prop"], e["value"]),
    (True, "ralsei", "shakeamt", "6"),
    "event box: who, what, a number for shakeamt (letters can't be typed)",
)
e = {"t": 5.0, "who": "kris", "prop": "sprite_index", "value": "spr_kris_guitar_ready", "extra": ["true"]}
post(K(pg.K_DOWN), *[K(pg.K_BACKSPACE)] * 10, T("7.5"), K(pg.K_RETURN))
check((app.ask_event(e), e["t"], e["value"]), (True, 7.5, "spr_kris_guitar_ready"), "event time can be typed")
e = {"t": 5.0, "who": "kris", "prop": "sprite_index", "value": "spr_kris_guitar_ready", "extra": ["true"]}
post(*[K(pg.K_BACKSPACE)] * 30, T("bad name!"), K(pg.K_RETURN), K(pg.K_ESCAPE))
check(app.ask_event(e), False, "a sprite name with symbols is refused")
post(T("[3SMIL]"), K(pg.K_RETURN), *[K(pg.K_BACKSPACE)] * 10, T("[3:SMIL]-ing"), K(pg.K_RETURN))
check(app.lyric_form("L", "", ""), ("[3:SMIL]-ing", ""), "a broken [3:WORD] is refused until fixed")
post(T("hi"), K(pg.K_TAB), K(pg.K_TAB), *[K(pg.K_BACKSPACE)] * 8, T("12.25"), K(pg.K_RETURN))
check(app.lyric_form("L", "", "", t=3.0), ("hi", "", 12.25), "lyric time can be typed")
r = pg.Rect(100, 100, 300, 20)
x = r.x + 6 + app.font.size("hello")[0]
check(A.caret_at(app, r, "hello world", None, x), 5, "clicking in a text box puts the caret there")
d = os.path.join(work, "songs", "sub")
os.makedirs(d)
open(os.path.join(work, "songs", "a.ogg"), "w").close()
open(os.path.join(work, "songs", "b.txt"), "w").close()
post(K(pg.K_s, "s"), K(pg.K_RETURN), K(pg.K_a, "a"), K(pg.K_RETURN))
check(
    D.open_file("Pick", [("Audio", "*.ogg")], work),
    os.path.join(work, "songs", "a.ogg"),
    "file browser opens a folder and picks a file",
)
post(K(pg.K_s, "s"), K(pg.K_RETURN), K(pg.K_SPACE))
check(D.folder("Pick folder", work), os.path.join(work, "songs"), "folder browser")
post(K(pg.K_BACKSPACE), K(pg.K_ESCAPE))
check(D.folder("x", work), "", "browser Esc cancels")
print("\n" + ("ALL GOOD" if not fails else f"{len(fails)} PROBLEM(S): {fails}"))
sys.exit(1 if fails else 0)
