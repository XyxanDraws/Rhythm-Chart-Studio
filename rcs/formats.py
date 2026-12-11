"""Chart formats used by the community rhythm mods.

Enhanced Rhythm Songs UPDATED (ERS), one slot N per song:
  music_timing_customsong{N}.txt          Kris / guitar   time,type,end
  music_timing_customsong{N}_drums.txt    Susie / drums
  music_timing_customsong{N}_vocals.txt   Ralsei / vocals
  music_timing_customsong_info{N}.txt     song info, one value per line
  music_timing_customsong_lyrics{N}.txt   time,text,censored,   (empty text clears the lyric)
  music_timing_customsong_events{N}.txt   who,time,property,value
  *_hard.txt versions of the three charts for Hard mode

Lightner's Live NEO (.neo):
  "Key: "value"" header, blank line, then note sections separated by blank lines:
  guitar, drums, vocals (time|type|end), then lyrics. Anything after that is kept as-is.
  Hard mode is a second file, <name>_hard.neo.
"""

import os
import re

# The ERS info file, one value per line (from the mod's own readme):
#   1  song file without guitar         7  low quality preview sound
#   2  guitar sounds file               8  crisp preview sound
#   3  length in seconds                9  track start position (usually 0, blank = automatic)
#   4  BPM                             10  song name
#   5  note speed                      11  "true" = play files 1 and 2 together, else just one
#   6  ranks: C, B, A, S, T            12  cover image (a .png in SongAlbums)
ERS_INFO_KEYS = [
    "track1",
    "track2",
    "track_length",
    "bpm",
    "notespeed",
    "ranks",
    "preview",
    "preview_alt",
    "track_start",
    "name",
    "separate",
    "cover",
]


def ers_num(x):
    x = float(x)
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    return f"{x:.2f}"


