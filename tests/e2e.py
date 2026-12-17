"""End-to-end test: make a custom chart the way a user would (wizard, notes for all three,
holds, flags, undo, lyrics + censored, events, playback, playtest, save/reload, every export,
re-import of the exports). Run:  python tests/e2e.py SPRITES_DIR SONG.ogg WORK_DIR [MUS_DIR]"""

import json
import os
import shutil
import sys
import time
import traceback

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from rcs import app as A  # noqa: E402
from rcs import config, constants as K  # noqa: E402
from rcs import formats  # noqa: E402

pg = A.pygame
SPRITES, SONG, WORK = sys.argv[1:4]
MUS = sys.argv[4] if len(sys.argv) > 4 else os.path.dirname(SONG)
shutil.rmtree(WORK, ignore_errors=True)
os.makedirs(WORK)
config.app_dir = lambda: WORK
with open(os.path.join(WORK, "config.json"), "w") as f:
    json.dump(
        {
            "sprites_dir": SPRITES,
            "mus_dir": MUS,
            "output_dir": os.path.join(WORK, "output"),
            "seen_help": True,
        },
        f,
    )

FAILS = []


def check(cond, what):
    print(("  ok   " if cond else "  FAIL ") + what)
    if not cond:
        FAILS.append(what)


class FakeDialogs:
    """Answers dialogs from a queue; anything unexpected is recorded."""

    def __init__(self):
        self.q, self.log = [], []

    def push(self, *answers):
        self.q.extend(answers)

    def _next(self, kind, title, prompt=""):
        self.log.append((kind, title, str(prompt)[:60]))
        if not self.q:
            FAILS.append(
                f"unexpected dialog: {kind} {title} {str(prompt)[:60]!r} (song: {app.info.get('name')}, slot {app.info.get('ers_slot')!r})"
            )
            return None
        return self.q.pop(0)

    def folder(self, title, initial=""):
        return self._next("folder", title)

    def open_file(self, title, types, initial=""):
        return self._next("open_file", title)

    def ask_string(self, title, prompt, initial=""):
        return self._next("ask_string", title, prompt)

    def ask_float(self, title, prompt, initial=0.0):
        return self._next("ask_float", title, prompt)

    def ask_int(self, title, prompt, initial=0):
        return self._next("ask_int", title, prompt)

    def form(self, title, fields, preview=None, note=""):
        out = {}
        for f in fields:
            if f.key == "t":  # the time box keeps its value unless a test types one
                out["t"] = f.value
                continue
            v = self._next("form", title, f.label)
            if v is None:
                return None
            out[f.key] = str(v)
        if preview:
            preview(out)
        for f in fields:
            if f.suggest:
                f.suggest(out)
        return out

    def yes_no(self, title, msg):
        if title == "Already imported?" and not (self.q and isinstance(self.q[0], bool)):
            self.log.append(("yes_no", title, str(msg)[:60]))
            self.dupes = getattr(self, "dupes", 0) + 1
            return True  # tests re-import their own exports on purpose
        return self._next("yes_no", title, msg)

    def info(self, title, msg):
        self.log.append(("info", title, str(msg)[:60]))


HELD = set()


class Keys:
    def __getitem__(self, k):
        return k in HELD


pg.key.get_pressed = lambda: Keys()
pg.key.get_mods = lambda: (
    (pg.KMOD_SHIFT if HELD & {pg.K_LSHIFT, pg.K_RSHIFT} else 0)
    | (pg.KMOD_CTRL if HELD & {pg.K_LCTRL, pg.K_RCTRL} else 0)
    | (pg.KMOD_ALT if HELD & {pg.K_LALT} else 0)
)

app = A.App()
D = FakeDialogs()
app.dialogs = D


def frame(n=1):
    for _ in range(n):
        app.update(1 / 60)
        app.draw()
        app.present()


def key(k, up=False, mods=()):
    for m in mods:
        HELD.add(m)
    ev = pg.event.Event(pg.KEYUP if up else pg.KEYDOWN, key=k, mod=pg.key.get_mods(), unicode="")
    (app.handle_menu_event if app.state == "menu" else app.handle_editor_event)(ev)
    for m in mods:
        HELD.discard(m)
    frame()


def click(x, y, button=1, mods=(), drag_to=None):
    for m in mods:
        HELD.add(m)
    pg.mouse.set_pos = None
    app.handle_editor_event(pg.event.Event(pg.MOUSEBUTTONDOWN, pos=(x, y), button=button))
    if drag_to:
        app.handle_editor_event(pg.event.Event(pg.MOUSEMOTION, pos=drag_to, rel=(0, 0), buttons=(1, 0, 0)))
        x, y = drag_to
    app.handle_editor_event(pg.event.Event(pg.MOUSEBUTTONUP, pos=(x, y), button=button))
    for m in mods:
        HELD.discard(m)
    frame()


def dclick(x, y):
    click(x, y)
    click(x, y)


def note_y(t):
    return int(round(K.BOTTOM_Y - (t - app.trackpos) * app.notespeed))


def step(name, fn):
    print(f"\n== {name}")
    try:
        fn()
        if D.q:
            FAILS.append(f"{name}: dialogs never asked for {D.q}")
            D.q.clear()
    except Exception:
        tb = traceback.format_exc()
        print(tb)
        print("   last dialogs:", D.log[-4:], "queue:", D.q)
        FAILS.append(f"{name}: crashed: {tb.strip().splitlines()[-1]}")


