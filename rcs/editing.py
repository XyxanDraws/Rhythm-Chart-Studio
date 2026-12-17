"""Placing, moving and erasing notes in the lanes."""

import copy
import time

import pygame

from .constants import BOTTOM_Y, DUP, GAME_W, LANE_X, TL_Y, WHO
from .timing import round_to_beat


class EditingMixin:
    def note_x(self, typ, inst=None):
        inst = self.instrument if inst is None else inst
        cx = LANE_X[inst]
        if inst == 2:
            return cx - 30 + typ * 30
        if inst == 1 and typ == 2:
            return cx
        return cx - 20 + typ * 40

    def lane_at(self, mx, my=None):
        """Lane under the mouse. Editing only happens inside a lane's box."""
        for inst, cx in LANE_X.items():
            if abs(mx - cx) <= 40 and (my is None or BOTTOM_Y - 200 <= my <= BOTTOM_Y + 50):
                return inst
        return None

    def guard_play(self):
        """Edits are paused-only, so nothing changes by accident mid-song. True = blocked."""
        if self.player.playing:
            self.say("Pause first (Space) to edit.")
            return True
        return False

    def t_to_y(self, t):
        return BOTTOM_Y - (t - self.trackpos) * self.notespeed

    def y_to_t(self, y):
        return self.trackpos + (BOTTOM_Y - y) / self.notespeed

    def snap_div(self):
        keys = pygame.key.get_pressed()
        prec = 3 if keys[pygame.K_LALT] else 4
        if keys[pygame.K_RALT]:
            prec *= 2
        return prec

    def mouse_side(self, mx, inst=None):
        inst = self.instrument if inst is None else inst
        rel = mx - LANE_X[inst]
        keys = pygame.key.get_pressed()
        if inst == 2:
            return 2 if rel > 15 else 1 if rel > -15 else 0
        if inst == 1 and (keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]):
            return 2
        return 0 if rel < 0 else 1

    def note_at(self, mx, my, inst=None):
        inst = self.instrument if inst is None else inst
        best, bd = -1, 1e9
        for i, n in enumerate(self.charts[inst].notes):
            y = self.t_to_y(n[0])
            if abs(y - my) > 6:
                continue
            x = self.note_x(n[1], inst)
            half = 45 if (inst == 1 and n[1] == 2) else (16 if inst == 2 else 17)
            if abs(x - mx) <= half and abs(y - my) < bd:
                best, bd = i, abs(y - my)
        return best

    def insert_note(self, t, typ, end=0.0, anim=0, record=True):
        ch = self.chart
        if record:
            ch.push()
        for n in ch.notes:
            if abs(n[0] - t) < DUP and n[1] == typ:
                return
            if self.instrument == 2 and abs(n[0] - t) < DUP and n[1] != typ:
                n[1] = typ  # vocals: one note per time
                return
        ch.notes.append([round(t, 6), typ, round(end, 6) if end > t else 0.0, anim])
        ch.sort()

    def push_tl(self):
        """Snapshot lyrics + events before a timeline edit (Ctrl+Z goes back)."""
        self.tl_undo.append((time.time(), copy.deepcopy(self.lyrics), copy.deepcopy(self.events)))
        if len(self.tl_undo) > 200:
            self.tl_undo.pop(0)

    def undo(self, redo=False):
        ch = self.chart
        if not redo and self.tl_undo and (not ch.undo or self.tl_undo[-1][0] > getattr(ch, "last_push", 0)):
            _, lyr, ev = self.tl_undo.pop()
            self.info["lyrics"], self.info["events"] = lyr, ev
            self.info["lyrics_dirty"] = self.info["events_dirty"] = True
            self.say("Undid lyric/event change.")
            return
        a, b = (ch.redo, ch.undo) if redo else (ch.undo, ch.redo)
        if not a:
            self.say("No actions left to " + ("redo." if redo else "undo."))
            return
        b.append(copy.deepcopy(ch.notes))
        ch.notes = a.pop()
        ch.dirty = True
        self.say("Redid." if redo else "Undid.")

    def clip_range(self, use_sel, length=None):
        bpm = self.tempo.bpm_at(self.trackpos)
        if use_sel:
            a = round_to_beat(min(self.sel_a, self.sel_b), bpm, 2)
            b = round_to_beat(max(self.sel_a, self.sel_b), bpm, 2)
            return a, b
        meter = self.tempo.meter_at(self.trackpos)
        a = round_to_beat(self.trackpos, bpm, 2) - meter * 0.05
        return a, a + (length or meter)

    def copy_notes(self, length=None, use_sel=False):
        a, b = self.clip_range(use_sel, length)
        self.clip = [
            [n[0] - a, n[1], (n[2] - a) if n[2] > 0 else 0.0, n[3]] for n in self.chart.notes if a <= n[0] < b
        ]
        bpm = self.tempo.bpm_at(self.trackpos)
        if self.clip:
            self.say(f"copied {len(self.clip)} notes to clipboard ({round((b - a) / (60 / bpm))} beats)")
        else:
            self.say("nothing to copy.")

    def clear_range(self, use_sel, length=None):
        a, b = self.clip_range(use_sel, length)
        ch = self.chart
        ch.push()
        before = len(ch.notes)
        ch.notes = [n for n in ch.notes if not (a <= n[0] < b)]
        self.say(f"Deleted {before - len(ch.notes)} notes")

    def paste(self):
        if not self.clip:
            self.say("Nothing to paste.")
            return
        keys = pygame.key.get_pressed()
        start = round_to_beat(
            self.trackpos, self.tempo.bpm_at(self.trackpos), 4 if keys[pygame.K_LSHIFT] else 2
        )
        ch = self.chart
        ch.push()
        for t, typ, end, anim in self.clip:
            nt = t + start
            if not any(abs(n[0] - nt) < DUP and n[1] == typ for n in ch.notes):
                ch.notes.append([round(nt, 6), typ, round(end + start, 6) if end > 0 else 0.0, anim])
        ch.sort()
        self.say(f"Pasted {len(self.clip)} notes.")

    def set_tempo_change(self, kind, t, value):
        """kind 'ts' or 'bpm'. value None removes the change at t."""
        i = self.info
        key = "ts_changes" if kind == "ts" else "bpm_changes"
        base = "signature" if kind == "ts" else "bpm"
        lst = [x for x in i.get(key, []) if abs(x[0] - t) > 1e-4]
        if value is not None:
            if t <= 1e-4:
                i[base] = value
            else:
                prev = self.tempo.sig_at(t - 1e-3) if kind == "ts" else self.tempo.bpm_at(t - 1e-3)
                if prev != value:
                    lst.append([round(t, 4), value])
        i[key] = sorted(lst)
        self.info_dirty = True
        self.rebuild_tempo()

    def seek(self, t):
        t = max(0.0, min(self.track_length, t))
        self.player.seek(t)
        self.trackpos = t

    def toggle_play(self):
        if not self.player.playing and self.drag:
            # finish a Shift+drag in progress
            if self.drag.get("mode") == 2:
                self.mouse_up(self.mouse_pos(), 1)
            self.drag = None
        if self.player.playing:
            self.player.pause()
            self.last_pause = self.player.position()
            if self.rem_mode and self.rem_pos >= 0:
                self.seek(self.rem_pos)
        else:
            self.player.play(self.count_in_start(self.trackpos))

    def count_in_start(self, t):
        """Playing from the very start counts in for one bar (negative time, max 3 s) first."""
        if t > 0.001:
            return t
        return -min(3.0, 60.0 / self.tempo.bpm_at(0) * 4)

    def auto_high(self, clear=False):
        """Flag right-lane Kris notes for spr_kris_guitar_high_hold the way Raise Up Your Bat tends to:
        a hold that starts a phrase (2+ beats of rest before it), or a very long hold (6+ beats).
        The game ignores the flag on left notes. Ctrl+click still flips single notes."""
        if self.instrument != 0:
            self.say("High notes are a Kris thing: switch to Kris's chart (2) first")
            return
        if self.guard_play():
            return
        ch = self.chart
        ch.push()
        if clear:
            k = sum(1 for n in ch.notes if n[3])
            for n in ch.notes:
                n[3] = 0
            self.say(f"Cleared {k} high notes")
            return
        added, prev = 0, None
        for n in ch.notes:
            beat = 60.0 / self.tempo.bpm_at(n[0])
            gap = (n[0] - prev) / beat if prev is not None else 99
            length = (n[2] - n[0]) / beat if n[2] > n[0] else 0
            if not n[3] and n[1] == 1 and (length >= 6 or (gap >= 2 and length >= 1)):
                n[3] = 1
                added += 1
            prev = n[0]
        self.say(f"Auto high: flagged {added} notes (Ctrl+Z undoes, Ctrl+click fixes single notes)")

    def offset(self):
        return self.cfg.get("audio_offset_ms", 0) / 1000.0

    def change_speed(self, d):
        speeds = [0.25, 0.5, 0.75, 1.0]
        i = min(range(len(speeds)), key=lambda j: abs(speeds[j] - self.player.speed))
        i = max(0, min(len(speeds) - 1, i + d))
        self.player.set_speed(speeds[i])
        self.say(f"Playback speed {int(speeds[i] * 100)}%")

    def switch_instrument(self, inst):
        if inst == self.instrument:
            return
        self.instrument = inst
        self.drag = None

    def commit_typing(self):
        s = self.typestring
        t = self.typetime
        if self.typecon in (3, 4):
            from .panel import lyric_problem

            problem = lyric_problem(s)
            if problem:
                self.say(problem)  # keep typing until it's fixed (Esc cancels)
                return
            if 0 <= self.lyr_sel < len(self.lyrics):
                item = self.lyrics[self.lyr_sel]
                while len(item) < 3:
                    item.append("")
                item[1 if self.typecon == 3 else 2] = s.strip()
                self.lyrics_changed()
            self.typecon = 0
            self.typestring = ""
            self.typepos = None
            pygame.key.stop_text_input()
            return
        if self.typecon == 1:
            parts = s.split("/")
            if s == "":
                self.set_tempo_change("ts", t, None)
                self.say("time signature removed")
            elif len(parts) == 2 and parts[0] and parts[1]:
                try:
                    num, den = float(parts[0]), float(parts[1])
                except ValueError:
                    num, den = 0, 0
                if num <= 0 or den <= 0 or num > 32:
                    self.say("invalid time signature")
                else:
                    self.set_tempo_change("ts", t, num / (den / 4))
                    self.say("valid time signature added :3")
            else:
                self.say("invalid time signature")
        elif self.typecon == 2:
            try:
                if s == "":
                    self.set_tempo_change("bpm", t, None)
                    self.say("bpm change removed")
                elif not 10 <= float(s) <= 1000:
                    self.say("BPM has to be between 10 and 1000")
                else:
                    self.set_tempo_change("bpm", t, float(s))
                    self.say("valid bpm added :3")
            except ValueError:
                self.say("invalid bpm")
        self.typecon = 0
        self.typestring = ""
        self.typepos = None
        pygame.key.stop_text_input()
        self.update_caption()

    def mouse_down(self, pos, button):
        mx, my = pos
        if self.typecon in (1, 2):
            self.commit_typing()
            return
        if self.show_help:
            self.show_help = False
            self.cfg["seen_help"] = True
            self.cfg.save()
            return
        if my >= TL_Y:
            self.timeline_down(mx, my, button)
            return
        if mx >= GAME_W:
            self.panel_click(mx, my, button)
            return
        # scrollbar
        if 605 <= mx <= 635 and 10 <= my <= 470 and button == 1:
            self.scrolling = True
            if self.player.playing:
                self.toggle_play()
            return
        if self.scrolling and button == 3:
            self.scrolling = False
            self.trackpos = self.player.position()
            return
        if my >= TL_Y:
            self.timeline_down(mx, my, button)
            return
        hdr = self.header_at(mx, my)
        if hdr is not None:
            self.switch_instrument(hdr)
            self.say(f"Viewing {WHO[hdr]}'s chart. Click inside the lane to edit it.")
            return
        lane = self.lane_at(mx, my)
        if lane is not None and lane != self.instrument:
            # first click on another lane just selects it
            self.switch_instrument(lane)
            self.say(f"Now on {WHO[lane]}'s chart. Click again to edit.")
            return
        if self.savecon:
            return
        if not self.paused:
            if lane is not None:
                self.say("Pause first (Space) to edit.")
            return
        keys = pygame.key.get_pressed()
        if lane is not None:
            idx = self.note_at(mx, my)
            if button == 1:
                if idx >= 0:
                    if (keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]) and self.instrument != 1:
                        self.drag = {"mode": 2, "i": idx}
                    elif keys[pygame.K_LCTRL] or keys[pygame.K_RCTRL]:
                        self.chart.push()
                        n = self.chart.notes[idx]
                        n[3] = 1 - n[3]
                        self.drag = {"mode": 3, "i": idx}
                    else:
                        self.drag = {"mode": 1, "i": idx}
                else:
                    self.drag = {"mode": 0, "i": -1}
            elif button == 3:
                self.drag = {"mode": 4, "erased": False}
                self.erase_at(mx, my)
        elif mx <= 115 and button == 1 and not self.typecon and BOTTOM_Y - 200 <= my <= BOTTOM_Y + 50:
            raw = self.y_to_t(my)
            t = round_to_beat(raw, self.tempo.bpm_at(raw), 2, self.tempo.segment_at(raw)[0])
            if keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]:
                self.typecon, self.typetime, self.typestring = 1, max(0.0, t), ""
                self.typepos = None
                pygame.key.start_text_input()
            elif keys[pygame.K_LCTRL] or keys[pygame.K_RCTRL]:
                self.typecon, self.typetime, self.typestring = 2, max(0.0, t), ""
                self.typepos = None
                pygame.key.start_text_input()

    def erase_at(self, mx, my):
        idx = self.note_at(mx, my)
        if idx >= 0:
            if not self.drag.get("erased"):
                self.chart.push()
                self.drag["erased"] = True
            del self.chart.notes[idx]
            self.update_caption()

    def mouse_pos_time(self, my):
        raw = self.y_to_t(my)
        return self.tempo.snap(raw, self.snap_div())

    def mouse_up(self, pos, button):
        mx, my = pos
        if self.tl_drag is not None:
            self.timeline_up(mx, my, button)
            return
        if self.scrolling and button == 1:
            self.scrolling = False
            self.seek(self.trackpos)
            return
        d = self.drag
        self.drag = None
        if not d or not self.paused:
            return
        ch = self.chart
        t = self.mouse_pos_time(my)
        side = self.mouse_side(mx)
        keys = pygame.key.get_pressed()
        if d["mode"] == 1 and 0 <= d["i"] < len(ch.notes):
            n = ch.notes[d["i"]]
            if abs(n[0] - t) > 1e-6 or n[1] != side:
                ch.push()
                n = ch.notes[d["i"]]
                length = n[2] - n[0] if n[2] > 0 else 0
                n[0], n[1] = round(t, 6), side
                if length:
                    n[2] = round(t + length, 6)
                # moving onto another note replaces it
                ch.notes = [o for o in ch.notes if o is n or not (abs(o[0] - n[0]) < DUP and o[1] == n[1])]
                ch.sort()
        elif d["mode"] == 2 and 0 <= d["i"] < len(ch.notes):
            n = ch.notes[d["i"]]
            end = t if t > n[0] else 0.0
            if end != n[2]:
                ch.push()
                ch.notes[d["i"]][2] = round(end, 6)
        elif d["mode"] == 0 and self.lane_at(mx, my) == self.instrument:
            if self.instrument == 2 and not (keys[pygame.K_LCTRL] or keys[pygame.K_RCTRL]):
                self.insert_note(t, side, t + self.tempo.meter_at(t) / 16)
            else:
                self.insert_note(t, side)
        self.update_caption()
