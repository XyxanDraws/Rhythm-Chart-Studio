"""Enhanced Rhythm Songs (ERS) charts.

One slot N per song, all in one folder:
  music_timing_customsong{N}.txt          Kris (lead)    time,type,end[,flag]
  music_timing_customsong{N}_drums.txt    Susie
  music_timing_customsong{N}_vocals.txt   Ralsei
  music_timing_customsong_info{N}.txt     one value per line, see INFO
  music_timing_customsong_lyrics{N}.txt   \\
  music_timing_customsong_events{N}.txt    > not edited yet, carried through untouched
  ..._hard.txt                            /

end is 0 for a tap. The song's .ogg goes in the game's mus\\CUSTOM_SONGS folder and the info
file points at it as CUSTOM_SONGS\\name.ogg.
"""

import os
import re
import shutil

from .chart import PERFORMERS, Project, _note

SUFFIX = {"kris": "", "susie": "_drums", "ralsei": "_vocals"}

# What each line of the info file holds. Lines 5, 7 and 8 are guessed from example files.
INFO = {"track1": 0, "track2": 1, "length": 2, "bpm": 3, "notespeed": 4, "ranks": 5,
        "preview1": 6, "preview2": 7, "name": 9}
DEFAULT_RANKS = "50000, 60000, 87000, 90000, 100000"

NAME_RE = re.compile(r"music_timing_customsong(?:_info|_lyrics|_events)?(\d+)(?:_drums|_vocals)?(?:_hard)?\.txt$",
                     re.I)


def slot_of(path):
    m = NAME_RE.search(os.path.basename(path))
    return int(m.group(1)) if m else None


def num(x):
    """Numbers the way the mod's own files write them: 12 or 12.34."""
    x = float(x)
    return str(int(round(x))) if abs(x - round(x)) < 1e-9 else f"{x:.2f}"


def read_text(path):
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        return f.read()


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def find(folder, name):
    """Case-insensitive, and allow a 'something-' prefix that some downloads add."""
    for f in os.listdir(folder):
        if f.lower() == name.lower() or f.lower().endswith("-" + name.lower()):
            return os.path.join(folder, f)
    return None


def parse_notes(text):
    notes = []
    for line in text.splitlines():
        parts = line.strip().split(",")
        try:
            t, kind = float(parts[0]), int(float(parts[1]))
        except (ValueError, IndexError):
            continue
        end = float(parts[2]) if len(parts) > 2 and parts[2].strip() else 0.0
        flag = int(float(parts[3])) if len(parts) > 3 and parts[3].strip() else 0
        notes.append(_note([t, kind, end if end > t else t, flag]))
    return sorted(notes)


def note_lines(notes):
    out = []
    for t, kind, end, flag in notes:
        line = f"{num(t)},{kind},{num(end) if end > t else 0}"
        if flag:
            line += f",{flag}"
        out.append(line)
    return "\n".join(out) + "\n"


def find_audio(folder, track):
    """Where the song's .ogg probably is: next to the charts, in CUSTOM_SONGS, or in a mus
    folder nearby (the game's own layout, and the one export() makes)."""
    name = os.path.basename(track.replace("\\", "/"))
    up = [folder, os.path.dirname(folder), os.path.dirname(os.path.dirname(folder))]
    for d in up:
        for sub in ("", "CUSTOM_SONGS", os.path.join("mus", "CUSTOM_SONGS"), "mus"):
            p = os.path.join(d, sub, name)
            if name and os.path.isfile(p):
                return p
    return ""


def load(any_file):
    """Load the ERS slot that any_file belongs to. Only the info file has to be there."""
    folder = os.path.dirname(os.path.abspath(any_file))
    n = slot_of(any_file)
    if n is None:
        raise ValueError("not an Enhanced Rhythm Songs file")
    info_path = find(folder, f"music_timing_customsong_info{n}.txt")
    if not info_path:
        raise ValueError(f"music_timing_customsong_info{n}.txt is missing")
    info = read_text(info_path).splitlines()
    get = lambda k: info[INFO[k]].strip() if len(info) > INFO[k] else ""  # noqa: E731

    p = Project()
    p.name = get("name") or f"Custom song {n}"
    try:
        p.tempo.bpm = float(get("bpm"))
    except ValueError:
        pass
    for who in PERFORMERS:
        f = find(folder, f"music_timing_customsong{n}{SUFFIX[who]}.txt")
        if f:
            p.charts[who].notes = parse_notes(read_text(f))
    extra = {}
    for kind in ("lyrics", "events"):
        f = find(folder, f"music_timing_customsong_{kind}{n}.txt")
        if f:
            extra[kind] = read_text(f)
    for who in PERFORMERS:
        f = find(folder, f"music_timing_customsong{n}{SUFFIX[who]}_hard.txt")
        if f:
            extra["hard" + SUFFIX[who]] = read_text(f)
    try:
        p.ranks = [int(float(x)) for x in get("ranks").split(",")]
        assert len(p.ranks) == 5
    except (ValueError, AssertionError):
        p.ranks = None
    p.ers = {"slot": n, "info": info, "extra": extra}
    p.audio = find_audio(folder, get("track2") or get("track1"))
    return p


def export(project, out_root, length):
    """Write project as ERS into out_root:
        EnhancedRhythmSongs/customsongN/*.txt
        EnhancedRhythmSongs/mus/CUSTOM_SONGS/song.ogg
    Returns the chart folder."""
    n = project.ers["slot"]
    root = os.path.join(out_root, "EnhancedRhythmSongs")
    folder = os.path.join(root, f"customsong{n}")
    os.makedirs(folder, exist_ok=True)

    for who in PERFORMERS:
        path = os.path.join(folder, f"music_timing_customsong{n}{SUFFIX[who]}.txt")
        notes = project.charts[who].notes
        if notes:
            write_text(path, note_lines(notes))
        elif os.path.exists(path):
            os.remove(path)  # left over from an earlier export
    extra = project.ers.get("extra", {})
    for kind in ("lyrics", "events"):
        if extra.get(kind):
            write_text(os.path.join(folder, f"music_timing_customsong_{kind}{n}.txt"), extra[kind])
    for who in PERFORMERS:
        if extra.get("hard" + SUFFIX[who]):
            write_text(os.path.join(folder, f"music_timing_customsong{n}{SUFFIX[who]}_hard.txt"),
                       extra["hard" + SUFFIX[who]])

    ogg = os.path.basename(project.audio)
    if project.audio and os.path.isfile(project.audio):
        dst = os.path.join(root, "mus", "CUSTOM_SONGS", ogg)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.abspath(dst) != os.path.abspath(project.audio):
            shutil.copyfile(project.audio, dst)

    info = list(project.ers.get("info") or [])
    info += [""] * (12 - len(info))
    if ogg:
        for k in ("track1", "track2", "preview1", "preview2"):
            info[INFO[k]] = "CUSTOM_SONGS\\" + ogg
    info[INFO["length"]] = num(round(length))
    info[INFO["bpm"]] = num(project.tempo.bpm)
    info[INFO["notespeed"]] = info[INFO["notespeed"]] or "120"
    if project.ranks:
        info[INFO["ranks"]] = ", ".join(str(int(x)) for x in project.ranks)
    info[INFO["ranks"]] = info[INFO["ranks"]] or DEFAULT_RANKS
    info[INFO["name"]] = project.name
    write_text(os.path.join(folder, f"music_timing_customsong_info{n}.txt"), "\n".join(info) + "\n")
    return folder
