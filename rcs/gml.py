"""Read the rhythm game GML scripts exported by UndertaleModTool.

Files used (names as UTMT exports them):
  gml_GlobalScript_scr_rhythmgame_notechart.gml   note charts
  gml_GlobalScript_scr_rhythmgame_song_load.gml   song info (bpm, tracks, time signatures)
  gml_GlobalScript_scr_rhythmgame_tools.gml       editor save names
  gml_GlobalScript_scr_rhythmgame_draw.gml        song list names
"""

import os
import re

NOTECHART_FILE = "gml_GlobalScript_scr_rhythmgame_notechart.gml"
SONGLOAD_FILE = "gml_GlobalScript_scr_rhythmgame_song_load.gml"
TOOLS_FILE = "gml_GlobalScript_scr_rhythmgame_tools.gml"
DRAW_FILE = "gml_GlobalScript_scr_rhythmgame_draw.gml"

# instrument index -> notechart function suffix (same numbering as the game)
INSTRUMENT_FUNC = {0: "lead", 1: "drums", 2: "vocals"}

_FUNC_RE = re.compile(r"^function\s+(\w+)\s*\(", re.M)
_IF_RE = re.compile(r"^(\s*)(else\s+)?if\s*\(\s*arg0\s*==\s*(-?\d+)\s*\)\s*$")
_NOTE_RE = re.compile(r"^\s*scr_rhythmgame_addnote(_range)?\(([^)]*)\);\s*$")


def fmt(x, decimals=2):
    """Format a number the way GML string() does (2 decimals, trailing zeros trimmed)."""
    s = f"{round(float(x), decimals):.{decimals}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    if s in ("-0", ""):
        s = "0"
    return s


def _num(s):
    try:
        return float(s)
    except ValueError:
        return None


def read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


# --------------------------------------------------------------------------- functions / blocks


def _newline(text):
    return "\r\n" if "\r\n" in text else "\n"


def find_functions(lines):
    """Return {name: (start_line, end_line_exclusive)} for every top-level function."""
    starts = []
    for i, ln in enumerate(lines):
        m = re.match(r"^function\s+(\w+)\s*\(", ln)
        if m:
            starts.append((m.group(1), i))
    out = {}
    for k, (name, s) in enumerate(starts):
        e = starts[k + 1][1] if k + 1 < len(starts) else len(lines)
        out[name] = (s, e)
    return out


def _match_brace(lines, open_line):
    """lines[open_line] contains '{'. Return index of the line holding the matching '}'."""
    depth = 0
    for i in range(open_line, len(lines)):
        # strings in these scripts never contain braces, so plain counting is safe
        depth += lines[i].count("{") - lines[i].count("}")
        if depth == 0:
            return i
    return len(lines) - 1


def find_arg0_blocks(lines, start, end):
    """Find `if (arg0 == N)` blocks at the top level of a function body.

    Returns list of dicts: id, if_line, open_line, close_line, indent, is_else.
    """
    blocks = []
    i = start
    # skip to function's opening brace
    while i < end and "{" not in lines[i]:
        i += 1
    func_open = i
    func_close = _match_brace(lines, func_open)
    i = func_open + 1
    while i < func_close:
        m = _IF_RE.match(lines[i])
        if m and i + 1 < func_close and lines[i + 1].strip() == "{":
            close = _match_brace(lines, i + 1)
            blocks.append(
                {
                    "id": int(m.group(3)),
                    "if_line": i,
                    "open_line": i + 1,
                    "close_line": close,
                    "indent": m.group(1),
                    "is_else": bool(m.group(2)),
                }
            )
            i = close + 1
            continue
        # skip other nested blocks wholesale so we only see top-level ifs
        if lines[i].strip() == "{":
            i = _match_brace(lines, i) + 1
            continue
        i += 1
    return blocks, func_open, func_close


def parse_note_args(argstr):
    parts = [p.strip() for p in argstr.split(",")]
    vals = [_num(p) for p in parts]
    if len(vals) < 2 or vals[0] is None or vals[1] is None:
        return None
    t, typ = vals[0], int(vals[1])
    end = vals[2] if len(vals) > 2 and vals[2] is not None else 0.0
    anim = int(vals[3]) if len(vals) > 3 and vals[3] is not None else 0
    return [t, typ, end, anim]


def notes_in_range(lines, a, b):
    notes, use_range = [], 0
    for ln in lines[a:b]:
        m = _NOTE_RE.match(ln)
        if m:
            n = parse_note_args(m.group(2))
            if n:
                notes.append(n)
                if m.group(1):
                    use_range += 1
    return notes, use_range > 0