# ------------------------------------------------------------------ 1. wizard
def wizard():
    frame()
    app.menu_sel = len(app.menu_items)  # "+ NEW CHART"
    D.push(SONG, "E2E Test Song", True)  # file, name, accept detected BPM
    key(pg.K_RETURN)
    check(app.state == "editor", "wizard opens the editor")
    check(abs(app.info["bpm"] - 120) < 1.5, f"BPM detected about 120 (got {app.info['bpm']:.2f})")
    check(app.info["name"] == "E2E Test Song", "song name kept")
    app.show_help = False


step("New chart wizard", wizard)
BEAT = 60.0 / app.info.get("bpm", 120)
T = []


# ------------------------------------------------------------------ 2. notes
def kris_notes():
    key(pg.K_2)
    check(app.instrument == 0, "switched to Kris")
    app.seek(2.0)
    frame()
    cx = K.LANE_X[0]
    T[:] = [app.mouse_pos_time(note_y(2.0 + k * BEAT / 2)) for k in range(4)]  # on the beat grid
    for i, t in enumerate(T):
        click(cx - 20 if i % 2 == 0 else cx + 20, note_y(t))
    n = app.charts[0].notes
    check(len(n) == 4, f"4 Kris notes placed (got {len(n)})")
    check([x[1] for x in n] == [0, 1, 0, 1], "lanes alternate left/right")
    # hold: shift+drag the third note up two beats
    click(cx - 20, note_y(T[2]), mods=(pg.K_LSHIFT,), drag_to=(cx - 20, note_y(T[2] + 2 * BEAT)))
    h = [x for x in app.charts[0].notes if abs(x[0] - T[2]) < 0.02]
    check(h and h[0][2] > h[0][0], f"shift+drag makes a hold ({h})")
    # anim flag on the right note
    click(cx + 20, note_y(T[3]), mods=(pg.K_LCTRL,))
    f = [x for x in app.charts[0].notes if abs(x[0] - T[3]) < 0.02]
    check(f and f[0][3] == 1, "ctrl+click sets the high flag")
    # right-click erase + undo/redo
    click(cx + 20, note_y(T[1]), button=3)
    check(len(app.charts[0].notes) == 3, "right-click erases")
    key(pg.K_z, mods=(pg.K_LCTRL,))
    check(len(app.charts[0].notes) == 4, "ctrl+z undoes the erase")
    key(pg.K_y, mods=(pg.K_LCTRL,))
    check(len(app.charts[0].notes) == 3, "ctrl+y redoes it")
    key(pg.K_z, mods=(pg.K_LCTRL,))
    # drag a note to move it
    click(cx - 20, note_y(T[0]), drag_to=(cx + 20, note_y(T[0] + BEAT / 2)))
    m = [x for x in app.charts[0].notes if abs(x[0] - (T[0] + BEAT / 2)) < 0.02]
    check(m and m[0][1] == 1, "drag moves a note in time and lane")
    # clicking outside the lanes adds nothing
    before = len(app.charts[0].notes)
    click(560, note_y(5.0))
    check(len(app.charts[0].notes) == before, "clicks outside the lanes add nothing")


def susie_notes():
    cx = K.LANE_X[1]
    app.seek(5.0)
    frame()
    click(cx, note_y(5.0))  # first click only switches
    check(app.instrument == 1, "first click on Susie's lane switches to her")
    check(not app.charts[1].notes, "...and adds nothing")
    app.seek(5.0)
    frame()
    for i, t in enumerate([5.0 + k * BEAT / 2 for k in range(4)]):
        click(cx - 20 if i % 2 == 0 else cx + 20, note_y(t))
    check(len(app.charts[1].notes) == 4, f"4 Susie notes (got {len(app.charts[1].notes)})")


def ralsei_notes():
    key(pg.K_3)
    check(app.instrument == 2, "switched to Ralsei")
    app.seek(8.0)
    frame()
    cx = K.LANE_X[2]
    for i, t in enumerate([8.0, 8.4, 8.8]):
        click(cx - 30 + 30 * i, note_y(t))
    click(cx, note_y(9.25), mods=(pg.K_LCTRL,))  # ctrl = a tap (clap) note
    n = app.charts[2].notes
    check(len(n) == 4, f"4 Ralsei notes (got {len(n)})")
    check(
        all(x[2] > x[0] for x in n[:3]) and n[3][2] <= n[3][0], "plain clicks = short sung holds, ctrl = tap"
    )
    # editing is blocked while playing
    key(pg.K_SPACE)
    before = len(n)
    click(cx, note_y(app.trackpos + 0.5))
    check(len(app.charts[2].notes) == before, "no edits while playing")
    key(pg.K_SPACE)


step("Kris notes, hold, flag, erase, undo, move", kris_notes)
step("Susie notes", susie_notes)
step("Ralsei notes", ralsei_notes)


