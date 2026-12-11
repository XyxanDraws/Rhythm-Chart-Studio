"""Performer events from scr_rhythmgame_load_events (gml_GlobalScript_scr_rhythmgame_song_load_events.gml).

The game schedules events like:
    scr_music_event_add_instance(vocals.performer, 162.16, "sprite_index", spr_ralsei_sing_cuss, true);
    scr_music_event_add(162.16, "shakeamt", 10, true);          // inside with (vocals.performer)

Each event becomes a dict:
    {"t": seconds, "who": "kris"|"susie"|"ralsei"|"lead"|"drums"|"vocals",
     "prop": "sprite_index"|"idle"|"mid"|"shakeamt"|"animspeed"|..., "value": raw GML text,
     "src": original line (only for events read from the code), "extra": raw extra args}

Conditions on global.chapter are evaluated for Chapter 5; events in a branch that doesn't run
there get "off": True and are hidden in the editor.
"""

import ast
import operator
import re

from . import gml

EVENTS_FILE = "gml_GlobalScript_scr_rhythmgame_song_load_events.gml"
FUNC = "scr_rhythmgame_load_events"

PERFORMERS = ("kris", "susie", "ralsei")
# properties the editor previews; anything else is kept and exported but only matters in-game
PREVIEW_PROPS = ("sprite_index", "idle", "mid", "shakeamt", "animspeed", "image_speed")

# Some events use raw sprite numbers instead of names. These are best guesses from context
# (the Ralsei "rude" section of It's TV Time!). Edit the event to a sprite name to be exact.
SPRITE_ID_GUESS = {
    7632: "spr_ralsei_sing_rude",
    874: "spr_ralsei_sing_rude",
    1334: "spr_ralsei_sing_polite",
    238: "spr_ralsei_sing_polite_closed",
    1814: "spr_ralsei_sing_clap",  # Antonymph's clap events
}

# target expression in a given `with` context -> who
_TARGETS = {
    None: {
        "performer": "kris",
        "other.performer": "kris",
        "drums.performer": "susie",
        "vocals.performer": "ralsei",
        "drums": "drums",
        "vocals": "vocals",
        "self": "lead",
    },
    "drums": {
        "performer": "susie",
        "other.performer": "kris",
        "other.vocals.performer": "ralsei",
        "other": "lead",
        "other.drums.performer": "susie",
        "self": "drums",
    },
    "vocals.performer": {"other.drums.performer": "susie", "other.performer": "kris", "self": "ralsei"},
    "vocals": {"performer": "ralsei", "other.performer": "kris", "self": "vocals"},
}

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def eval_time(expr, names):
    """Evaluate simple GML arithmetic like `16.7 - (meter * 6)` or `trackstart + (meter * 0.5)`."""

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.Name) and n.id in names:
            return float(names[n.id])
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError(expr)

    return ev(ast.parse(expr.strip(), mode="eval"))


def split_args(s):
    """Split a call's argument list on top-level commas."""
    out, depth, cur, q = [], 0, "", False
    for ch in s:
        if ch == '"':
            q = not q
        if not q:
            if ch in "([":
                depth += 1
            elif ch in ")]":
                depth -= 1
            elif ch == "," and depth == 0:
                out.append(cur.strip())
                cur = ""
                continue
        cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


_CALL_RE = re.compile(r"^(\s*)(scr_music_event_add_instance|scr_music_event_add)\((.*)\);\s*$")
_WITH_RE = re.compile(r"^\s*with\s*\((.+)\)\s*$")


def _song_names(info):
    bpm = float(info.get("bpm", 120))
    sig = float(info.get("signature", 4))
    meter = 60.0 / bpm * sig
    ts = info.get("trackstart", 0.0)
    try:
        ts = float(ts)
    except (TypeError, ValueError):
        ts = 0.0
    return {"meter": meter, "trackstart": ts, "notespacing": 60.0 / bpm}


CHAPTER = 5  # chapter 5 is the free-play version (no Ralsei shock at the start of Raise Up Your Bat)
_IF_RE = re.compile(r"^\s*(else\s+)?if\s*\((.*)\)\s*$")


