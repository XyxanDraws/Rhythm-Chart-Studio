"""Songs, saving, importing and exporting."""

import copy
import json
import os
import re
import shutil

import pygame

from . import config, events as evmod, formats, gml
from .audio import detect_bpm
from .chart import Chart
from .constants import INST_LABEL, WHO
from .sprites import Sprites
from .timing import TempoMap
from .util import fmt_num, is_hidden_song, slug


def is_layered(info, main):
    """True when the song's guitar track is only the guitar (TV Time's ch3_tvtime_guitar.ogg),
    so it has to play on top of the other track instead of replacing it. A song can set
    "layered" itself; otherwise a track2 named *_guitar.ogg is taken as guitar only."""
    if "layered" in info:
        return bool(info["layered"])
    name = os.path.basename((info.get("track2") or main or "").replace("\\", "/")).lower()
    return name.endswith("_guitar.ogg")


class ProjectMixin:
    # chart_sets[0] is Normal, [1] is Hard; each maps instrument -> Chart
    chart_sets = None
    diff = 0

    @property
    def charts(self):
        """The charts of the difficulty being edited."""
        return self.chart_sets[self.diff]

    @charts.setter
    def charts(self, v):
        self.chart_sets[self.diff] = v

    def any_dirty(self):
        return any(c.dirty for cs in (self.chart_sets or []) for c in cs.values())

    def hard_notes(self):
        return {k: c.notes for k, c in self.chart_sets[1].items()}

    def has_hard(self):
        return any(c.notes for c in self.chart_sets[1].values())

    def set_difficulty(self, d):
        """F3 / click: switch between the Normal and Hard charts."""
        if d == self.diff or not self.info:
            return
        if self.player.playing:
            self.toggle_play()
        self.drag = None
        self.diff = d
        for inst in (0, 1, 2):
            self.charts.setdefault(inst, Chart())
        if d == 1 and not self.has_hard() and any(c.notes for c in self.chart_sets[0].values()):
            if self.dialogs.yes_no(
                "Hard mode", "The Hard chart is empty.\n\nStart it from a copy of the Normal chart?"
            ):
                for inst, c in self.chart_sets[0].items():
                    h = self.chart_sets[1][inst]
                    h.push()
                    h.notes = copy.deepcopy(c.notes)
        self.say("Editing the HARD chart (F3: back to Normal)" if d else "Editing the Normal chart")
        self.update_caption()

    def reload_code(self):
        d = self.cfg["code_dir"]
        self.infos = {}
        self.song_ids_with_charts = []
        if d and os.path.exists(os.path.join(d, gml.SONGLOAD_FILE)):
            try:
                self.infos = gml.parse_song_infos(
                    os.path.join(d, gml.SONGLOAD_FILE),
                    os.path.join(d, gml.DRAW_FILE),
                    os.path.join(d, gml.TOOLS_FILE),
                )
            except Exception as e:
                self.say(f"Could not read song_load: {e}")
        try:
            self.game_ranks = gml.parse_rank_scores(os.path.join(d, gml.SONGLOAD_FILE)) if d else {}
        except Exception:
            self.game_ranks = {}
        if d and os.path.exists(os.path.join(d, gml.NOTECHART_FILE)):
            try:
                nc = gml.NoteChartFile(os.path.join(d, gml.NOTECHART_FILE))
                self.song_ids_with_charts = [
                    sid for sid in nc.song_ids() if any(nc.load_chart(sid, inst)[0] for inst in (0, 1, 2))
                ]
            except Exception as e:
                self.say(f"Could not read notechart: {e}")
        hidden = {sid for sid, inf in self.infos.items() if is_hidden_song(inf.get("name", ""))}
        # songs saved as projects
        for sid, (info, has_notes) in self.saved_custom_infos().items():
            self.infos.setdefault(sid, info)
            if has_notes and sid not in self.song_ids_with_charts:
                self.song_ids_with_charts.append(sid)
        self.menu_items = sorted(k for k in self.infos.keys() if k not in hidden)

    def saved_custom_infos(self):
        out = {}
        root = self.cfg["output_dir"]
        if not os.path.isdir(root):
            return out
        for name in os.listdir(root):
            p = os.path.join(root, name, "project.json")
            if os.path.exists(p):
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        d = json.load(f)
                    has = any(c.get("notes") for c in d.get("charts", {}).values())
                    out[int(d["song"]["id"])] = (d["song"], has)
                except (OSError, ValueError, KeyError):
                    pass
        return out

    def saved_projects(self):
        """[(folder, song info, {inst: notes})] for every chart saved in the output folder."""
        out = []
        root = self.cfg["output_dir"]
        if not os.path.isdir(root):
            return out
        for name in sorted(os.listdir(root)):
            p = os.path.join(root, name, "project.json")
            if not os.path.exists(p):
                continue
            try:
                with open(p, "r", encoding="utf-8") as f:
                    d = json.load(f)
                notes = {int(k): v.get("notes", []) for k, v in d.get("charts", {}).items()}
                out.append((os.path.join(root, name), d["song"], notes))
            except (OSError, ValueError, KeyError):
                pass
        return out

    def find_duplicate(self, name, charts=None, audio=None, source=None):
        """A saved chart this import looks like: same source file, same notes, same song
        file or the same name. Returns (song info, why) or None."""
        def same_notes(a, b):
            return all(
                [[round(x, 3) for x in n[:3]] for n in a.get(i, [])] == [[round(x, 3) for x in n[:3]] for n in b.get(i, [])]
                for i in (0, 1, 2)
            )

        key = (name or "").strip().lower()
        for _, song, notes in self.saved_projects():
            if source and song.get("imported_from") and os.path.normcase(song["imported_from"]) == os.path.normcase(source):
                return song, "it was imported from the same file"
            if charts is not None and any(notes.values()) and same_notes(notes, charts):
                return song, "it has exactly the same notes"
            if audio and song.get("audio_main") and os.path.normcase(song["audio_main"]) == os.path.normcase(audio):
                return song, "it uses the same song file"
            if key and song.get("name", "").strip().lower() == key:
                return song, "it has the same name"
        return None

    def ok_to_import(self, name, **kw):
        """Ask before importing something that's already in the song list."""
        dup = self.find_duplicate(name, **kw)
        if not dup:
            return True
        song, why = dup
        return self.dialogs.yes_no(
            "Already imported?",
            f"This looks like song {int(song['id']):02d} - {song.get('name', '')}: {why}.\n\n"
            "Import it anyway as another song?",
        )

    def delete_song(self, sid):
        """Song menu Delete: delete the song's saved chart for good (after asking).
        A new or imported song leaves the list; a game song goes back to the game's chart."""
        info = self.infos.get(sid)
        if not info:
            return
        folder = os.path.join(self.cfg["output_dir"], f"{sid:02d}_{slug(info['name'])}")
        if not os.path.exists(os.path.join(folder, "project.json")):
            self.say(f"'{info['name']}' has no saved chart to delete.")
            return
        custom = bool(info.get("new"))
        what = (
            "It will be removed from the song list."
            if custom
            else "Your edits are removed and it goes back to the game's own chart."
        )
        if not self.dialogs.yes_no(
            "Delete chart",
            f"Delete {sid:02d} - {info['name']}?\n\n{what}\n\nThis can't be undone.",
        ):
            return
        try:
            shutil.rmtree(folder)
        except OSError as e:
            self.dialogs.info("Delete chart", f"Couldn't delete it: {e}")
            return
        self.reload_code()
        self.menu_sel = min(self.menu_sel, len(self.menu_items) + 2)
        self.say(f"Deleted {info['name']}.")

    def is_bundled(self):
        return bool(config.bundled("sprites")) and self.cfg["sprites_dir"] == config.bundled("sprites")

    def pick_game_folder(self, first=False):
        """Ask for chapter5_windows (data.win) and find the game's mus folder."""
        c = self.cfg
        while True:
            p = self.dialogs.folder(
                "Your DELTARUNE chapter5_windows folder (the one with data.win)",
                c.get("game_dir", "") or os.path.expanduser("~"),
            )
            if not p:
                return False
            # also accept the DELTARUNE folder or its mus folder
            found = next(
                (
                    d
                    for d in (
                        p,
                        os.path.join(p, "chapter5_windows"),
                        os.path.join(os.path.dirname(p), "chapter5_windows"),
                    )
                    if os.path.exists(os.path.join(d, "data.win"))
                ),
                "",
            )
            if found:
                p = found
                break
            if not self.dialogs.yes_no(
                "Game folder", f"There's no data.win in\n{p}\n\nPick a different folder?"
            ):
                return False
        c["game_dir"] = p
        c["data_win"] = os.path.join(p, "data.win")
        mus = config.find_mus_dir(p)
        while not mus:
            m = self.dialogs.folder(
                "Couldn't find the game's mus folder. Pick it (DELTARUNE\\mus, full of .ogg files)",
                os.path.dirname(p),
            )
            if not m:
                break
            mus = m if config.has_oggs(m) else config.find_mus_dir(m)
            if not mus and not self.dialogs.yes_no(
                "mus folder", f"No .ogg files in\n{m}\n\nPick a different folder?"
            ):
                break
        if mus:
            c["mus_dir"] = mus
        c["last_import_dir"] = c.get("last_import_dir") or p
        c.save()
        self.load_datawin_origins()
        self.reload_code()
        self.load_sfx()
        self.say("Game folder set: " + p + ("  |  mus: " + mus if mus else "  |  no mus folder"))
        return True

    def setup_folders(self):
        c = self.cfg
        if self.is_bundled():
            self.pick_game_folder()
            p = self.dialogs.folder(
                "Output folder for saves and exports (cancel keeps current)", c["output_dir"]
            )
            if p:
                c["output_dir"] = p
                c.save()
            return
        # no bundle/: the sprites come from your own export
        self.pick_game_folder()
        p = self.dialogs.folder(
            "Exported Sprites folder (UndertaleModTool, cancel to skip)", c["sprites_dir"]
        )
        if p:
            c["sprites_dir"] = p
        p = self.dialogs.folder("Output folder for saves and exports (cancel keeps current)", c["output_dir"])
        if p:
            c["output_dir"] = p
        c.save()
        self.sprites = Sprites(c["sprites_dir"], os.path.join(config.app_dir(), "sprite_origins.json"))
        self.load_datawin_origins()
        self.set_window_icon()
        self.reload_code()
        self.say("Folders updated.")

    def song_dir(self):
        return os.path.join(self.cfg["output_dir"], f"{self.info['id']:02d}_{slug(self.info['name'])}")

    def load_from_code(self, sid):
        charts = {}
        path = os.path.join(self.cfg["code_dir"], gml.NOTECHART_FILE)
        nc = gml.NoteChartFile(path) if os.path.exists(path) else None
        for inst in (0, 1, 2):
            if nc:
                notes, sections, rng = nc.load_chart(sid, inst)
                charts[inst] = Chart(notes, sections, rng)
            else:
                charts[inst] = Chart()
        return charts

    def find_audio(self, name, extra_dirs=()):
        """Find a track by its game name (may be a relative path like CUSTOM_SONGS\\x.ogg)."""
        if not name:
            return ""
        rel = name.replace("\\", os.sep).replace("/", os.sep)
        dirs = list(extra_dirs) + [
            self.cfg["mus_dir"],
            os.path.dirname(self.cfg["mus_dir"] or ""),
        ]
        for d in dirs:
            if not d:
                continue
            for cand in (os.path.join(d, rel), os.path.join(d, os.path.basename(rel))):
                if os.path.exists(cand):
                    return cand
        return ""

    def open_song(self, sid, info=None, charts=None, hard=None):
        self.player.stop()
        self.reset_editor_state()
        self.info = copy.deepcopy(info or self.infos[sid])
        proj = os.path.join(self.song_dir(), "project.json")
        loaded = False
        if charts is not None:
            self.charts = {k: Chart(copy.deepcopy(v)) for k, v in charts.items()}
            for c in self.charts.values():
                c.dirty = True
            self.chart_sets[1] = {k: Chart(copy.deepcopy(v)) for k, v in (hard or {}).items()}
            for c in self.chart_sets[1].values():
                c.dirty = True
        elif os.path.exists(proj):
            try:
                with open(proj, "r", encoding="utf-8") as f:
                    d = json.load(f)
                self.info.update(d.get("song", {}))
                self.charts = {int(k): Chart.from_json(v) for k, v in d["charts"].items()}
                self.chart_sets[1] = {int(k): Chart.from_json(v) for k, v in d.get("charts_hard", {}).items()}
                loaded = True
            except (OSError, ValueError, KeyError) as e:
                self.say(f"Save file unreadable ({e}), loading from code.")
        # old saves had no censored lyrics
        code_nc = os.path.join(self.cfg["code_dir"], gml.NOTECHART_FILE)
        if loaded and self.info.get("lyrics") and os.path.exists(code_nc):
            try:
                code_l = {
                    (round(x[0], 2), x[1]): x[2] for x in gml.NoteChartFile(code_nc).get_lyrics(sid) if x[2]
                }
                for item in self.info["lyrics"]:
                    while len(item) < 3:
                        item.append("")
                    if not item[2]:
                        item[2] = code_l.get((round(item[0], 2), item[1]), "")
            except Exception:
                pass
        ev_path = os.path.join(self.cfg["code_dir"], evmod.EVENTS_FILE)
        if "events" not in self.info and os.path.exists(ev_path) and sid in self.infos:
            try:
                self.info["events"] = evmod.read_events(ev_path, sid, self.infos[sid])
            except Exception as e:
                self.say(f"Couldn't read events: {e}")
        elif "events" in self.info and os.path.exists(ev_path) and sid in self.infos:
            # old saves: mark events that don't run in chapter 5
            try:
                off = {e["src"]: e["off"] for e in evmod.read_events(ev_path, sid, self.infos[sid])}
                for e in self.info["events"]:
                    if e.get("src") in off:
                        e["off"] = off[e["src"]]
            except Exception:
                pass
        self.info.setdefault("events", [])
        if not loaded and charts is None:
            self.charts = self.load_from_code(sid)
            path = os.path.join(self.cfg["code_dir"], gml.NOTECHART_FILE)
            if not self.info.get("lyrics") and os.path.exists(path):
                try:
                    self.info["lyrics"] = gml.NoteChartFile(path).get_lyrics(sid)
                except Exception:
                    pass
        for cs in self.chart_sets:
            for inst in (0, 1, 2):
                cs.setdefault(inst, Chart())
        self.rebuild_tempo()

        dirs = self.info.get("audio_guess_dirs", [])
        main = self.info.get("audio_main") or self.find_audio(self.info.get("track2"), dirs)
        alt = self.info.get("audio_alt") or self.find_audio(self.info.get("track1"), dirs)
        if not main or not os.path.exists(main):
            main = self.dialogs.open_file(
                f"Audio for '{self.info['name']}' ({self.info.get('track2', '')})",
                [("Audio", "*.ogg *.wav *.mp3 *.flac"), ("All", "*.*")],
                self.cfg["mus_dir"],
            )
            alt = ""
        if not main:
            self.say("No audio picked.")
            return False
        try:
            self.player.load(main, alt if alt and os.path.exists(alt) else None)
            self.player.layered = is_layered(self.info, main)
        except pygame.error as e:
            self.say(f"Audio failed to load: {e}")
            return False
        self.info["audio_main"] = main
        if alt:
            self.info["audio_alt"] = alt
        if not self.info.get("track_length"):
            self.info["track_length"] = round(self.player.length, 3)
        self.state = "editor"
        self.notespeed = self.song_notespeed()  # the lanes scroll like the game until you zoom
        total = sum(len(c.notes) for c in self.charts.values())
        if total == 0:
            self.say("Ready! Click inside a lane to add notes while paused, SPACE plays. F1 = help")
        else:
            self.say(
                (
                    "Imported mod chart."
                    if charts is not None
                    else "Loaded your save."
                    if loaded
                    else "Loaded chart from the game code."
                )
                + f" {len(self.chart.notes)} notes."
            )
        self.update_caption()
        return True

    def rebuild_tempo(self):
        i = self.info
        self.tempo = TempoMap(
            i["bpm"], i["signature"], i.get("bpm_changes"), i.get("ts_changes"), i.get("track_length") or 0
        )

    @property
    def track_length(self):
        return max(self.info.get("track_length") or 0, self.player.length) if self.info else 0

    def update_caption(self):
        if self.info:
            dirty = self.any_dirty() or self.info_dirty
            pygame.display.set_caption(
                f"Rhythm Chart Studio - {self.info['id']:02d} {self.info['name']} - "
                f"{INST_LABEL[self.instrument]}{' [HARD]' if self.diff else ''}{' *' if dirty else ''}"
            )
        else:
            pygame.display.set_caption("Rhythm Chart Studio")

    def import_new_song(self):
        """New chart wizard: pick a song, name it, confirm the detected BPM. That's it."""
        d = self.dialogs
        d.info(
            "New chart - step 1 of 3",
            "Pick your song's audio file.\n\n"
            ".ogg works everywhere (the mods need .ogg). .mp3 and .wav also work for charting.",
        )
        main = d.open_file(
            "Step 1: your song",
            [("Audio", "*.ogg *.mp3 *.wav *.flac"), ("All", "*.*")],
            self.cfg.get("last_import_dir") or self.cfg["mus_dir"],
        )
        if not main:
            return
        self.cfg["last_import_dir"] = os.path.dirname(main)
        if not self.ok_to_import(None, audio=main):
            return
        name = d.ask_string(
            "New chart - step 2 of 3",
            "What's the song called?",
            os.path.splitext(os.path.basename(main))[0].replace("_", " "),
        )
        if not name:
            return
        self.say("Listening for the beat...")
        self.draw()
        self.present()
        bpm, first = 120.0, 0.0
        try:
            from .audio import Track

            bpm, first = detect_bpm(Track(main))
        except Exception:
            pass
        msg = (
            f"I hear about {fmt_num(bpm)} BPM, first beat at {first:.2f}s.\n\n"
            f"Yes = use {fmt_num(bpm)}\nNo = type the BPM yourself\n\n"
            f"(If notes feel twice too fast or slow later, the real BPM is {fmt_num(bpm * 2)} "
            f"or {fmt_num(bpm / 2)}.)"
        )
        if not d.yes_no("New chart - step 3 of 3", msg):
            typed = d.ask_float("New chart - step 3 of 3", "Song BPM (beats per minute):", bpm)
            if not typed:
                return
            bpm, first = float(typed), 0.0
        sid = max(list(self.infos.keys()) + [15]) + 1
        ts = [[round(first, 4), 4.0]] if first > 0.02 else []
        info = {
            "id": sid,
            "name": name,
            "bpm": bpm,
            "signature": 4.0,
            "track_length": 0.0,
            "track1": os.path.basename(main),
            "track2": os.path.basename(main),
            "notespeed": 120.0,
            "bpm_changes": [],
            "ts_changes": ts,
            "savestring": "_" + slug(name),
            "audio_main": main,
            "audio_alt": "",
            "new": True,
            "lyrics": [],
            "events": [],
        }
        if self.open_song(sid, info):
            self.info_dirty = True
            self.save_project()
            self.reload_code()
            self.show_help = True

    def import_mod_folder(self, folder=None, into_current=False):
        """Pick a folder; find Enhanced Rhythm Songs files (music_timing_customsongN...) or a .neo + .ogg."""
        if not folder:
            folder = self.dialogs.folder(
                "Folder with music_timing_customsong files, or a .neo and its .ogg",
                self.cfg.get("last_import_dir", "") or self.cfg.get("game_dir", ""),
            )
        if not folder:
            return
        self.cfg["last_import_dir"] = folder
        self.cfg.save()
        try:
            found = formats.scan_folder(folder)
        except OSError as e:
            self.dialogs.info("Import", f"Couldn't read that folder: {e}")
            return
        if not found:
            msg = (
                "Nothing to import in this folder.\n\nExpected music_timing_customsongN.txt files "
                "(Enhanced Rhythm Songs) or a .neo file with its .ogg (Lightner's Live NEO)."
            )
            self.say("Nothing to import in that folder.")
            self.dialogs.info("Import", msg)
            return
        pick = found[0]
        if len(found) > 1:
            names = [
                f"{i + 1}: "
                + (
                    f"Enhanced Rhythm Songs, customsong{c['slot']}"
                    if c["kind"] == "ers"
                    else f"Lightner's Live, {os.path.basename(c['path'])}"
                )
                for i, c in enumerate(found)
            ]
            i = self.dialogs.ask_int("Import", "Which one?\n\n" + "\n".join(names), 1)
            if not i or not 1 <= i <= len(found):
                return
            pick = found[i - 1]
        self.import_mod_chart(pick["path"], into_current, oggs=pick["oggs"])

    def import_mod_chart(self, path=None, into_current=False, oggs=None):
        """Load a Lightner's Live .neo or Enhanced Rhythm Songs music_timing_customsong file."""
        if not path:
            path = self.dialogs.open_file(
                "Mod chart (.neo or music_timing_customsong*.txt)",
                [("Mod charts", "*.neo *.txt"), ("All", "*.*")],
                self.cfg["output_dir"],
            )
        if not path:
            return
        if oggs is None:
            oggs = formats.nearby_oggs(os.path.dirname(os.path.abspath(path)))
        try:
            if path.lower().endswith(".neo"):
                data = formats.read_neo(path)
            else:
                data = formats.read_ers(path)
        except (OSError, ValueError) as e:
            self.say(f"Import failed: {e}")
            try:
                self.dialogs.info("Import failed", str(e))
            except Exception:
                pass
            return
        song, charts, hard = data["song"], data["charts"], data.get("hard") or {}
        source = os.path.abspath(path)
        if not into_current and not self.ok_to_import(song.get("name"), charts=charts, source=source):
            self.say("Import cancelled.")
            return
        song["imported_from"] = source
        # both mods need the .ogg
        ogg = self.find_audio(song.get("track2"), song.get("audio_guess_dirs", []))
        if not ogg or not ogg.lower().endswith(".ogg"):
            ogg = self.pick_ogg(oggs, song.get("track2"))
        if not ogg or not ogg.lower().endswith(".ogg"):
            want = os.path.basename((song.get("track2") or "").replace("\\", "/")) or "the song's .ogg"
            self.say(f"Pick {want}")
            ogg = self.dialogs.open_file(
                f"Find {want}", [("Ogg Vorbis", "*.ogg"), ("All", "*.*")], os.path.dirname(path)
            )
            if not ogg:
                self.say("Import cancelled: no .ogg picked.")
                return
        song["audio_main"] = ogg
        alt = self.find_audio(song.get("track1"), song.get("audio_guess_dirs", [])) or self.pick_ogg(
            oggs, song.get("track1"), exact=True
        )
        if alt and alt.lower().endswith(".ogg") and alt != ogg:
            song["audio_alt"] = alt
        if into_current and self.info:
            for d, src in ((0, charts), (1, hard)):
                if d == 1 and not any(hard.values()):
                    continue
                for inst in (0, 1, 2):
                    c = self.chart_sets[d].setdefault(inst, Chart())
                    c.push()
                    c.notes = src.get(inst, [])
            keep = {
                k: v
                for k, v in song.items()
                if k not in ("name", "track1", "track2", "audio_guess_dirs", "audio_main", "audio_alt")
            }
            self.info.update(keep)
            self.info_dirty = True
            self.rebuild_tempo()
            self.say(f"Imported {os.path.basename(path)} into this song.")
            self.update_caption()
            return
        free = max(list(self.infos.keys()) + [15]) + 1
        sid = self.dialogs.ask_int(
            "Imported song", f"Song number for '{song['name']}' (any number not used yet):", free
        )
        if sid is None:
            return
        song.update({"id": sid, "new": sid not in self.infos, "savestring": "_" + slug(song["name"])})
        if self.open_song(sid, song, charts, hard):
            self.info_dirty = True
            self.save_project()
            self.reload_code()

    def tidy_charts(self):
        """Fix small mistakes before saving/exporting. Returns a list of what was fixed."""
        fixes = []
        L = self.track_length or 1e9
        for d, inst, ch in [(d, i, c) for d, cs in enumerate(self.chart_sets) for i, c in cs.items()]:
            seen, out, dup, bad_hold, late = set(), [], 0, 0, 0
            for n in sorted(ch.notes, key=lambda n: n[0]):
                key = (round(n[0], 2), n[1])
                if key in seen:
                    dup += 1
                    continue
                seen.add(key)
                if n[2] and n[2] <= n[0]:
                    n[2] = 0.0
                    bad_hold += 1
                if n[0] > L + 0.5:
                    late += 1
                out.append(n)
            ch.notes = out
            who = WHO[inst] + (" (Hard)" if d else "")
            if dup:
                fixes.append(f"{who}: removed {dup} doubled note(s)")
            if bad_hold:
                fixes.append(f"{who}: fixed {bad_hold} hold(s) that ended before they started")
            if late:
                fixes.append(f"{who}: {late} note(s) are after the song ends")
        return fixes

    def quick_save(self):
        fixes = self.tidy_charts()
        self.save_project()
        self.say("Saved." + (" " + "; ".join(fixes) if fixes else ""))

    def export_everything(self):
        """Ctrl+E: save, then export every format, and tell the user where everything went."""
        fixes = self.tidy_charts()
        self.save_project()
        done, problems = [], []
        try:
            if not isinstance(self.info.get("ers_slot"), int):
                self.info["ers_slot"] = 1
            self.export_ers()
            done.append(
                f"Enhanced Rhythm Songs: {os.path.join(self.cfg['output_dir'], 'EnhancedRhythmSongs')}"
                f" (customsong{self.info['ers_slot']} + mus)"
            )
        except Exception as e:
            problems.append(f"Enhanced Rhythm Songs: {e}")
        try:
            self.export_neo()
            done.append(
                f"Lightner's Live NEO: {os.path.join(self.cfg['output_dir'], 'LightnersLiveNEO')} (song folder + mus)"
            )
        except Exception as e:
            problems.append(f"Lightner's Live NEO: {e}")
        if self.has_hard():
            done.append("Hard mode charts included (_hard files)")
        if not str(self.info.get("audio_main", "")).lower().endswith(".ogg"):
            problems.append("Your song isn't an .ogg: the mods need .ogg, convert it before using it there")
        msg = "Exported:\n\n" + "\n".join("- " + x for x in done)
        if fixes:
            msg += "\n\nFixed automatically:\n" + "\n".join("- " + x for x in fixes)
        if problems:
            msg += "\n\nCheck:\n" + "\n".join("- " + x for x in problems)
        self.save_project()
        self.say("Exported everything.")
        self.dialogs.info("Export", msg)

    @staticmethod
    def pick_ogg(oggs, wanted, exact=False):
        """Choose the right .ogg from the ones found in the import folder."""
        if not oggs:
            return ""
        want = os.path.basename((wanted or "").replace("\\", "/")).lower()
        for o in oggs:
            if os.path.basename(o).lower() == want:
                return o
        if exact:
            return ""
        if len(oggs) == 1:
            return oggs[0]
        stem = os.path.splitext(want)[0]
        for o in oggs:
            if stem and stem in os.path.basename(o).lower():
                return o
        return oggs[0]

    def export_ers(self):
        n = self.info.get("ers_slot")
        if not isinstance(n, int):
            n = self.dialogs.ask_int(
                "Enhanced Rhythm Songs", "Custom song slot number (music_timing_customsongN):", 1
            )
            if n is None:
                return
            self.info["ers_slot"] = n
            self.info_dirty = True
        # EnhancedRhythmSongs/customsongN/*.txt + EnhancedRhythmSongs/mus/CUSTOM_SONGS/song.ogg
        root = os.path.join(self.cfg["output_dir"], "EnhancedRhythmSongs")
        folder = os.path.join(root, f"customsong{n}")
        audio = self.info.get("audio_main", "")
        song = dict(self.info)
        warn = ""
        if audio.lower().endswith(".ogg") and os.path.exists(audio):
            name = os.path.basename(audio)
            dst = os.path.join(root, "mus", "CUSTOM_SONGS", name)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.abspath(audio) != os.path.abspath(dst):
                shutil.copy2(audio, dst)
            if not song.get("ers_info_raw"):
                song["ers_track1"] = song["ers_track2"] = "CUSTOM_SONGS\\" + name
        else:
            warn = "  WARNING: song audio is not an .ogg, convert it before using it in the mod."
        # ERS events use sprite ids instead of names
        rev = {v: k for k, v in evmod.SPRITE_ID_GUESS.items()}
        song["events"] = [dict(e, value=str(rev.get(str(e["value"]), e["value"]))) for e in self.all_events()]
        paths = formats.write_ers(
            folder, n, song, {k: c.notes for k, c in self.chart_sets[0].items()}, self.hard_notes()
        )
        self.say(f"Wrote {len(paths)} Enhanced Rhythm Songs files to {folder}{warn}")

    def export_neo(self):
        # LightnersLiveNEO/<Song>/<Song>.neo (+ _hard.neo) + LightnersLiveNEO/mus/song.ogg
        fname = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", self.info["name"]).strip().rstrip(".") or slug(
            self.info["name"]
        )
        root = os.path.join(self.cfg["output_dir"], "LightnersLiveNEO")
        folder = os.path.join(root, fname)
        mus = os.path.join(root, "mus")
        song = dict(self.info)
        audio = song.get("audio_main", "")
        warn = ""
        os.makedirs(folder, exist_ok=True)
        if audio.lower().endswith(".ogg") and os.path.exists(audio):
            os.makedirs(mus, exist_ok=True)
            dst = os.path.join(mus, os.path.basename(audio))
            if os.path.abspath(audio) != os.path.abspath(dst):
                shutil.copy2(audio, dst)
            song["neo_track2"] = os.path.basename(audio)
            alt = song.get("audio_alt", "")
            if alt.lower().endswith(".ogg") and os.path.exists(alt):
                adst = os.path.join(mus, os.path.basename(alt))
                if os.path.abspath(alt) != os.path.abspath(adst):
                    shutil.copy2(alt, adst)
                song["neo_track1"] = os.path.basename(alt)
            else:
                song["neo_track1"] = os.path.basename(audio)
        else:
            warn = "  WARNING: song audio is not an .ogg, convert it before using it in the mod."
        song["events"] = self.all_events()
        p = formats.write_neo(
            os.path.join(folder, fname + ".neo"), song, {k: c.notes for k, c in self.chart_sets[0].items()}
        )
        hp = os.path.join(folder, fname + "_hard.neo")
        if self.has_hard():
            formats.write_neo(hp, song, self.hard_notes())
        elif os.path.exists(hp):
            os.remove(hp)
        self.say(f"Wrote {p}{' + _hard.neo' if self.has_hard() else ''} (+ mus/ .ogg){warn}")

    def save_project(self, path=None):
        d = self.song_dir()
        os.makedirs(d, exist_ok=True)
        data = {
            "version": 1,
            "song": self.info,
            "charts": {str(k): v.to_json() for k, v in self.chart_sets[0].items()},
            "charts_hard": {str(k): v.to_json() for k, v in self.chart_sets[1].items()},
        }
        p = path or os.path.join(d, "project.json")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        if path is None:
            for cs in self.chart_sets:
                for c in cs.values():
                    c.dirty = False
            self.update_caption()

    def autosave_path(self):
        return os.path.join(
            self.cfg["output_dir"], "autosave", f"{self.info['id']:02d}_{slug(self.info['name'])}.json"
        )

    def load_project_file(self, p):
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
        self.info.update({k: v for k, v in d.get("song", {}).items() if k not in ("audio_main", "audio_alt")})
        self.chart_sets[0] = {int(k): Chart.from_json(v) for k, v in d["charts"].items()}
        self.chart_sets[1] = {int(k): Chart.from_json(v) for k, v in d.get("charts_hard", {}).items()}
        for cs in self.chart_sets:
            for inst in (0, 1, 2):
                cs.setdefault(inst, Chart())
        self.rebuild_tempo()

    def handle_load_choice(self, k):
        try:
            if k in (pygame.K_z, pygame.K_1):
                p = os.path.join(self.song_dir(), "project.json")
                if os.path.exists(p):
                    self.load_project_file(p)
                    self.savecon = -2
                else:
                    self.say("No manual save yet.")
                    self.savecon = 0
            elif k == pygame.K_2:
                p = self.autosave_path()
                if os.path.exists(p):
                    self.load_project_file(p)
                    self.savecon = -2
                else:
                    self.say("No auto-save yet.")
                    self.savecon = 0
            elif k == pygame.K_3:
                self.charts = self.load_from_code(self.info["id"])
                self.savecon = -2
            elif k == pygame.K_5:
                p = self.dialogs.open_file(
                    "Load chart", [("Charts", "*.json *.txt *.neo"), ("All", "*.*")], self.song_dir()
                )
                self.savecon = 0
                if p.lower().endswith(".neo") or formats.ers_slot_from_path(p) is not None:
                    self.import_mod_chart(p, into_current=True)
                    self.savecon = -2 if p else 0
                elif p.lower().endswith(".json"):
                    self.load_project_file(p)
                    self.savecon = -2
                elif p:
                    if p.lower().endswith("_info.txt"):
                        bpm, ts = gml.read_ingame_info(p)
                        self.info["bpm_changes"], self.info["ts_changes"] = bpm, ts
                        self.info_dirty = True
                        self.rebuild_tempo()
                    else:
                        self.chart.push()
                        self.chart.notes = gml.read_ingame_chart(p)
                        self.chart.sort()
                    self.savecon = -2
            elif k == pygame.K_6:
                self.savecon = 0
                self.import_mod_folder(into_current=True)
            elif k in (pygame.K_x, pygame.K_4, pygame.K_ESCAPE):
                self.savecon = 0
        except (OSError, ValueError, KeyError) as e:
            self.say(f"Load failed: {e}")
            self.savecon = 0
        self.update_caption()

    def leave_editor(self):
        dirty = self.any_dirty()
        if dirty and not self.dialogs.yes_no(
            "Unsaved changes",
            "You have unsaved changes. Leave without saving?\n(Choose No, then press U and Z to save.)",
        ):
            return
        self.player.stop()
        self.state = "menu"
        self.update_caption()