def _f(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def _read(path):
    with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as f:
        return f.read()


def _write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def parse_notes(lines, sep=","):
    notes = []
    for ln in lines:
        a = ln.strip().split(sep)
        if len(a) < 2:
            continue
        v = [_f(x) for x in a[:4]]
        if v[0] is None or v[1] is None:
            continue
        end = v[2] if len(v) > 2 and v[2] is not None else 0.0
        anim = int(v[3]) if len(v) > 3 and v[3] is not None else 0
        notes.append([v[0], int(v[1]), end, anim])
    return notes


def note_lines(notes, sep=","):
    out = []
    for t, typ, end, anim in notes:
        s = sep.join([ers_num(t), str(int(typ)), ers_num(end) if end > 0 else "0"])
        if anim:
            s += sep + str(int(anim))
        out.append(s)
    return out


# --------------------------------------------------------------------------- ERS

# slot is a number, or a literal X in template files
_ERS_RE = re.compile(
    r"music_timing_customsong(?:_info|_lyrics|_events)?(\d+|X)(?:_drums|_vocals)?(?:_hard)?\.txt$", re.I
)


def ers_slot_from_path(path):
    m = _ERS_RE.search(os.path.basename(path))
    if not m:
        return None
    g = m.group(1)
    return int(g) if g.isdigit() else g.upper()


def find_oggs(folder, depth=2):
    """All .ogg files in folder and up to `depth` levels of subfolders (e.g. CUSTOM_SONGS)."""
    out = []
    base = folder.rstrip("\\/").count(os.sep)
    for root, dirs, files in os.walk(folder):
        if root.count(os.sep) - base >= depth:
            dirs[:] = []
        out += [os.path.join(root, f) for f in sorted(files) if f.lower().endswith(".ogg")]
    return out


def guess_dirs(folder):
    """Folders where a chart's .ogg may be: the chart's folder, its parents, and a mus folder
    beside any of them (exports keep the music in a separate mus folder)."""
    folder = os.path.abspath(folder)
    up = [folder, os.path.dirname(folder), os.path.dirname(os.path.dirname(folder))]
    out = []
    for d in up + [os.path.join(x, "mus") for x in up]:
        if d not in out:
            out.append(d)
    return out


def nearby_oggs(folder):
    """.ogg files in the folder (and subfolders) plus the mus folder beside it or its parent."""
    out = find_oggs(folder)
    for d in guess_dirs(folder)[3:]:
        if os.path.isdir(d):
            out += [o for o in find_oggs(d) if o not in out]
    return out


def scan_folder(folder):
    """Find importable mod charts in a folder.

    Returns a list of dicts: {"kind": "ers", "slot": n, "path": a file of that slot, "files": [...]}
    or {"kind": "neo", "path": ...}. Each also gets "oggs": .ogg files found nearby.
    """
    out = []
    try:
        files = sorted(os.listdir(folder))
    except OSError:
        return out
    oggs = nearby_oggs(folder)
    slots = {}
    for f in files:
        n = ers_slot_from_path(f)
        if n is not None:
            slots.setdefault(n, []).append(f)
    for n, fl in sorted(slots.items(), key=lambda kv: (isinstance(kv[0], str), kv[0])):
        out.append({"kind": "ers", "slot": n, "path": os.path.join(folder, fl[0]), "files": fl, "oggs": oggs})
    low = {f.lower() for f in files}
    for f in files:
        fl = f.lower()
        if fl.endswith("_hard.neo") and fl[:-9] + ".neo" in low:
            continue  # loaded together with its Normal .neo
        if fl.endswith(".neo"):
            out.append({"kind": "neo", "path": os.path.join(folder, f), "oggs": oggs})
    return out


def _find_ers(folder, name):
    """Case-insensitive lookup, and tolerate prefixes like 'abc123-' from downloads."""
    want = name.lower()
    try:
        files = os.listdir(folder)
    except OSError:
        return ""
    for f in files:
        fl = f.lower()
        if fl == want or fl.endswith("-" + want):
            return os.path.join(folder, f)
    return ""


def read_ers(any_file):
    """Load an ERS song from any one of its files. Only _info is required; the lead/drums/vocals
    charts, _lyrics and _events are read when present. Returns dict(song=..., charts=...)."""
    folder = os.path.dirname(os.path.abspath(any_file))
    n = ers_slot_from_path(any_file)
    if n is None:
        raise ValueError("Not an Enhanced Rhythm Songs file name (music_timing_customsong...)")
    need = {
        0: f"music_timing_customsong{n}.txt",
        1: f"music_timing_customsong{n}_drums.txt",
        2: f"music_timing_customsong{n}_vocals.txt",
        "info": f"music_timing_customsong_info{n}.txt",
        "lyrics": f"music_timing_customsong_lyrics{n}.txt",
    }
    found = {k: _find_ers(folder, v) for k, v in need.items()}
    # only the _info file is required (plus the .ogg): charts, lyrics and events that aren't there
    # yet start empty and can be made in the editor, then exported
    if not found["info"]:
        raise ValueError(f"Enhanced Rhythm Songs import needs {need['info']} (and the song's .ogg).")
    files = {k: found[k] for k in (0, 1, 2)}
    charts = {inst: parse_notes(_read(p).splitlines()) if p else [] for inst, p in files.items()}
    hard = {}
    for inst, suffix in ERS_CHART_SUFFIX:
        hp = _find_ers(folder, f"music_timing_customsong{n}{suffix}_hard.txt")
        hard[inst] = parse_notes(_read(hp).splitlines()) if hp else []

    song = {
        "name": f"Custom song {n}",
        "bpm": 120.0,
        "signature": 4.0,
        "track_length": 0.0,
        "notespeed": 120.0,
        "bpm_changes": [],
        "ts_changes": [],
        "ers_slot": n,
        "lyrics": [],
    }
    info_p = found["info"]
    if info_p:
        raw = _read(info_p).splitlines()
        song["ers_info_raw"] = raw
        vals = {k: (raw[i].strip() if i < len(raw) else "") for i, k in enumerate(ERS_INFO_KEYS) if k}
        song["track1"], song["track2"] = vals["track1"], vals["track2"]
        for k in ("track_length", "bpm", "notespeed"):
            if _f(vals[k]) is not None:
                song[k] = _f(vals[k])
        if vals["name"]:
            song["name"] = vals["name"]
        rk = [_f(x) for x in vals.get("ranks", "").split(",")]
        if len(rk) == 5 and all(x is not None for x in rk):
            song["ranks"] = [int(x) for x in rk]  # C, B, A, S, T
    lyr_p = found["lyrics"]
    if lyr_p:
        for ln in _read(lyr_p).splitlines():
            t, _, rest = ln.partition(",")
            if _f(t) is None:
                continue
            # time,lyric,censored,  - a second text after the lyric is Ralsei's censored version;
            # if nothing follows the lyric's comma the line is uncensored
            if rest.endswith(","):
                rest = rest[:-1]
            text, _, cens = rest.partition(",")
            song["lyrics"].append([_f(t), text, cens.rstrip(",")])
    ev_p = _find_ers(folder, f"music_timing_customsong_events{n}.txt")
    if ev_p:
        song["events"] = read_ers_events(ev_p)
    song["audio_guess_dirs"] = guess_dirs(folder)
    return {"song": song, "charts": charts, "hard": hard}


# Enhanced Rhythm Songs events: who,time,property,value[,extra...]  e.g. vocals,141.13,sprite_index,1814,1
# For performer properties, drums = Susie, vocals = Ralsei, lead = Kris.
PERFORMER_PROPS = ("sprite_index", "image_index", "image_speed", "shakeamt", "idle", "mid", "animspeed")
_ERS_WHO_IN = {
    "drums": "susie",
    "vocals": "ralsei",
    "lead": "kris",
    "guitar": "kris",
    "kris": "kris",
    "susie": "susie",
    "ralsei": "ralsei",
}
_ERS_WHO_OUT = {"susie": "drums", "ralsei": "vocals", "kris": "lead"}


def read_ers_events(path):
    out = []
    for ln in _read(path).splitlines():
        a = [x.strip() for x in ln.split(",")]
        if len(a) < 4 or _f(a[1]) is None:
            continue
        who = a[0].lower()
        if a[2] in PERFORMER_PROPS:
            who = _ERS_WHO_IN.get(who, who)
        out.append({"t": _f(a[1]), "who": who, "prop": a[2], "value": a[3], "extra": a[4:]})
    out.sort(key=lambda e: e["t"])
    return out


def write_ers_events(path, events):
    lines = []
    for e in sorted(events, key=lambda e: e["t"]):
        who = _ERS_WHO_OUT.get(e["who"], e["who"])
        row = [who, ers_num(e["t"]), e["prop"], str(e["value"])] + [str(x) for x in (e.get("extra") or ["1"])]
        lines.append(",".join(row))
    _write(path, "\n".join(lines) + ("\n" if lines else ""))


ERS_CHART_SUFFIX = ((0, ""), (1, "_drums"), (2, "_vocals"))


def write_ers(folder, n, song, charts, hard=None):
    """Write the ERS files for slot n. Only the _info file is always written: lead/drums/vocals,
    their _hard versions, lyrics and events are written when they have something in them (and
    left-over copies from an earlier export are removed). Returns list of paths."""
    paths = []
    for tag, cs in (("", charts), ("_hard", hard or {})):
        for inst, suffix in ERS_CHART_SUFFIX:
            p = os.path.join(folder, f"music_timing_customsong{n}{suffix}{tag}.txt")
            notes = cs.get(inst, [])
            if notes:
                _write(p, "\n".join(note_lines(notes)) + "\n")
                paths.append(p)
            elif os.path.exists(p):
                os.remove(p)

    raw = list(song.get("ers_info_raw") or [])
    while len(raw) < 12:
        raw.append("")
    track2 = song.get("ers_track2") or song.get("track2") or ""
    track1 = song.get("ers_track1") or song.get("track1") or track2
    if not raw[0]:
        raw[0] = track1 if "\\" in track1 or "/" in track1 else "CUSTOM_SONGS\\" + os.path.basename(track1)
    if not raw[1]:
        raw[1] = track2 if "\\" in track2 or "/" in track2 else "CUSTOM_SONGS\\" + os.path.basename(track2)
    raw[2] = ers_num(round(song.get("track_length") or 0))
    raw[3] = ers_num(song.get("bpm", 120))
    if not raw[4]:
        raw[4] = ers_num(song.get("notespeed", 120))
    if song.get("ranks"):
        raw[5] = ", ".join(str(int(x)) for x in song["ranks"])
    elif not raw[5]:
        raw[5] = "50000, 60000, 87000, 90000, 100000"
    if not raw[6]:
        raw[6] = raw[1]
    if not raw[7]:
        raw[7] = raw[1]
    raw[9] = song.get("name", raw[9])
    if not raw[10]:
        # two different files (no guitar + guitar) have to play together
        raw[10] = "true" if raw[0] != raw[1] else "false"
    p = os.path.join(folder, f"music_timing_customsong_info{n}.txt")
    _write(p, "\n".join(raw) + "\n")
    paths.append(p)

    # the events and lyrics files are optional: only write them when the song has some, and
    # remove ones left over from an earlier export of this slot
    p = os.path.join(folder, f"music_timing_customsong_events{n}.txt")
    if song.get("events"):
        write_ers_events(p, song["events"])
        paths.append(p)
    elif os.path.exists(p):
        os.remove(p)

    p = os.path.join(folder, f"music_timing_customsong_lyrics{n}.txt")
    lyr = sorted(song.get("lyrics") or [], key=lambda x: x[0])
    if not lyr:
        if os.path.exists(p):
            os.remove(p)
        return paths

    # Enhanced Rhythm Songs has one text per line: the censored (Ralsei) version isn't stored there
    def lyr_line(it):
        if not it[1]:
            return f"{ers_num(it[0])},\n"
        cens = it[2] if len(it) > 2 else ""
        return f"{ers_num(it[0])},{it[1]},{cens + ',' if cens else ''}\n"

    _write(p, "".join(lyr_line(it) for it in lyr))
    paths.append(p)
    return paths


# --------------------------------------------------------------------------- NEO

_HDR_RE = re.compile(r'^([^:]+):\s*"?(.*?)"?\s*$')


NEO_MARKER = "(/!\\ Chart saved below /!\\)"


def _read_neo_one(path):
    """Lightner's Live NEO. Version 3 writes notes as t,type,end after a marker line;
    version 4 writes t|type|end. Sections (split by blank lines): Kris, Susie, Ralsei, lyrics."""
    text = _read(path).replace("\r\n", "\n")
    lines = text.split("\n")
    i = 0
    header = []
    while i < len(lines) and lines[i].strip() != "":
        header.append(lines[i])
        i += 1
    i += 1
    marker = False
    if i < len(lines) and lines[i].strip().startswith("(/!"):
        marker = True
        i += 1
    sections = [[]]
    for ln in lines[i:]:
        if ln.strip() == "":
            sections.append([])
        else:
            sections[-1].append(ln)
    while len(sections) < 3:
        sections.append([])

    hdr = {}
    for h in header:
        m = _HDR_RE.match(h)
        if m:
            hdr[m.group(1).strip()] = m.group(2)
    version = 4
    m = re.match(r"\s*Version\s*:\s*(\d+)", header[0] if header else "")
    if m:
        version = int(m.group(1))

    def notes(sec):
        out = []
        for ln in sec:
            sep = "|" if "|" in ln else ","
            out += parse_notes([ln], sep)
        return out

    # lyrics: the first section after Ralsei's whose lines look like time|text|censored
    lyrics, tail = [], sections[3:]
    for k, sec in enumerate(tail):
        if sec and all(
            "|" in ln
            and _f(ln.split("|")[0]) is not None
            and not re.fullmatch(r"-?[\d.]+\|\d\|[\d.]+(\|\d)?", ln.strip())
            for ln in sec
            if ln.strip()
        ):
            for ln in sec:
                parts = ln.split("|")
                lyrics.append(
                    [_f(parts[0]), parts[1] if len(parts) > 1 else "", parts[2] if len(parts) > 2 else ""]
                )
            tail = tail[:k] + [["__LYRICS__"]] + tail[k + 1 :]
            break
    song = {
        "name": os.path.splitext(os.path.basename(path))[0],
        "bpm": _f(hdr.get("BPM")) or 120.0,
        "signature": _f(hdr.get("Time signature")) or 4.0,
        "track_length": _f(hdr.get("Track length")) or 0.0,
        "notespeed": _f(hdr.get("Note speed")) or 120.0,
        "track2": hdr.get("Music file", ""),
        "track1": hdr.get("Music file no guitar", "") or hdr.get("Music file", ""),
        "bpm_changes": [],
        "ts_changes": [],
        "lyrics": lyrics,
        "neo_header": header,
        "neo_version": version,
        "neo_marker": marker,
        "neo_tail": tail,
        "audio_guess_dirs": guess_dirs(os.path.dirname(os.path.abspath(path))),
    }
    rk = [_f(hdr.get(k)) for k in ("C", "B", "A", "S", "T")]
    if all(x is not None for x in rk):
        song["ranks"] = [int(x) for x in rk]  # C, B, A, S, T
    charts = {0: notes(sections[0]), 1: notes(sections[1]), 2: notes(sections[2])}
    return {"song": song, "charts": charts}


def read_neo(path):
    """Load a .neo plus its Hard chart (<name>_hard.neo next to it) when there is one.
    Returns dict(song=..., charts=..., hard=...)."""
    stem, ext = os.path.splitext(path)
    if stem.lower().endswith("_hard"):
        base = stem[:-5] + ext
        if os.path.exists(base):
            path, stem = base, stem[:-5]
        else:  # only a Hard chart: Normal starts empty
            d = _read_neo_one(path)
            d["song"]["name"] = os.path.basename(stem[:-5]) or d["song"]["name"]
            d["hard"], d["charts"] = d["charts"], {0: [], 1: [], 2: []}
            return d
    d = _read_neo_one(path)
    hp = stem + "_hard" + ext
    if not os.path.exists(hp):
        hp = next(
            (
                os.path.join(os.path.dirname(path), f)
                for f in os.listdir(os.path.dirname(path) or ".")
                if f.lower() == os.path.basename(hp).lower()
            ),
            "",
        )
    d["hard"] = _read_neo_one(hp)["charts"] if hp else {}
    return d


def _set_header(header, key, value):
    for i, h in enumerate(header):
        m = _HDR_RE.match(h)
        if m and m.group(1).strip() == key:
            header[i] = f'{key}: "{value}"'
            return
    header.append(f'{key}: "{value}"')


def write_neo(path, song, charts):
    header = list(
        song.get("neo_header")
        or ["Version:4", 'Author: ""', 'Album: ""', 'Symbol file: ""', 'Animation speed: "0"']
    )
    _set_header(header, "BPM", ers_num(song.get("bpm", 120)))
    if song.get("neo_version", 4) >= 4 or any(h.startswith("Time signature") for h in header):
        _set_header(header, "Time signature", ers_num(song.get("signature", 4)))
    _set_header(header, "Track length", ers_num(round(song.get("track_length") or 0)))
    _set_header(header, "Note speed", ers_num(song.get("notespeed", 120)))
    main = os.path.basename(song.get("neo_track2") or song.get("track2") or "")
    alt = os.path.basename(song.get("neo_track1") or song.get("track1") or main)
    _set_header(header, "Music file", main)
    _set_header(header, "Music file no guitar", alt)
    if not song.get("neo_header"):
        for k, v in (
            ("Menu preview", main),
            ("Layer music files", "0"),
            ("C", "5000"),
            ("B", "10000"),
            ("A", "20000"),
            ("S", "30000"),
            ("T", "40000"),
            ("Start", "-1"),
            ("Crowd", "1"),
            ("Kris", "1"),
            ("Susie hits", "1"),
            ("Drums", "1"),
            ("Susie", "1"),
            ("Ralsei hits", "1"),
            ("Vocals", "1"),
            ("Ralsei", "1"),
        ):
            _set_header(header, k, v)
    if song.get("ranks"):
        for k, v in zip(("C", "B", "A", "S", "T"), song["ranks"]):
            _set_header(header, k, str(int(v)))
    sep = "," if song.get("neo_version", 4) < 4 else "|"
    out = list(header)
    if song.get("neo_marker"):
        out += ["", NEO_MARKER] + note_lines(charts.get(0, []), sep)
    else:
        out += [""] + note_lines(charts.get(0, []), sep)
    for inst in (1, 2):
        out += [""] + note_lines(charts.get(inst, []), sep)

    def neo_lyric(it):
        t, txt = it[0], it[1]
        cens = it[2] if len(it) > 2 else ""
        if not txt:
            return f"{ers_num(t)}|"
        return f"{ers_num(t)}|{txt}|{cens}" if cens else f"{ers_num(t)}|{txt}"

    lyr = [neo_lyric(it) for it in sorted(song.get("lyrics") or [], key=lambda x: x[0])]
    tail = song.get("neo_tail")
    if tail is None:
        tail = [["__LYRICS__"], [""]] if lyr else [[], [], [], [""]]
    if lyr and ["__LYRICS__"] not in tail:
        tail = [["__LYRICS__"]] + list(tail)
    for sec in tail:
        out += [""] + (lyr if sec == ["__LYRICS__"] else list(sec))
    text = "\n".join(out)
    _write(path, text)
    return path
