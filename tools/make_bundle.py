"""Copy the game files the editor needs into bundle/, so they get built into the exe.

    python tools/make_bundle.py [CODE_DIR SPRITES_DIR [SFX_DIR]]

CODE_DIR     UndertaleModTool "Export All Code" folder. Only the rhythm game scripts are copied.
SPRITES_DIR  "Export All Sprites" folder. Only the sprites the editor draws are copied.
SFX_DIR      exported sound effects, or chapter5_windows to read the two menu sounds from data.win.

Folders that aren't given are taken from config.json or asked for. The game's music is never
bundled: the exe reads it from the user's own install.
"""

import os
import re
import shutil
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "bundle")

CODE_FILES = re.compile(r"^gml_(GlobalScript_scr_rhythmgame|Object_obj_rhythmgame).*\.gml$")
# everything a performer/lane/stage can show, plus anything an event may switch to
SPRITE_NAMES = re.compile(
    r"^spr_(kris_(guitar|rock)|susie_(drum|rock)|ralsei_(sing|rock)|rhythmgame_|"
    r"whitegradientdown_rhythm|board_(kris|susie|ralsei)_walk_down|head(kris|susie|ralsei)$|"
    r"bname(kris|susie|ralsei)$|singing_arrow|noellehouse_dess_guitar$|heart$)"
)


def copy_tree_filtered(src, dst, keep):
    n = 0
    for name in sorted(os.listdir(src)):
        p = os.path.join(src, name)
        if keep(name):
            if os.path.isdir(p):
                shutil.copytree(p, os.path.join(dst, name), dirs_exist_ok=True, copy_function=shutil.copyfile)
            else:
                os.makedirs(dst, exist_ok=True)
                shutil.copyfile(p, os.path.join(dst, name))
            n += 1
    return n


