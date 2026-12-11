"""Where the program lives, its settings file, and the game folders it uses."""

import json
import os
import sys


def bundled(sub):
    """Folder packed into a personal build (bundle/<sub>), or "" if there isn't one."""
    for base in (getattr(sys, "_MEIPASS", ""), app_dir()):
        p = os.path.join(base, "bundle", sub) if base else ""
        if p and os.path.isdir(p):
            return p
    return ""


def has_oggs(d):
    try:
        return any(f.lower().endswith(".ogg") for f in os.listdir(d))
    except OSError:
        return False


def find_mus_dir(game_dir):
    """The game's mus folder: next to chapter5_windows (DELTARUNE\\mus), inside it, or one level up."""
    up = os.path.dirname(os.path.abspath(game_dir))
    for d in (
        os.path.join(up, "mus"),
        os.path.join(game_dir, "mus"),
        os.path.join(os.path.dirname(up), "mus"),
        game_dir if os.path.basename(game_dir).lower() == "mus" else "",
    ):
        if d and os.path.isdir(d) and has_oggs(d):
            return d
    for d in (os.path.join(up, "mus"), os.path.join(game_dir, "mus")):
        if os.path.isdir(d):
            return d
    return ""


# The game's rhythm scripts ship with the program (rcs/gamecode), so nobody has to export them
GAME_CODE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gamecode")


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


DEFAULT_CONFIG = {
    "sprites_dir": "",
    "mus_dir": "",
    "output_dir": "",
    "font": "",
    "font_size": 16,
    "audio_offset_ms": 0,
    "decimals": 2,
    "notespeed": 150,
}


class Config(dict):
    def __init__(self):
        super().__init__(DEFAULT_CONFIG)
        self.path = os.path.join(app_dir(), "config.json")
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    self.update(json.load(f))
            except (OSError, ValueError):
                pass
        if not self["output_dir"]:
            self["output_dir"] = os.path.join(app_dir(), "output")
        self["code_dir"] = GAME_CODE
        # a build with bundle/ carries its own sprites: use them unless you've picked a folder
        for key, sub in (("sprites_dir", "sprites"), ("mus_dir", "mus")):
            b = bundled(sub)
            if b and (not self[key] or not os.path.isdir(self[key])):
                self[key] = b

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(dict(self), f, indent=2)
        except OSError:
            pass