# --------------------------------------------------------------------------- notechart


class NoteChartFile:
    """Wraps gml_GlobalScript_scr_rhythmgame_notechart.gml."""

    def __init__(self, path):
        self.path = path
        self.text = read_text(path)
        self.nl = _newline(self.text)

    @property
    def lines(self):
        return self.text.split(self.nl)

    def song_ids(self):
        ids = set()
        lines = self.lines
        funcs = find_functions(lines)
        for suffix in INSTRUMENT_FUNC.values():
            name = "scr_rhythmgame_notechart_" + suffix
            if name in funcs:
                blocks, _, _ = find_arg0_blocks(lines, *funcs[name])
                ids.update(b["id"] for b in blocks)
        return sorted(ids)

    def parts_for(self, song_id, instrument):
        """Chart parts that make up one instrument chart.

        Song 0 lead is split in the game into the main chart, three solo
        difficulty blocks and a finale. Every other chart is one block.
        Returns list of (function_name, block_id or None).
        """
        parts = [("scr_rhythmgame_notechart_" + INSTRUMENT_FUNC[instrument], song_id)]
        if instrument == 0:
            lines = self.lines
            funcs = find_functions(lines)
            solo = "scr_rhythmgame_notechart_lead_solo"
            if solo in funcs:
                blocks, _, _ = find_arg0_blocks(lines, *funcs[solo])
                # solos only exist for the song that has a finale (song 0 in the game)
                if song_id == 0 and blocks:
                    parts += [(solo, b["id"]) for b in sorted(blocks, key=lambda b: b["id"])]
                    if "scr_rhythmgame_notechart_lead_finale" in funcs:
                        parts.append(("scr_rhythmgame_notechart_lead_finale", None))
        return parts

    def _part_notes(self, lines, funcs, func, block_id):
        if func not in funcs:
            return [], False
        s, e = funcs[func]
        if block_id is None:
            return notes_in_range(lines, s, e)
        blocks, _, _ = find_arg0_blocks(lines, s, e)
        for b in blocks:
            if b["id"] == block_id:
                return notes_in_range(lines, b["open_line"], b["close_line"])
        return [], False

    def load_chart(self, song_id, instrument):
        """Returns (notes, sections, uses_range).

        sections: list of {"func","block","start"}, start = first note time of the part.
        """
        lines = self.lines
        funcs = find_functions(lines)
        notes, sections, uses_range = [], [], False
        for func, bid in self.parts_for(song_id, instrument):
            pn, rng = self._part_notes(lines, funcs, func, bid)
            uses_range = uses_range or rng
            start = min((n[0] for n in pn), default=None)
            sections.append({"func": func, "block": bid, "start": start})
            notes += pn
        notes.sort(key=lambda n: n[0])
        return notes, sections, uses_range

    # ---- lyrics (scr_rhythmgame_notechart_lyrics)
    LYRIC_FUNC = "scr_rhythmgame_notechart_lyrics"
    # add_lyric(time, lyric[, censored]) - the censored one is Ralsei's "friendly" version
    _ADD_RE = re.compile(r"scr_rhythmgame_add_lyric\(\s*(?:_ja\s*\?\s*[\d.]+\s*:\s*)?([\d.]+)\s*,(.*)$")
    _STR_RE = re.compile(r'stringsetloc\(\s*"((?:[^"\\]|\\.)*)"\s*,\s*"[^"]*"\s*\)|"((?:[^"\\]|\\.)*)"')
    _CLR_RE = re.compile(r"scr_rhythmgame_clear_lyric\(\s*([\d.]+)\s*\)")

    def get_lyrics(self, song_id):
        lines = self.lines
        funcs = find_functions(lines)
        if self.LYRIC_FUNC not in funcs:
            return []
        blocks, _, _ = find_arg0_blocks(lines, *funcs[self.LYRIC_FUNC])
        out = []
        for b in blocks:
            if b["id"] != song_id:
                continue
            for ln in lines[b["open_line"] : b["close_line"]]:
                m = self._ADD_RE.search(ln)
                if m:
                    strs = [
                        (a if a is not None and x.group(1) is not None else b or "").replace('\\"', '"')
                        for x in self._STR_RE.finditer(m.group(2))
                        for a, b in [x.groups()]
                    ]
                    if strs:
                        out.append([float(m.group(1)), strs[0], strs[1] if len(strs) > 1 else ""])
                        continue
                m = self._CLR_RE.search(ln)
                if m:
                    out.append([float(m.group(1)), "", ""])
        out.sort(key=lambda x: x[0])
        return out