def make_icon(sprites, ico_path):
    """Write the exe icon (Dess's angled guitar, shadow removed) as a .ico holding PNG images."""
    import io
    import struct

    png = os.path.join(sprites, "spr_noellehouse_dess_guitar", "spr_noellehouse_dess_guitar_0.png")
    if not os.path.exists(png):
        return False
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame

    src = pygame.image.load(png)
    px = pygame.PixelArray(src)
    for c in ((163, 144, 163), (76, 72, 120)):  # remove the floor and wall shadow
        px.replace(c + (255,), (0, 0, 0, 0))
    del px
    src = src.subsurface(src.get_bounding_rect()).copy()
    side = max(src.get_size())
    sq = pygame.Surface((side, side), pygame.SRCALPHA)
    sq.blit(src, ((side - src.get_width()) // 2, (side - src.get_height()) // 2))
    images = []
    for size in (16, 24, 32, 48, 64, 128, 256):
        k = max(1, size // side)
        img = pygame.transform.scale(sq, (side * k, side * k))
        if img.get_width() > size:
            img = pygame.transform.smoothscale(sq, (size, size))
        canvas = pygame.Surface((size, size), pygame.SRCALPHA)
        canvas.blit(img, ((size - img.get_width()) // 2, (size - img.get_height()) // 2))
        if size == 256:
            buf = io.BytesIO()
            pygame.image.save(canvas, buf, "png")
            blob = buf.getvalue()
        else:
            blob = dib(canvas, size)  # classic bitmap entries: every Windows version reads these
        images.append((size, blob))
    head = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, data = b"", b""
    for size, blob in images:
        entries += struct.pack(
            "<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(blob), offset + len(data)
        )
        data += blob
    with open(ico_path, "wb") as f:
        f.write(head + entries + data)
    return True


def dib(surface, size):
    """32-bit BGRA bitmap (bottom-up) + empty AND mask, the way .ico files store small icons."""
    import struct

    rgba = pygame_bytes(surface)
    rows = [rgba[y * size * 4 : (y + 1) * size * 4] for y in range(size)]
    pixels = b"".join(
        bytes(r[i + 2 : i + 3] + r[i + 1 : i + 2] + r[i : i + 1] + r[i + 3 : i + 4])
        for row in reversed(rows)
        for r in [row]
        for i in range(0, len(row), 4)
    )
    mask_row = ((size + 31) // 32) * 4
    header = struct.pack(
        "<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, len(pixels) + mask_row * size, 0, 0, 0, 0
    )
    return header + pixels + b"\0" * (mask_row * size)


def pygame_bytes(surface):
    import pygame

    return pygame.image.tobytes(surface, "RGBA")


def saved_folders():
    """Folders already set in the program (config.json in dist/ or next to main.py)."""
    import json

    for p in (os.path.join(ROOT, "dist", "config.json"), os.path.join(ROOT, "config.json")):
        try:
            with open(p, encoding="utf-8") as f:
                cfg = json.load(f)
            if cfg.get("code_dir"):
                return cfg
        except (OSError, ValueError):
            pass
    return {}


def save_sfx_dir(sfx):
    """Remember the SFX folder in config.json so the next bundle suggests it."""
    import json

    if not sfx:
        return
    for p in (os.path.join(ROOT, "dist", "config.json"), os.path.join(ROOT, "config.json")):
        try:
            with open(p, encoding="utf-8") as f:
                cfg = json.load(f)
            cfg["sfx_dir"] = sfx
            with open(p, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=1)
            return
        except (OSError, ValueError):
            pass


def data_win_in(p):
    """data.win from a data.win path, a chapter5_windows folder, or a DELTARUNE folder."""
    if not p:
        return ""
    for c in (p, os.path.join(p, "data.win"), os.path.join(p, "chapter5_windows", "data.win")):
        if os.path.isfile(c) and os.path.basename(c).lower() == "data.win":
            return c
    return ""


def find_sfx_source(near, cfg):
    """Look around the code/Sprites folders (up to 3 levels up) for an SFX export holding the
    menu sounds, else a chapter5_windows/data.win to read them from."""
    dw = data_win_in(cfg.get("data_win", "")) or data_win_in(cfg.get("game_dir", ""))
    seen = set()
    for start in near:
        d = os.path.abspath(start) if start else ""
        for _ in range(4):
            if not d or d in seen:
                break
            seen.add(d)
            try:
                kids = os.listdir(d)
            except OSError:
                kids = []
            for k in kids:
                kp = os.path.join(d, k)
                if not os.path.isdir(kp):
                    continue
                if re.search(r"sfx|sound", k, re.I):
                    for root, dirs, files in os.walk(kp):
                        if "snd_menumove.wav" in files or "snd_menumove.ogg" in files:
                            return kp
                        if root.count(os.sep) - kp.count(os.sep) >= 3:
                            dirs[:] = []
            if not dw:
                for root, dirs, files in os.walk(d):
                    if "data.win" in files and os.path.basename(root).lower() == "chapter5_windows":
                        dw = os.path.join(root, "data.win")
                        break
                    if root.count(os.sep) - d.count(os.sep) >= 3:
                        dirs[:] = []
            d = os.path.dirname(d)
    return dw


def pick(title, initial=""):
    print(title)
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askdirectory(title=title, parent=root, initialdir=initial or None) or ""
        root.destroy()
        return path
    except Exception:
        hint = f" [Enter = {initial}]" if initial else ""
        return input(title + hint + ": ").strip().strip('"') or initial


def has_menu_sounds(folder):
    for root, dirs, files in os.walk(folder):
        if any(
            os.path.splitext(f)[0] == "snd_menumove" and f.lower().endswith((".wav", ".ogg")) for f in files
        ):
            return True
        if root.count(os.sep) - folder.count(os.sep) >= 3:
            dirs[:] = []
    return False


def ask_sfx(found):
    """Always ask for the SFX folder (snd_menumove / snd_select). Cancel uses what was found nearby."""
    while True:
        p = pick(
            "Pick your exported sound effects folder (SFX, has snd_menumove.wav), or your chapter5_windows "
            "folder to read them from data.win" + (" - Cancel uses " + found if found else ""),
            found if found and os.path.isdir(found) else os.path.dirname(found or ""),
        )
        if not p:
            return found
        if data_win_in(p) or has_menu_sounds(p):
            return p
        print(f"  No snd_menumove / snd_select (or data.win) in {p}, pick again.")


def main():
    args = sys.argv[1:] + ["", "", ""]
    cfg = saved_folders()
    code = args[0] or cfg.get("code_dir", "")
    sprites = args[1] or cfg.get("sprites_dir", "")
    sfx = args[2] or cfg.get("sfx_dir", "")
    if not os.path.exists(os.path.join(code, "gml_GlobalScript_scr_rhythmgame_notechart.gml")):
        code = pick("Pick your exported GML code folder (has gml_GlobalScript_scr_rhythmgame_notechart.gml)")
    if not os.path.isdir(sprites):
        sprites = pick("Pick your exported Sprites folder")
    if not args[2]:  # not given on the command line: ask (suggesting one found nearby)
        if not (sfx and os.path.exists(sfx)):
            sfx = find_sfx_source([code, sprites], cfg)
        sfx = ask_sfx(sfx)
    save_sfx_dir(sfx)
    print(f"Code:    {code}\nSprites: {sprites}\nSFX:     {sfx or '(skipped)'}\n")
    if not os.path.isdir(sprites):
        sys.exit("No Sprites folder picked.")
    if not os.path.exists(os.path.join(code, "gml_GlobalScript_scr_rhythmgame_notechart.gml")):
        sys.exit(f"No gml_GlobalScript_scr_rhythmgame_notechart.gml in {code}")

    def _writable(func, path, _exc):  # read-only files (e.g. copied from a game export) on Windows
        os.chmod(path, 0o666)
        func(path)

    if os.path.exists(OUT):
        shutil.rmtree(OUT, onexc=_writable) if sys.version_info >= (3, 12) else shutil.rmtree(
            OUT, onerror=_writable
        )
    n = copy_tree_filtered(code, os.path.join(OUT, "code"), lambda f: bool(CODE_FILES.match(f)))
    print(f"code:    {n} scripts")
    n = copy_tree_filtered(sprites, os.path.join(OUT, "sprites"), lambda f: bool(SPRITE_NAMES.match(f)))
    print(f"sprites: {n} sprites")
    want = {"snd_menumove", "snd_select"}  # the sounds the editor plays (App.SFX)
    n = 0
    snd = os.path.join(OUT, "sounds")
    os.makedirs(snd, exist_ok=True)
    if sfx and os.path.isdir(sfx):
        for root, _, files in os.walk(sfx):
            for f in files:
                stem, ext = os.path.splitext(f)
                if stem in want and ext.lower() in (".wav", ".ogg"):
                    shutil.copyfile(os.path.join(root, f), os.path.join(snd, f))
                    want.discard(stem)
                    n += 1
    # anything still missing: pull it out of the game's data.win (and audiogroup files)
    dw = data_win_in(sfx) or data_win_in(cfg.get("data_win", "")) or data_win_in(cfg.get("game_dir", ""))
    if want and dw:
        try:
            sys.path.insert(0, ROOT)
            from rcs.datawin import extract_sounds

            for name, data in extract_sounds(dw, sorted(want)).items():
                with open(os.path.join(snd, name + ".wav"), "wb") as f:
                    f.write(data)
                want.discard(name)
                n += 1
            print(f"         (read from {dw})")
        except Exception as e:
            print(f"         couldn't read sounds from {dw}: {e}")
    print(f"sounds:  {n} menu sounds" + (f" (MISSING: {', '.join(sorted(want))})" if want else ""))
    if want:
        print(
            "WARNING: the exe will have no menu sounds until a chapter5_windows folder is picked in it.\n"
            "         Run again with your SFX folder or chapter5_windows as the 3rd folder to bundle them."
        )
    if make_icon(os.path.join(OUT, "sprites"), os.path.join(OUT, "icon.ico")):
        shutil.copyfile(os.path.join(OUT, "icon.ico"), os.path.join(ROOT, "icon.ico"))
        print("icon:    Dess's guitar")
    else:
        print("icon:    spr_noellehouse_dess_guitar not found in the Sprites folder, keeping icon.ico")
    print(f"\nBundle ready in {OUT}. Now run build_bundled.bat.")


if __name__ == "__main__":
    main()
