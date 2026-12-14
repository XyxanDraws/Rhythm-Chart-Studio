"""Read bits of a GameMaker data.win: sprite origins (SPRT) and a few sound effects (SOND/AUDO).

UndertaleModTool's PNG export doesn't keep each sprite's origin, but the game draws every sprite
relative to it, so without it poses don't line up. Only sprite names, sizes and origins
are read from SPRT.
"""

import struct


def _chunks(f):
    f.seek(0)
    if f.read(4) != b"FORM":
        raise ValueError("not a GameMaker data file")
    total = struct.unpack("<I", f.read(4))[0]
    pos = 8
    out = {}
    while pos < total + 8:
        f.seek(pos)
        name = f.read(4)
        size = struct.unpack("<I", f.read(4))[0]
        out[name.decode("ascii", "replace")] = (pos + 8, size)
        pos += 8 + size
    return out


def _cstr(f, ptr):
    """GameMaker string pointers point at the text (the length sits 4 bytes before it)."""
    f.seek(ptr - 4)
    n = struct.unpack("<I", f.read(4))[0]
    if n > 512:
        return None
    return f.read(n).decode("utf-8", "replace")


def read_sprite_origins(path, wanted_prefixes=("spr_",)):
    """Return {sprite_name: (width, height, origin_x, origin_y)}."""
    out = {}
    with open(path, "rb") as f:
        ch = _chunks(f)
        if "SPRT" not in ch:
            raise ValueError("no SPRT chunk")
        start, _ = ch["SPRT"]
        f.seek(start)
        count = struct.unpack("<I", f.read(4))[0]
        ptrs = struct.unpack(f"<{count}I", f.read(4 * count))
        for p in ptrs:
            if not p:
                continue
            f.seek(p)
            name_ptr, w, h = struct.unpack("<I2i", f.read(12))
            f.read(16)  # margins
            f.read(4 * 5)  # transparent, smooth, preload, bbox mode, sep masks
            ox, oy = struct.unpack("<2i", f.read(8))
            name = _cstr(f, name_ptr)
            if name and name.startswith(wanted_prefixes) and 0 < w < 4096 and 0 < h < 4096:
                out[name] = (w, h, ox, oy)
    return out


def read_sprite_ids(path):
    """Return {sprite_id: sprite_name}; a sprite's id is its position in the SPRT list."""
    out = {}
    with open(path, "rb") as f:
        ch = _chunks(f)
        if "SPRT" not in ch:
            return out
        start, _ = ch["SPRT"]
        f.seek(start)
        count = struct.unpack("<I", f.read(4))[0]
        ptrs = struct.unpack(f"<{count}I", f.read(4 * count))
        for i, p in enumerate(ptrs):
            if p:
                f.seek(p)
                name = _cstr(f, struct.unpack("<I", f.read(4))[0])
                if name:
                    out[i] = name
    return out


def extract_sounds(path, names):
    """Return {name: wav/ogg bytes} for sound effects, read from data.win's SOND list and the
    AUDO chunk of data.win (audio group 0) or the audiogroupN.dat next to it."""
    import os

    want = set(names)
    found = {}
    with open(path, "rb") as f:
        ch = _chunks(f)
        if "SOND" not in ch:
            return found
        start, _ = ch["SOND"]
        f.seek(start)
        count = struct.unpack("<I", f.read(4))[0]
        ptrs = struct.unpack(f"<{count}I", f.read(4 * count))
        for p in ptrs:
            if not p:
                continue
            f.seek(p)
            name_ptr, _flags, _type, _file, _eff, _vol, _pitch, group, audio = struct.unpack(
                "<5I2f2i", f.read(36)
            )
            name = _cstr(f, name_ptr) if name_ptr >= 4 else None
            if name in want:
                found[name] = (group, audio)
    out = {}
    for name, (group, audio) in found.items():
        src = path if group == 0 else os.path.join(os.path.dirname(path), f"audiogroup{group}.dat")
        if not os.path.exists(src) or audio < 0:
            continue
        with open(src, "rb") as f:
            ch = _chunks(f)
            if "AUDO" not in ch:
                continue
            start, _ = ch["AUDO"]
            f.seek(start)
            count = struct.unpack("<I", f.read(4))[0]
            if audio >= count:
                continue
            f.seek(start + 4 + 4 * audio)
            f.seek(struct.unpack("<I", f.read(4))[0])
            n = struct.unpack("<I", f.read(4))[0]
            out[name] = f.read(n)
    # streamed sounds (snd_closet_impact and friends) are .ogg files next to data.win
    for name in want - set(out):
        p = os.path.join(os.path.dirname(path), name + ".ogg")
        if os.path.exists(p):
            with open(p, "rb") as f:
                out[name] = f.read()
    return out


def sound_ext(data):
    return ".ogg" if data[:4] == b"OggS" else ".wav"