# ------------------------------------------------------------------ 3. lyrics
def lyrics():
    app.seek(8.0)
    frame()
    ly, lh = K.TL_ROWS["lyric"]
    x = int(app.tl_x(8.0))
    D.push("Hel-lo world", "Hel-lo friend")
    dclick(x, ly + lh // 2)
    check(len(app.lyrics) == 1, f"double-click adds a lyric ({app.lyrics})")
    check(app.lyrics and app.lyrics[0][2] == "Hel-lo friend", "censored version stored")
    cy, ch = K.TL_ROWS["cens"]
    D.push("Hel-lo pal", "Hel-lo world")  # the lyric box opens on Censored first, then the lyric
    time.sleep(0.4)
    dclick(int(app.tl_x(app.lyrics[0][0])) + 3, cy + ch // 2)
    check(app.lyrics[0][2] == "Hel-lo pal", "double-click on Censored edits it")
    time.sleep(0.4)
    app.seek(12.0)
    frame()
    D.push("Sec-ond line", "")
    dclick(int(app.tl_x(12.0)), ly + lh // 2)
    check(len(app.lyrics) == 2, "second lyric added")
    # negative time is impossible
    time.sleep(0.4)
    app.seek(0.0)
    frame()
    D.push("Too ear-ly", "")
    dclick(int(app.tl_x(-0.8)), ly + lh // 2)
    check(all(l[0] >= 0 for l in app.lyrics), "no lyric before 0")
    # right-click delete + undo
    app.seek(12.0)
    frame()
    n0 = len(app.lyrics)
    time.sleep(0.4)
    click(int(app.tl_x(app.lyrics[-1][0])) + 3, ly + lh // 2, button=3)
    check(len(app.lyrics) == n0 - 1, "right-click deletes a lyric")
    key(pg.K_z, mods=(pg.K_LCTRL,))
    check(len(app.lyrics) == n0, "ctrl+z brings it back")


step("Lyrics and censored lyrics", lyrics)


# ------------------------------------------------------------------ 4. events
def events():
    app.seek(8.2)
    frame()
    key(pg.K_3)
    r = app.btn_event
    D.push("ralsei", "sprite_index", "spr_ralsei_sing_clap")
    click(r.x + 5, r.y + 5)
    ev = [e for e in app.events if e["who"] == "ralsei"]
    check(len(ev) == 1 and ev[0]["value"] == "spr_ralsei_sing_clap", f"event added ({app.events})")
    # game-only events are refused
    D.push("drums", "target_brightness", "0.5")
    click(r.x + 5, r.y + 5)
    check(len(app.events) == 1, "game-only event refused")
    # Kris shake event via double-click on his row
    ky, kh = K.TL_ROWS["kris"]
    D.push("kris", "shakeamt", "10")
    time.sleep(0.4)
    dclick(int(app.tl_x(9.0)), ky + kh // 2)
    check(len(app.events) == 2, "double-click on Kris's row adds an event")
    # Ralsei preview pose uses the event (no holds after it until 8.5)
    app.seek(8.3)
    frame()
    check(app.performer_pose(2)[0] == "spr_ralsei_sing_clap", "Ralsei shows the clap event")
    app.seek(8.6)
    frame()
    check(app.performer_pose(2)[0] != "spr_ralsei_sing_clap", "a sung hold ends the clap pose")


step("Events", events)


# ------------------------------------------------------------------ 5. playback
def playback():
    app.seek(0.0)
    frame()
    key(pg.K_SPACE)
    time.sleep(0.05)
    frame()
    check(app.trackpos < 0, f"count-in from 0 is negative ({app.trackpos:.2f})")
    t_end = time.time() + 2.5
    while time.time() < t_end:
        frame()
        time.sleep(1 / 60)
    check(app.trackpos > 0, "song started after the count-in")
    key(pg.K_SPACE)
    L = app.player.length
    app.player.play(L - 0.05)
    time.sleep(0.2)
    frame()
    check(0 <= app.trackpos < 1, f"loops back to 0 at the end ({app.trackpos:.2f})")
    key(pg.K_SPACE)
    check(app.trackpos >= 0, "paused position never negative")


step("Playback, count-in, loop", playback)


# ------------------------------------------------------------------ 6. playtest
def playtest():
    key(pg.K_1)  # even from Susie's chart, you play Kris
    app.seek(1.0)
    frame()
    D.push(False)
    key(pg.K_F4)
    check(app.pt is None, "F4 asks first; No stays in the editor")
    sounds = []
    real_sfx = app.play_sfx
    app.play_sfx = lambda name, *a, **k: (sounds.append(name), real_sfx(name, *a, **k))
    D.push(True)
    key(pg.K_F4)
    check(app.pt is not None and app.pt["inst"] == 0, "F4 playtests Kris")
    check(app.pt["phase"] == "countdown" and not app.player.playing, "the countdown comes first")
    frame(2)
    app.draw()
    check(app.screen.get_at((5, 5))[:3] == (0, 0, 0), "the countdown screen is black")
    frame(239)
    check(sounds.count("snd_orchhit") == 3 and sounds.count("snd_bell") == 1, f"3 2 1 then a bell ({sounds})")
    check(app.pt["phase"] == "play" and app.player.playing, "then the song plays")
    check(app.trackpos < 0.5, "from the start of the song")
    notes = app.charts[0].notes
    acts = []
    for n in notes:
        k = pg.K_z if n[1] == 0 else pg.K_x
        acts.append((n[0], 0, k))
        acts.append((n[2] if n[2] > n[0] else n[0] + 0.03, 1, k))
    for t, up, k in sorted(acts):
        app.player.seek(t + app.offset())
        frame()
        key(k, up=bool(up))
    c = app.pt["counts"]
    check(c["PERFECT"] == len(notes), f"all notes perfect ({c})")
    check(app.lane_combo(0) == len(notes), "Kris's lane shows your combo")
    check("snd_hurt1" not in sounds, "no hurt sound without a miss")
    # misses: the combo always resets, the hurt sound only once per 2 seconds
    app.pt["combo"] = 5
    app.pt_judge("MISS", 0)
    app.pt_judge("MISS", 0)
    check(sounds.count("snd_hurt1") == 1, "two quick misses make one hurt sound")
    check(app.pt["combo"] == 0 and app.pt["miss_timer"] == 10, "a miss resets the combo and glows red")
    frame()
    check(app.pt_hurt_frame() == 5, "Kris's icon shows he's hurt")
    check(app.pt_lane_flash(0) == 1.0 and app.pt_lane_flash(1) == 0, "Kris's chart flashes red")
    frame(26)
    check(app.pt_lane_flash(0) == 0, "and the flash fades after a few frames")
    check(app.spotlight_col(0, 6000, 0) != app.spotlight_col(0, 12000, 20), "side spotlights follow the crowd")
    frame(100)
    app.pt_judge("MISS", 0)
    check(sounds.count("snd_hurt1") == 2, "after 2 seconds a miss hurts again")
    # the end of the song shows the results
    app.player.pause()
    app.seek(app.track_length)
    frame()
    check(app.pt["phase"] == "results", "the song's end shows the results")
    t0 = app.trackpos
    time.sleep(0.05)
    frame()
    check(app.trackpos > t0, "the stage keeps moving behind the results board")
    res = app.pt["screen"]
    check(res.gold == len(notes) and res.missed == 3, f"results count the notes ({res.gold} gold, {res.missed} missed)")
    for _ in range(600):
        HELD.add(pg.K_c)  # holding C hurries it along like the game
        frame()
        if res.gradecon >= 2 and res.music:
            break
    HELD.discard(pg.K_c)
    check(res.gradecon >= 2 and res.grade, f"the rank shows ({res.grade})")
    check("snd_drumroll" in sounds and "snd_punchmed" in sounds, "with the drumroll")
    app.draw()
    key(pg.K_z)
    frame(2)
    check(app.pt is not None and app.pt["screen"].leaving, "any button fades to black")
    frame(45)
    check(app.pt is None and "Playtest" in app.message, "then goes back to the editor")
    check("snd_explosion_mmx" in sounds, "with the game's exit sound")
    # holding C quits
    app.start_playtest(countdown=False)
    HELD.add(pg.K_c)
    frame(40)
    HELD.discard(pg.K_c)
    check(app.pt is None, "holding C quits the playtest")
    app.start_playtest()
    key(pg.K_ESCAPE)
    check(app.pt is None, "Esc leaves too")
    app.play_sfx = real_sfx


step("Playtest", playtest)


# ------------------------------------------------------------------ 7. save, reload
SNAP = {}


def save_reload():
    SNAP["notes"] = {i: [list(n) for n in app.charts[i].notes] for i in (0, 1, 2)}
    SNAP["lyrics"] = [list(l) for l in app.lyrics]
    SNAP["events"] = [(e["who"], round(e["t"], 2), e["prop"], str(e["value"])) for e in app.events]
    SNAP["sid"] = app.info["id"]
    key(pg.K_s, mods=(pg.K_LCTRL,))
    check(not any(c.dirty for c in app.charts.values()), "Ctrl+S saves (nothing dirty)")
    key(pg.K_ESCAPE)
    check(app.state == "menu", "Esc goes back to the menu")
    check(SNAP["sid"] in app.menu_items, "custom song is in the menu")
    app.menu_sel = app.menu_items.index(SNAP["sid"])
    app.instrument = 0
    key(pg.K_RETURN)
    check(app.state == "editor", "reopened")
    same = all([list(n) for n in app.charts[i].notes] == SNAP["notes"][i] for i in (0, 1, 2))
    check(same, "notes survive save + reload")
    check([list(l) for l in app.lyrics] == SNAP["lyrics"], "lyrics survive")
    check(
        [(e["who"], round(e["t"], 2), e["prop"], str(e["value"])) for e in app.events] == SNAP["events"],
        "events survive",
    )


step("Save and reload", save_reload)


# ------------------------------------------------------------------ 8. export + re-import
def export_reimport():
    key(pg.K_e, mods=(pg.K_LCTRL,))
    out = os.path.join(WORK, "output")
    ers = os.path.join(out, "EnhancedRhythmSongs")
    neo = os.path.join(out, "LightnersLiveNEO")
    check(os.path.isdir(ers) and os.listdir(ers), "ERS export written")
    import glob as _g

    neo_files = _g.glob(os.path.join(neo, "*", "*.neo"))
    check(bool(neo_files), ".neo written in its own folder")
    check(
        not _g.glob(os.path.join(neo, "*.ogg"))
        and not [
            o
            for o in _g.glob(os.path.join(neo, "*", "*.ogg"))
            if os.path.basename(os.path.dirname(o)) != "mus"
        ],
        "NEO .ogg not beside the .neo",
    )
    check(bool(_g.glob(os.path.join(neo, "mus", "*.ogg"))), "NEO .ogg in a separate mus folder")
    check(bool(_g.glob(os.path.join(ers, "mus", "CUSTOM_SONGS", "*.ogg"))), "ERS .ogg in mus/CUSTOM_SONGS")
    check(
        not _g.glob(os.path.join(ers, "customsong*", "CUSTOM_SONGS")),
        "no CUSTOM_SONGS inside the customsong folder",
    )
    slot = [d for d in os.listdir(ers) if d.startswith("customsong")]
    folder = os.path.join(ers, slot[0])
    files = os.listdir(folder)
    print("   ERS files:", files)
    lyrf = [f for f in files if "lyrics" in f]
    if lyrf:
        txt = open(os.path.join(folder, lyrf[0]), encoding="utf-8").read()
        check("Hel-lo pal" in txt, "ERS lyrics carry the censored version")
    # re-import the ERS export as a new song and compare
    key(pg.K_ESCAPE)
    D.push(40)  # song id for the import
    n_log = len(D.log)
    app.import_mod_folder(folder)
    print("   dialogs during ERS import:", D.log[n_log:], app.info.get("name"), app.info.get("id"))
    frame()
    check(app.state == "editor", "ERS export re-imports")
    for i in (0, 1, 2):
        a = [(round(n[0], 2), n[1], round(n[2], 2) if n[2] > 0 else 0, n[3]) for n in SNAP["notes"][i]]
        b = [(round(n[0], 2), n[1], round(n[2], 2) if n[2] > 0 else 0, n[3]) for n in app.charts[i].notes]
        check(
            a == b, f"ERS round trip keeps {K.WHO[i]}'s notes" + ("" if a == b else f"\n      {a}\n      {b}")
        )
    check([l[1] for l in app.lyrics] == [l[1] for l in SNAP["lyrics"]], "ERS round trip keeps lyrics")
    check(
        [l[2] for l in app.lyrics] == [l[2] for l in SNAP["lyrics"]], "ERS round trip keeps censored lyrics"
    )
    check(len(app.events) == len(SNAP["events"]), f"ERS round trip keeps events ({app.events})")
    key(pg.K_ESCAPE)
    nf = neo_files[0]
    D.push(41)
    n_log = len(D.log)
    app.import_mod_folder(os.path.dirname(nf))
    print("   dialogs during NEO import:", D.log[n_log:], app.info.get("name"), app.info.get("id"))
    frame()
    check(app.state == "editor", "NEO export re-imports")
    for i in (0, 1, 2):
        a = [(round(n[0], 2), n[1], round(n[2], 2) if n[2] > 0 else 0) for n in SNAP["notes"][i]]
        b = [(round(n[0], 2), n[1], round(n[2], 2) if n[2] > 0 else 0) for n in app.charts[i].notes]
        check(
            a == b,
            f"NEO round trip keeps {K.WHO[i]}'s notes ({nf})" + ("" if a == b else f"\n      {a}\n      {b}"),
        )
    check([l[1] for l in app.lyrics] == [l[1] for l in SNAP["lyrics"]], "NEO round trip keeps lyrics")


step("Export everything and re-import", export_reimport)


# ------------------------------------------------------------------ 9. base song still fine
def base_song():
    key(pg.K_ESCAPE)
    app.menu_sel = app.menu_items.index(0)
    key(pg.K_RETURN)
    check(len(app.charts[0].notes) > 300, "Raise Up Your Bat still opens")
    for t in (0, 20, 60, 120, 160):
        app.seek(t)
        frame()
    key(pg.K_F1)
    frame()
    key(pg.K_F1)
    key(pg.K_TAB)
    key(pg.K_TAB)
    key(pg.K_TAB)


step("Base game song", base_song)


# ------------------------------------------------------------------ 10. every other key
def text(t):
    app.handle_editor_event(pg.event.Event(pg.TEXTINPUT, text=t))


def more_keys():
    key(pg.K_ESCAPE)
    app.menu_sel = app.menu_items.index(SNAP["sid"])
    key(pg.K_RETURN)
    app.seek(14.0)
    frame()
    # lyrics list mode: add by typing, censored with C, move with arrows, snap, delete
    key(pg.K_l)
    check(app.lyrics_mode, "L opens lyric editing")
    n0 = len(app.lyrics)
    key(pg.K_a)
    text("Typed ly-ric")
    key(pg.K_RETURN)
    check(
        len(app.lyrics) == n0 + 1 and any(l[1] == "Typed ly-ric" for l in app.lyrics),
        "A + typing adds a lyric",
    )
    key(pg.K_c)
    text("Nice ly-ric")
    key(pg.K_RETURN)
    check(
        any(l[1] == "Typed ly-ric" and l[2] == "Nice ly-ric" for l in app.lyrics), "C types the censored line"
    )
    key(pg.K_RIGHT)
    key(pg.K_LEFT, mods=(pg.K_LSHIFT,))
    key(pg.K_m)
    key(pg.K_m, mods=(pg.K_LSHIFT,))
    key(pg.K_DELETE)
    check(len(app.lyrics) == n0, "Delete removes it")
    key(pg.K_z, mods=(pg.K_LCTRL,))
    key(pg.K_l)
    check(not app.lyrics_mode, "L again leaves lyric editing")
    # events mode
    key(pg.K_k)
    check(app.events_mode, "K opens event editing")
    e0 = len(app.events)
    D.push("susie", "sprite_index", "spr_susie_drum_ready")
    key(pg.K_a)
    check(len(app.events) == e0 + 1, "A adds an event")
    key(pg.K_UP)
    key(pg.K_DOWN)
    key(pg.K_RIGHT)
    key(pg.K_LEFT, mods=(pg.K_LSHIFT,))
    check(all(e["t"] >= 0 for e in app.events), "events never go below 0")
    D.push("susie", "shakeamt", "6")
    key(pg.K_RETURN)
    key(pg.K_DELETE)
    key(pg.K_k)
    # BPM change and time signature by typing in the left gutter
    app.typecon, app.typetime = 2, 16.0
    text("140")
    key(pg.K_RETURN)
    check(
        [16.0, 140.0] in app.info["bpm_changes"]
        or any(abs(b[0] - 16) < 0.01 for b in app.info["bpm_changes"]),
        f"BPM change typed ({app.info['bpm_changes']})",
    )
    app.typecon, app.typetime = 1, 18.0
    text("3/4")
    key(pg.K_RETURN)
    check(
        any(abs(t[0] - 18) < 0.01 for t in app.info["ts_changes"]),
        f"time signature typed ({app.info['ts_changes']})",
    )
    # copy / paste a bar on Kris
    key(pg.K_2)
    app.seek(2.0)
    frame()
    k0 = len(app.charts[0].notes)
    key(pg.K_c, mods=(pg.K_LCTRL,))
    app.seek(20.0)
    frame()
    key(pg.K_v, mods=(pg.K_LCTRL,))
    check(len(app.charts[0].notes) >= k0, f"bar copy/paste ({k0} -> {len(app.charts[0].notes)})")
    key(pg.K_z, mods=(pg.K_LCTRL,))
    # auto high notes, clear
    key(pg.K_h)
    key(pg.K_h, mods=(pg.K_LSHIFT,))
    check(all(n[3] == 0 for n in app.charts[0].notes), "Shift+H clears high flags")
    key(pg.K_z, mods=(pg.K_LCTRL,))
    # view toggles, zoom, speed, offset, markers, stems
    for k in (
        pg.K_f,
        pg.K_g,
        pg.K_MINUS,
        pg.K_EQUALS,
        pg.K_0,
        pg.K_RIGHTBRACKET,
        pg.K_LEFTBRACKET,
        pg.K_RIGHTBRACKET,
        pg.K_COMMA,
        pg.K_PERIOD,
        pg.K_v,
        pg.K_b,
        pg.K_n,
        pg.K_w,
        pg.K_e,
        pg.K_q,
        pg.K_TAB,
        pg.K_TAB,
        pg.K_TAB,
        pg.K_F1,
        pg.K_F1,
        pg.K_f,
        pg.K_g,
    ):
        key(k)
    check(app.player.speed == 1.0, f"speed back to 100% ({app.player.speed})")
    # no chart editing while playing: Z/X/C, Enter, Delete, Ctrl+V do nothing to the notes
    app.seek(24.0)
    frame()
    k1 = [list(n) for n in app.charts[0].notes]
    key(pg.K_SPACE)
    time.sleep(0.1)
    frame()
    for k in (pg.K_z, pg.K_x, pg.K_c):
        key(k)
        key(k, up=True)
    key(pg.K_v, mods=(pg.K_LCTRL,))
    key(pg.K_DELETE)
    key(pg.K_h)
    key(pg.K_SPACE)
    key(pg.K_RETURN)
    check([list(n) for n in app.charts[0].notes] == k1, "nothing in the chart changes while playing")
    # panel tabs
    for r, page in app.panel_tabs:
        click(r.x + 3, r.y + 3)
        check(app.panel_page == page, f"tab click shows page {page}")
    # single exports
    for k in (pg.K_F8, pg.K_F9):
        key(k)
    out = os.path.join(WORK, "output")
    check(
        sorted(d for d in os.listdir(out) if not d[0].isdigit() and d != "autosave")
        == ["EnhancedRhythmSongs", "LightnersLiveNEO"],
        "F8 / F9 export ERS and NEO",
    )
    key(pg.K_s, mods=(pg.K_LCTRL,))


step("Every other editor key", more_keys)


# ------------------------------------------------------------------ 11. real mod files
def real_mods():
    up = os.environ.get("MOD_FILES")
    if not up or not os.path.isdir(up):
        print("   (set MOD_FILES to a folder with ERS files / .neo + .ogg to test real mod charts)")
        return
    key(pg.K_ESCAPE)
    found = formats.scan_folder(up)
    check(bool(found), f"found mod charts in {up}: {[c['kind'] for c in found]}")
    for i, c in enumerate(found):
        if not c["oggs"]:
            D.push(SONG)  # browse for the missing .ogg
        D.push(60 + i)
        app.import_mod_chart(c["path"], oggs=c["oggs"])
        frame()
        check(app.state == "editor", f"imported {os.path.basename(c['path'])}")
        for t in (0, 10, 30, 60):
            app.seek(t)
            frame()
        if not app.info.get("ers_slot"):
            D.push(70 + i)  # Enhanced Rhythm Songs slot for a chart that has none
        key(pg.K_F8)
        key(pg.K_F9)
        key(pg.K_ESCAPE)


step("Real mod charts", real_mods)


# ------------------------------------------------------------------ 11b. score, note count, ranks
def ranks():
    if app.state == "editor":
        key(pg.K_ESCAPE)
    app.menu_sel = app.menu_items.index(SNAP["sid"])
    key(pg.K_RETURN)
    app.seek(0.0)
    frame()
    sc0 = app.score_at(0.0)
    app.seek(30.0)
    frame()
    sc1 = app.score_at(30.0)
    check(
        sc0["passed"] == 0 and sc1["passed"] == sc1["count"] and sc1["score"] == sc1["max"],
        f"score and note count follow the time ({sc0} -> {sc1})",
    )
    app.seek(0.0)
    frame()
    check(app.score_at(0.0)["passed"] == 0, "note count goes back down when rewound")
    for inst in (0, 1, 2):
        want = sum(1 for n in app.charts[inst].notes if (n[2] if n[2] > n[0] else n[0]) <= 30.0)
        check(app.max_combo_at(30.0, inst) == want, f"MAX COMBO counts {K.WHO[inst]}'s own notes ({want})")
    app.set_panel_page(5)
    frame()
    r = app.ranks_rect
    D.push(1000, 2000, 3000, 4000, 5000)
    click(r.x + 10, r.y + 3)
    check(app.info.get("ranks") == [1000, 2000, 3000, 4000, 5000], "clicking the Ranks tab edits the ranks")
    app.seek(30.0)
    frame()
    pg.image.save(app.screen, os.path.join(WORK, "ranks_tab.png"))
    D.push(1000, 2000, 3000, 4000, 5000)
    key(pg.K_r)
    check(
        app.info.get("ranks") == [1000, 2000, 3000, 4000, 5000],
        f"R edits the ranks ({app.info.get('ranks')})",
    )
    D.push(5000, 1, 3000, 4000, 5000)
    key(pg.K_r)
    check(app.info.get("ranks") == [1000, 2000, 3000, 4000, 5000], "ranks out of order are refused")
    key(pg.K_F8)
    key(pg.K_F9)
    import glob

    slot = app.info.get("ers_slot")
    info = glob.glob(
        os.path.join(
            WORK,
            "output",
            "EnhancedRhythmSongs",
            f"customsong{slot}",
            f"music_timing_customsong_info{slot}.txt",
        )
    )
    got = formats.read_ers(info[0])["song"].get("ranks") if info else None
    check(got == [1000, 2000, 3000, 4000, 5000], f"ERS export keeps the ranks ({got})")
    neo = [f for f in glob.glob(os.path.join(WORK, "output", "LightnersLiveNEO", "*", "*.neo")) if "E2E" in f]
    got = formats.read_neo(neo[0])["song"].get("ranks") if neo else None
    check(got == [1000, 2000, 3000, 4000, 5000], f"NEO export keeps the ranks ({got})")
    key(pg.K_s, mods=(pg.K_LCTRL,))


step("Score, note count and ranks", ranks)


# ------------------------------------------------------------------ note speed and animation timing
def notespeed():
    if app.state != "editor":
        app.open_song(app.menu_items[0])
    check(app.notespeed == app.song_notespeed(), "the lanes scroll at the song's note speed")
    D.push(95)
    key(pg.K_j)
    check(app.song_notespeed() == 95 and app.info_dirty, "J sets the song's note speed")
    check(app.notespeed == 95, "and the lanes follow it")
    key(pg.K_EQUALS)
    zoom = app.notespeed
    check(zoom == 110, "= zooms in")
    D.push(5)
    key(pg.K_j)
    check(app.song_notespeed() == 95, "silly note speeds are refused")
    app.start_playtest()
    check(app.notespeed == 95, "playtest scrolls at the song's note speed")
    key(pg.K_ESCAPE)
    check(app.pt is None and app.notespeed == zoom, "the editor zoom comes back after playtest")
    key(pg.K_0)
    check(app.notespeed == 95, "0 goes back to the song's note speed")
    # in playtest Kris only moves when you press, and every lane is lit
    first = app.charts[0].notes[0]
    app.seek(first[0] + 0.01)
    app.start_playtest(countdown=False)
    app.trackpos = first[0] + 0.01
    check(app.performer_pose(0)[0] == "spr_kris_guitar_ready", "playtest: no press, Kris stays ready")
    app.pt_press(first[1])
    app.trackpos += 0.01
    want = "spr_kris_guitar" if first[1] == 0 else "spr_kris_guitar_high"
    check(app.performer_pose(0)[0].startswith(want), f"playtest: pressing strums ({app.performer_pose(0)})")
    app.pt_release(first[1])
    key(pg.K_ESCAPE)
    # a looping pose runs once every beat / animspeed (Ralsei: 0.5, so every 2 beats)
    beat = 60.0 / app.tempo.bpm_at(0)
    n = len(app.sprites.frames("spr_ralsei_sing_clap"))
    if n > 1:
        app.seek(0.0)
        frames = []
        for i in range(8):
            app.trackpos = (beat * 2) * i / 8
            frames.append(app.performer_pose(2)[1])
        check(len(set(frames)) == min(n, 8), f"Ralsei's clap loops every 2 beats ({frames})")
    key(pg.K_s, mods=(pg.K_LCTRL,))


step("Note speed and animation timing", notespeed)


# ------------------------------------------------------------------ 12. ERS with only _info + .ogg
def ers_info_only():
    import glob

    src = glob.glob(
        os.path.join(
            WORK, "output", "EnhancedRhythmSongs", "customsong*", "music_timing_customsong_info*.txt"
        )
    )
    check(bool(src), "an exported _info file to start from")
    if not src:
        return
    d = os.path.join(WORK, "info_only")
    os.makedirs(d, exist_ok=True)
    shutil.copy(src[0], d)
    shutil.copy(SONG, d)
    if app.state == "editor":
        key(pg.K_ESCAPE)
    D.push(80)
    app.import_mod_folder(d)
    frame()
    check(app.state == "editor", "ERS folder with only _info + .ogg imports")
    check(all(not c.notes for c in app.charts.values()) and not app.lyrics, "charts and lyrics start empty")
    key(pg.K_ESCAPE)


step("ERS with only _info", ers_info_only)


# ------------------------------------------------------------------ 13. Hard mode + skipping empty files
def hard_mode():
    import glob

    out = os.path.join(WORK, "output")
    src = os.path.join(out, "EnhancedRhythmSongs", "customsong1")
    if app.state == "editor":
        key(pg.K_ESCAPE)
    D.push(90)
    app.import_mod_folder(src)
    frame()
    check(app.state == "editor" and app.diff == 0, "song opens on Normal")
    normal = {k: [list(n) for n in c.notes] for k, c in app.charts.items()}
    check(not app.has_hard(), "no Hard chart yet")
    D.push(True)  # start Hard from a copy of Normal
    key(pg.K_F3)
    check(app.diff == 1, "F3 switches to Hard")
    check({k: c.notes for k, c in app.charts.items()} == normal, "Hard starts as a copy of Normal")
    app.charts[0].push()
    app.charts[0].notes = app.charts[0].notes[:-1]
    app.charts[1].push()
    app.charts[1].notes = []  # no Susie in Hard: no _drums_hard file
    hard = {k: [list(n) for n in c.notes] for k, c in app.charts.items()}
    check(app.any_dirty(), "Hard edits count as unsaved")
    key(pg.K_F3)
    check(app.diff == 0 and {k: c.notes for k, c in app.charts.items()} == normal, "Normal is untouched")
    # Normal: drop Ralsei and the lyrics/events, so those files are skipped too
    app.charts[2].push()
    app.charts[2].notes = []
    normal[2] = []
    app.info["lyrics"] = []
    app.info["events"] = []
    app.info_dirty = True
    key(pg.K_e, mods=(pg.K_LCTRL,))
    slot = app.info["ers_slot"]
    d = os.path.join(out, "EnhancedRhythmSongs", f"customsong{slot}")
    files = sorted(os.listdir(d))
    print("   ERS files:", files)
    check(f"music_timing_customsong{slot}_hard.txt" in files, "lead _hard.txt written")
    check(f"music_timing_customsong{slot}_vocals_hard.txt" in files, "vocals _hard.txt written")
    check(f"music_timing_customsong{slot}_drums_hard.txt" not in files, "empty Hard drums skipped")
    check(f"music_timing_customsong{slot}_vocals.txt" not in files, "empty Normal vocals skipped")
    check(
        not any("lyrics" in f or "events" in f for f in files), "no lyrics/events files when there are none"
    )
    check(f"music_timing_customsong_info{slot}.txt" in files, "_info always written")
    neo_d = glob.glob(os.path.join(out, "LightnersLiveNEO", app.info["name"]))
    nf = sorted(os.listdir(neo_d[0])) if neo_d else []
    check(any(f.endswith("_hard.neo") for f in nf), f"_hard.neo written ({nf})")
    check(
        len([c for c in formats.scan_folder(neo_d[0]) if c["kind"] == "neo"]) == 1 if neo_d else False,
        "the folder imports as one song (Normal + Hard)",
    )
    key(pg.K_s, mods=(pg.K_LCTRL,))
    key(pg.K_ESCAPE)
    for name, folder, sid in (("ERS", d, 91), ("NEO", neo_d[0] if neo_d else "", 92)):
        D.push(sid)
        app.import_mod_folder(folder)
        frame()
        n = {k: [list(x) for x in c.notes] for k, c in app.chart_sets[0].items()}
        h = {k: [list(x) for x in c.notes] for k, c in app.chart_sets[1].items()}
        rn = lambda cs: {k: [(round(x[0], 2), x[1], round(x[2], 2)) for x in v] for k, v in cs.items()}
        check(rn(n) == rn(normal), f"{name} re-import keeps Normal")
        check(rn(h) == rn(hard), f"{name} re-import keeps Hard")
        # project save keeps Hard
        key(pg.K_s, mods=(pg.K_LCTRL,))
        key(pg.K_ESCAPE)
        app.open_song(sid)
        check(
            rn({k: c.notes for k, c in app.chart_sets[1].items()}) == rn(hard),
            f"{name}: saved project keeps Hard",
        )
        key(pg.K_ESCAPE)


step("Hard mode and optional files", hard_mode)


def dupes_and_delete():
    if app.state == "editor":
        key(pg.K_ESCAPE)
    d = os.path.join(WORK, "info_only")
    if os.path.isdir(d):
        before = list(app.menu_items)
        D.push(False)
        app.import_mod_folder(d)
        frame()
        check(app.state == "menu" and app.menu_items == before, "importing the same chart again asks first; No skips it")
    sid = 90 if 90 in app.menu_items else app.menu_items[-1]
    app.menu_sel = app.menu_items.index(sid)
    D.push(False)
    key(pg.K_DELETE)
    check(sid in app.menu_items, "Delete asks first; No keeps the song")
    D.push(True)
    key(pg.K_DELETE)
    check(sid not in app.menu_items, "Delete removes an imported song from the list")
    check(not any(n.startswith(f"{sid:02d}_") for n in os.listdir(app.cfg["output_dir"])), "its files are gone")
    # double-clicking a lyric edits that lyric, even though the first click scrolls the timeline
    app.menu_sel = 0
    key(pg.K_RETURN)
    app.lyrics[:] = [[2.0, "A", ""], [6.0, "B", ""]]
    app.lyrics_changed()
    app.seek(10.0)
    frame()
    ly, lh = K.TL_ROWS["lyric"]
    D.push("A2", "")
    dclick(int(app.tl_x(2.5)), ly + lh // 2)
    check([x[1] for x in app.lyrics] == ["A2", "B"], f"double-click edits the lyric clicked ({app.lyrics})")
    app.lyrics[:] = []
    app.lyrics_changed()
    D.push(True)  # leave without saving
    key(pg.K_ESCAPE)
    if D.q:
        D.q.clear()


step("Duplicates and deleting", dupes_and_delete)

print("\nDialogs asked:", len(D.log))
print("\n" + ("ALL GOOD" if not FAILS else f"{len(FAILS)} PROBLEM(S):\n - " + "\n - ".join(FAILS)))
sys.exit(1 if FAILS else 0)