# --------------------------------------------------------------------------- song info

_ASSIGN_RE = re.compile(r"^\s*(\w+)\s*=\s*(.+?);\s*$")
_CALL_RE = re.compile(r"^\s*scr_rhythmgame_add_(time_signature|bpm)\(([^)]*)\);\s*$")


def parse_song_infos(songload_path, draw_path=None, tools_path=None):
    """Return {song_id: info dict} from the song_load script."""
    text = read_text(songload_path)
    lines = text.split(_newline(text))
    funcs = find_functions(lines)
    infos = {}
    if "scr_rhythmgame_load_song" not in funcs:
        return infos
    blocks, _, _ = find_arg0_blocks(lines, *funcs["scr_rhythmgame_load_song"])
    for b in blocks:
        info = {
            "id": b["id"],
            "track1": "",
            "track2": "",
            "bpm": 120.0,
            "track_length": 0.0,
            "signature": 4.0,
            "notespeed": 150.0,
            "startoffset": 0.0,
            "bpm_changes": [],
            "ts_changes": [],
            "name": f"Song {b['id']}",
        }
        for ln in lines[b["open_line"] + 1 : b["close_line"]]:
            m = _CALL_RE.match(ln)
            if m:
                a = [_num(x.strip()) for x in m.group(2).split(",")]
                if len(a) >= 2 and a[0] is not None and a[1] is not None:
                    (info["ts_changes"] if m.group(1) == "time_signature" else info["bpm_changes"]).append(
                        [a[1], a[0]]
                    )
                continue
            m = re.search(r'scr_debug_print\("(?:Loading |loading )?([^"]+)"\)', ln)
            if m and info["name"].startswith("Song "):
                info["name"] = m.group(1)
            m = _ASSIGN_RE.match(ln)
            if not m:
                continue
            k, v = m.group(1), m.group(2)
            if k in ("track1_id", "track2_id"):
                sm = re.match(r'"([^"]*)"', v)
                if sm:
                    info["track1" if k == "track1_id" else "track2"] = sm.group(1)
            elif k in ("bpm", "track_length", "signature", "notespeed", "startoffset"):
                n = _num(v)
                if n is not None:
                    info[k] = n
        infos[b["id"]] = info

    # nicer names from the in-game song list
    if draw_path and os.path.exists(draw_path):
        dtext = read_text(draw_path)
        names = {}
        for m in re.finditer(r'_trackname\[(\d+)\]\s*=\s*stringsetloc\("([^"]+)"', dtext):
            names[int(m.group(1))] = m.group(2)
        sel = {}
        for m in re.finditer(r"if \(arg0 == (\d+)\)\s*return (\d+);", text):
            sel[int(m.group(1))] = int(m.group(2))
        for sidx, sid in sel.items():
            if sid in infos and sidx in names and names[sidx] != "reserved":
                infos[sid]["name"] = names[sidx]
    if tools_path and os.path.exists(tools_path):
        infos_save = parse_savestrings(tools_path)
        for sid, suf in infos_save.items():
            if sid in infos:
                infos[sid]["savestring"] = suf
    return infos


def parse_savestrings(tools_path):
    text = read_text(tools_path)
    lines = text.split(_newline(text))
    funcs = find_functions(lines)
    out = {}
    if "scr_rhythmgame_editor_savestring" not in funcs:
        return out
    blocks, _, _ = find_arg0_blocks(lines, *funcs["scr_rhythmgame_editor_savestring"])
    for b in blocks:
        for ln in lines[b["open_line"] : b["close_line"]]:
            m = re.search(r'__savestring \+= "([^"]+)"', ln)
            if m:
                out[b["id"]] = m.group(1)
    out.setdefault(0, "")
    return out


# --------------------------------------------------------------------------- ranks


def parse_rank_scores(songload_path):
    """scr_rhythmgame_rank_scores: {song_id: [C, B, A, S, T]} plus a "default" entry."""
    try:
        text = read_text(songload_path)
    except OSError:
        return {}
    m = re.search(r"function scr_rhythmgame_rank_scores\(.*?\n\}", text, re.S)
    if not m:
        return {}
    body = m.group(0)
    out = {}
    d = re.search(r"var _rank_scores = \[([\d,\s]+)\]", body)
    if d:
        out["default"] = [int(x) for x in d.group(1).split(",")]
    for sid, vals in re.findall(r"if \(arg0 == (\d+)\)\s*_rank_scores = \[([\d,\s]+)\]", body):
        out[int(sid)] = [int(x) for x in vals.split(",")]
    return out