def eval_cond(cond, chapter=CHAPTER):
    """True/False for conditions we can decide (ones about global.chapter), None otherwise."""
    if "global.chapter" not in cond:
        return None
    py = cond.replace("global.chapter", str(chapter)).replace("&&", " and ").replace("||", " or ")
    py = re.sub(r"!(?!=)", " not ", py)
    py = re.sub(
        r"\b[A-Za-z_][\w.\[\]]*\b",
        lambda m: m.group(0) if m.group(0) in ("and", "or", "not", "True", "False") else "_U",
        py,
    )

    try:
        # short-circuit by hand: evaluate with unknowns as both True and False; decided only if they agree
        results = set()
        for guess in (True, False):
            results.add(bool(eval(py, {"__builtins__": {}}, {"_U": _Unknown(guess)})))
        return results.pop() if len(results) == 1 else None
    except Exception:
        return None


class _Unknown:
    def __init__(self, guess):
        self.g = guess

    def _c(self, *a):
        return self.g

    __lt__ = __le__ = __gt__ = __ge__ = __eq__ = __ne__ = _c

    def __bool__(self):
        return self.g


def read_events(path, song_id, info):
    """Events for one song, in time order."""
    text = gml.read_text(path)
    lines = text.split(gml._newline(text))
    funcs = gml.find_functions(lines)
    if FUNC not in funcs:
        return []
    blocks, _, _ = gml.find_arg0_blocks(lines, *funcs[FUNC])
    block = next((b for b in blocks if b["id"] == song_id), None)
    if not block:
        return []
    names = _song_names(info)
    out = []
    ctx_stack = []  # (depth at which the with-block opened, ctx)
    cond_stack = []  # (depth, active) for if/else blocks we could decide
    depth = 0
    pending_with = None
    pending_cond = None  # active-ness of the branch whose "{" comes next
    chain = {}  # depth -> did an earlier branch of this if/else chain run? (None = unknown)
    single = None  # active-ness for a brace-less if's single statement
    for ln in lines[block["open_line"] + 1 : block["close_line"]]:
        m = _WITH_RE.match(ln)
        if m:
            pending_with = m.group(1).strip()
        stripped = ln.strip()
        im = _IF_RE.match(ln)
        if im or stripped == "else":
            prev = chain.get(depth)
            if im and not im.group(1):
                c = eval_cond(im.group(2))
                chain[depth] = c
                pending_cond = c
            else:
                c = eval_cond(im.group(2)) if im else True
                if prev is True:
                    pending_cond = False
                elif prev is False:
                    pending_cond = c
                    chain[depth] = c if c is not None else None
                else:
                    pending_cond = None
            continue
        if stripped == "{":
            depth += 1
            if pending_with is not None:
                ctx_stack.append((depth, pending_with))
                pending_with = None
            cond_stack.append((depth, pending_cond is not False))
            pending_cond = None
            continue
        if stripped == "}":
            if ctx_stack and ctx_stack[-1][0] == depth:
                ctx_stack.pop()
            if cond_stack and cond_stack[-1][0] == depth:
                cond_stack.pop()
            chain.pop(depth + 1, None)
            depth -= 1
            continue
        single = pending_cond
        pending_cond = None
        if not m and stripped and not stripped.startswith("if") and not stripped.startswith("else"):
            pending_with = None
        cm = _CALL_RE.match(ln)
        if not cm:
            continue
        ctx = ctx_stack[-1][1] if ctx_stack else None
        table = _TARGETS.get(ctx, _TARGETS[None])
        args = split_args(cm.group(3))
        if cm.group(2) == "scr_music_event_add_instance":
            if len(args) < 4:
                continue
            target, targs = args[0], args[1:]
            who = table.get(target) or _TARGETS[None].get(target) or target
        else:
            targs = args
            who = table.get("self", "lead")
        if len(targs) < 3:
            continue
        try:
            t = eval_time(targs[0], names)
        except (ValueError, SyntaxError, ZeroDivisionError):
            continue
        prop = targs[1].strip().strip('"')
        active = all(a for _, a in cond_stack) and single is not False
        out.append(
            {
                "t": round(t, 4),
                "t0": round(t, 4),
                "who": who,
                "prop": prop,
                "value": targs[2].strip(),
                "extra": targs[3:],
                "src": ln.strip(),
                "time_expr": targs[0],
                "off": not active,
            }
        )
    out.sort(key=lambda e: e["t"])
    return out


def resolve_sprite(value):
    """Sprite name for an event value (name, or a numeric id we have a guess for)."""
    v = str(value).strip()
    if re.fullmatch(r"\d+", v):
        return SPRITE_ID_GUESS.get(int(v))
    if re.fullmatch(r"spr_\w+", v):
        return v
    return None


def as_number(value, default=0.0):
    v = str(value).strip().lower()
    if v in ("true", "false"):
        return 1.0 if v == "true" else 0.0
    try:
        return float(v)
    except ValueError:
        return default
