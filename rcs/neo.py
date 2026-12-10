"""Lightner's Live NEO charts (.neo).

    Key: "value" header lines
    (blank line)
    [(/!\\ Chart saved below /!\\)]   <- version 3 files only
    Kris notes
    (blank line)
    Susie notes
    (blank line)
    Ralsei notes
    (blank line)
    lyrics and anything else

Version 3 writes notes as time,type,end and version 4 as time|type|end. Everything after the
three charts is kept as text for now and written back unchanged.
"""

import os
import re
import shutil

from .chart import Project
from .ers import num, parse_notes, read_text, write_text

MARKER = "(/!\\ Chart saved below /!\\)"
HEADER_RE = re.compile(r'^([^:]+):\s*"?(.*?)"?\s*$')
RANKS = ("C", "B", "A", "S", "T")

NEW_HEADER = [
    "Version:4",
    'Author: ""',
    'Album: ""',
    'BPM: "120"',
    'Track length: "0"',
    'Note speed: "120"',
    'Music file: ""',
    'Music file no guitar: ""',
    'Menu preview: ""',
    'Layer music files: "0"',
    'C: "5000"',
    'B: "10000"',
    'A: "20000"',
    'S: "30000"',
    'T: "40000"',
]


def header_get(header, key):
    for line in header:
        m = HEADER_RE.match(line)
        if m and m.group(1).strip() == key:
            return m.group(2)
    return ""


def header_set(header, key, value):
    for i, line in enumerate(header):
        m = HEADER_RE.match(line)
        if m and m.group(1).strip() == key:
            header[i] = f'{key}: "{value}"'
            return
    header.append(f'{key}: "{value}"')


def load(path):
    lines = read_text(path).replace("\r\n", "\n").split("\n")
    i = 0
    header = []
    while i < len(lines) and lines[i].strip():
        header.append(lines[i])
        i += 1
    i += 1
    marker = i < len(lines) and lines[i].strip().startswith("(/!")
    if marker:
        i += 1
    sections = [[]]
    for line in lines[i:]:
        if line.strip():
            sections[-1].append(line)
        else:
            sections.append([])
    sections += [[]] * (3 - len(sections))

    p = Project()
    p.name = os.path.splitext(os.path.basename(path))[0]
    try:
        p.tempo.bpm = float(header_get(header, "BPM"))
    except ValueError:
        pass
    for who, sec in zip(("kris", "susie", "ralsei"), sections[:3]):
        p.charts[who].notes = parse_notes("\n".join(line.replace("|", ",") for line in sec))
    try:
        p.ranks = [int(float(header_get(header, k))) for k in RANKS]
    except ValueError:
        pass
    m = re.match(r"\s*Version\s*:\s*(\d+)", header[0] if header else "")
    p.neo = {
        "header": header,
        "version": int(m.group(1)) if m else 4,
        "marker": marker,
        "tail": "\n\n".join("\n".join(sec) for sec in sections[3:]),
    }
    folder = os.path.dirname(os.path.abspath(path))
    music = header_get(header, "Music file") or header_get(header, "Music file no guitar")
    for d in (folder, os.path.join(folder, "mus"), os.path.join(os.path.dirname(folder), "mus")):
        if music and os.path.isfile(os.path.join(d, music)):
            p.audio = os.path.join(d, music)
            break
    return p


def export(project, out_root, length):
    """Write LightnersLiveNEO/<Name>/<Name>.neo and LightnersLiveNEO/mus/song.ogg.
    Returns the .neo path."""
    neo = project.neo or {}
    header = list(neo.get("header") or NEW_HEADER)
    version = neo.get("version", 4)
    ogg = os.path.basename(project.audio)
    header_set(header, "BPM", num(project.tempo.bpm))
    header_set(header, "Track length", num(round(length)))
    if ogg:
        for k in ("Music file", "Music file no guitar", "Menu preview"):
            if header_get(header, k) or k != "Menu preview":
                header_set(header, k, ogg)
    if project.ranks:
        for k, v in zip(RANKS, project.ranks):
            header_set(header, k, str(v))

    sep = "|" if version >= 4 else ","
    out = header + [""]
    if neo.get("marker"):
        out.append(MARKER)
    for i, who in enumerate(("kris", "susie", "ralsei")):
        if i:
            out.append("")
        for t, kind, end, flag in project.charts[who].notes:
            line = sep.join([num(t), str(kind), num(end) if end > t else "0"])
            out.append(line + (sep + str(flag) if flag else ""))
    if neo.get("tail"):
        out += ["", neo["tail"]]

    name = re.sub(r'[<>:"/\\|?*]', "", project.name).strip() or "song"
    root = os.path.join(out_root, "LightnersLiveNEO")
    path = os.path.join(root, name, name + ".neo")
    write_text(path, "\n".join(out))
    if project.audio and os.path.isfile(project.audio):
        dst = os.path.join(root, "mus", ogg)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.abspath(dst) != os.path.abspath(project.audio):
            shutil.copyfile(project.audio, dst)
    return path
