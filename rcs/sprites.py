"""Loads sprites from an UndertaleModTool sprite export (Sprites/<name>/<name>_<frame>.png).

If a sprite is missing the editor draws a simple stand-in shape instead.
"""

import json
import os

import pygame

from .origins_default import ORIGINS

# Fallback origins for sprites missing from data.win / ORIGINS. sprite_origins.json next to
# the program can override any of them: {"spr_name": [x, y]}
DEFAULT_ORIGINS = {
    "spr_rhythmgame_note": "center",
    "spr_rhythmgame_heldnote": "center",
    "spr_rhythmgame_note_big": "center",
    "spr_rhythmgame_button": "center",
    "spr_rhythmgame_editor_arrow": "center",
    "spr_rhythmgame_editor_mouse": [0, 0],
    "spr_singing_arrow": "center",
}


class Sprites:
    def __init__(self, folder, origins_file=None):
        self.folder = folder if folder and os.path.isdir(folder) else None
        self.cache = {}
        self.tint_cache = {}
        self.origins = dict(DEFAULT_ORIGINS)
        self.origins.update({k: list(v) for k, v in ORIGINS.items()})
        if origins_file and os.path.exists(origins_file):
            try:
                with open(origins_file, "r", encoding="utf-8") as f:
                    self.origins.update(json.load(f))
            except (OSError, ValueError):
                pass

    def frames(self, name):
        if name in self.cache:
            return self.cache[name]
        out = []
        if self.folder:
            d = os.path.join(self.folder, name)
            i = 0
            while True:
                p = os.path.join(d, f"{name}_{i}.png")
                if not os.path.exists(p):
                    break
                try:
                    out.append(pygame.image.load(p).convert_alpha())
                except pygame.error:
                    break
                i += 1
        self.cache[name] = out
        return out

    def add_origins(self, table):
        """Origins read from the user's data.win: {name: (w, h, ox, oy)} or {name: (ox, oy)}."""
        for k, v in table.items():
            self.origins[k] = [v[-2], v[-1]]
        self.tint_cache.clear()

    def has(self, name):
        return bool(self.frames(name))

    def origin(self, name, surf):
        o = self.origins.get(name, [0, 0])
        if o == "center":
            return surf.get_width() / 2, surf.get_height() / 2
        return o[0], o[1]

    def get(self, name, frame=0, color=None, scale=1):
        fr = self.frames(name)
        if not fr:
            return None
        frame = int(frame) % len(fr)
        key = (name, frame, color, scale)
        if key in self.tint_cache:
            return self.tint_cache[key]
        s = fr[frame]
        if scale != 1:
            s = pygame.transform.scale(s, (int(s.get_width() * scale), int(s.get_height() * scale)))
        if color is not None and tuple(color[:3]) != (255, 255, 255):
            s = s.copy()
            s.fill(tuple(color[:3]) + (255,), special_flags=pygame.BLEND_RGBA_MULT)
        self.tint_cache[key] = s
        return s

    def draw(self, dst, name, frame, x, y, color=None, scale=1, alpha=255):
        s = self.get(name, frame, color, scale)
        if s is None:
            return False
        ox, oy = self.origin(name, self.frames(name)[0])
        if alpha < 255:
            s = s.copy()
            s.set_alpha(alpha)
        dst.blit(s, (round(x - ox * scale), round(y - oy * scale)))
        return True
