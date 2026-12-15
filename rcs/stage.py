"""Drawing the stage: performers, lanes, notes, hit effects, score bar and lyric line."""

import colorsys
import json
import math
import os
import sys
import random
import re
import time

import pygame

from . import config, events as evmod
from .constants import (
    BOTTOM_Y,
    C,
    DUP,
    GAME_H,
    GAME_W,
    HEADER,
    ICON_SHADOW,
    ICON_SPRITE,
    LANE_X,
    LYRIC_Y,
    MENU_COLOR,
    NOTE_COLORS,
    PERF_POS,
    READY,
    WHO,
)
from .util import fmt_num, is_game_event, merge


class StageMixin:
    def load_datawin_origins(self):
        """Sprite origins from data.win (so modded sprites line up too)."""
        p = self.cfg.get("data_win")
        if p and os.path.exists(p):
            try:
                from .datawin import read_sprite_origins, read_sprite_ids

                self.sprites.add_origins(read_sprite_origins(p))
                evmod.SPRITE_ID_GUESS.update(read_sprite_ids(p))  # numeric sprite ids in events
            except Exception as e:
                self.say(f"Couldn't read sprite origins from data.win: {e}")

    def load_sprite_ids(self):
        """Optional sprite_ids.json next to the program: {"1814": "spr_ralsei_...", ...} for events
        that use sprite numbers (Enhanced Rhythm Songs does)."""
        p = os.path.join(config.app_dir(), "sprite_ids.json")
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    evmod.SPRITE_ID_GUESS.update({int(k): v for k, v in json.load(f).items()})
            except (OSError, ValueError):
                pass

    @property
    def events(self):
        """Editable events (Kris, Susie, Ralsei). Anything else is kept in game_events for export."""
        ev = self.info.setdefault("events", [])
        if any(is_game_event(e) for e in ev):
            self.info.setdefault("game_events", []).extend(e for e in ev if is_game_event(e))
            ev[:] = [e for e in ev if not is_game_event(e)]
        return ev

    def all_events(self):
        """Every event for export: the editable ones plus the hidden game-only ones."""
        return sorted(list(self.events) + list(self.info.get("game_events", [])), key=lambda e: e["t"])

    def event_state(self, who):
        """Latest previewable event values for a performer at the current time."""
        st = {}
        tp = self.trackpos
        if self.pt is not None and "end_pos" in self.pt:
            # after a playtest's last note the clock keeps running for the stage, but events
            # sitting on the song's very end (TV Time's fast ending claps) don't fire
            tp = min(tp, self.pt["end_pos"] - 0.1)
        for e in self.events:
            if e["t"] > tp + 1e-6:
                break
            if e["who"] != who or e.get("off"):
                continue
            p = e["prop"]
            if p in ("sprite_index", "idle", "mid"):
                spr = evmod.resolve_sprite(e["value"])
                if spr:
                    st[p] = (spr, e["t"])
            elif p == "shakeamt":
                st["shake"] = (evmod.as_number(e["value"]), e["t"])
            elif p in ("animspeed", "image_speed"):
                st["animspeed"] = evmod.as_number(e["value"], 1.0)
        return st

    def performer_pose(self, inst):
        """(sprite, frame) for a performer at the current time, from the chart and events."""
        tp = self.trackpos
        beat = 60.0 / self.tempo.bpm_at(tp)
        notes = self.charts[inst].notes
        if self.pt is not None and inst == self.pt["inst"]:
            notes = self.pt["anim"]  # in playtest your own presses move Kris, not the chart
        last, hold, last_event_t = [], None, -1e9
        for n in notes:
            if n[0] > tp + 1e-6:
                break
            if n[2] > tp:
                hold = n
            if last and abs(n[0] - last[0][0]) < DUP:
                last.append(n)
            else:
                last = [n]
            last_event_t = max(last_event_t, n[0], n[2] if 0 < n[2] <= tp else -1e9)
        since = tp - last[0][0] if last else 1e9
        ev = self.event_state(WHO[inst].lower())
        speed = ev.get("animspeed", 1.0)
        pose = ev.get("sprite_index")

        step = beat / 4  # one animation frame per 16th

        def gap_after(t):
            for m in notes:
                if m[0] > t + DUP:
                    return m[0] - t
            return 1e9

        def play(name, t_since=since):
            n = max(1, len(self.sprites.frames(name)))
            st = min(step, 0.06, gap_after(tp - t_since) / n)
            return name, min(int(t_since / max(st, 1e-3)), n - 1)

        def loop(name):
            # obj_rhythmgame_performer: the whole animation runs once every beat / animspeed
            # (every 3 beats for slow loops in 3/4)
            n = max(1, len(self.sprites.frames(name)))
            if speed < 1 and self.tempo.sig_at(tp) == 3:
                pos = tp / 3 / beat
            else:
                pos = tp * speed / beat
            return name, min(int((pos % 1) * n), n - 1)

        def coin(t):
            # new random pick per note
            if getattr(self, "_susie_pick", (None,))[0] != t:
                self._susie_pick = (t, random.getrandbits(1))
            return self._susie_pick[1]

        # an event pose wins until the next note
        if inst == 2:
            # only sung holds end Ralsei's event pose
            last_event_t = max([n[0] for n in notes if n[0] <= tp + 1e-6 and n[2] > n[0]] + [-1e9])
            speed = ev.get("animspeed", 0.5)  # obj_rhythmgame gives Ralsei animspeed 0.5
        if pose and pose[1] >= last_event_t and hold is None:
            return loop(pose[0])
        base = pose[0] if pose else READY[inst]

        if inst == 0:
            spr, changed = kris_sprite(notes, tp)
            if not last:
                return loop(base) if pose else (base, 0)
            # strum: frame 1 briefly, then 0. Shorter for fast runs so each strum shows.
            flash = min(0.05, gap_after(changed) / 2)
            return spr, 1 if tp - changed < flash else 0
        if inst == 1:
            if since < beat * 2:
                types = {n[1] for n in last}
                t0 = last[0][0]
                if 2 in types:  # C-key notes: always a cymbal, left or right
                    return play("spr_susie_drum_play" if coin(t0) else "spr_susie_drum_play_right")
                if types == {0}:  # left note: forward hit or left cymbal
                    return play("spr_susie_drum_play_mid" if coin(t0) else "spr_susie_drum_play")
                if types == {1}:  # right note: right cymbal
                    return play("spr_susie_drum_play_right")
                return play("spr_susie_drum_play_mid")  # both at once: forward
            return loop(base) if pose else (base, 0)
        # Ralsei: "mid" while a hold is sung, "idle" otherwise. Claps only come from events,
        # and he claps before his first note.
        sing = ev.get("mid", ("spr_ralsei_sing_polite", 0))[0]
        idle = ev.get("idle", (READY[2], 0))[0]
        if hold is not None:
            return loop(sing)
        if not any(n[0] <= tp + 1e-6 for n in notes[:1]):
            return loop("spr_ralsei_sing_clap")
        return loop(idle)

    def draw_performers(self):
        for inst in (2, 1, 0):
            name, frame = self.performer_pose(inst)
            x, y = PERF_POS[inst]
            surf = self.sprites.get(name, frame, scale=2)
            if surf is None:
                name = READY[inst]
                surf = self.sprites.get(name, 0, scale=2)
            if surf is None:
                pygame.draw.rect(self.screen, MENU_COLOR[inst], (x, y, 40, 70), 1)
                continue
            first = self.sprites.frames(name)[0]
            gx, gy = self.sprites.origin(name, first)
            ox, oy = -gx, -gy
            # shakeamt: jitter that loses 2 px per frame (30 fps)
            sh = self.event_state(WHO[inst].lower()).get("shake")
            jitter = 0
            if sh:
                frames = (self.trackpos - sh[1]) * 30
                amt = sh[0] - 2 * frames
                if amt > 0:
                    jitter = int(amt) * (1 if int(frames) % 2 == 0 else -1)
            jitter += self.pt_shake(inst)  # a hurt in playtest shakes Kris
            self.screen.blit(surf, (x + ox * 2 + jitter, y + oy * 2))

    def score_at(self, tp, inst=0):
        """Score at time tp if every note is perfect. Same points as the game: 100 a note,
        and a hold adds floor(length / bar * 40) * 10 + 50 when it ends."""
        score = best = passed = count = 0
        for n in self.charts[inst].notes:
            t, end = n[0], n[2]
            pts_hold = 0
            if end > t:
                bar = self.tempo.meter_at(t) or 1.0
                pts_hold = int((end - t) / bar * 40) * 10 + 50
            count += 1
            best += 100 + pts_hold
            if t <= tp + 1e-6:
                passed += 1
                score += 100
                if end > t and end <= tp + 1e-6:
                    score += pts_hold
        return {"score": score, "max": best, "passed": passed, "count": count}

    def song_ranks(self):
        """[C, B, A, S, T] score needed for each rank: the song's own, or the game's for a base song."""
        r = self.info.get("ranks")
        if r and len(r) == 5:
            return [int(x) for x in r]
        sid = self.info.get("id")
        g = getattr(self, "game_ranks", {}) or {}
        if (
            not self.info.get("ers_slot")
            and not self.info.get("neo_header")
            and sid in self.infos
            and sid in self.song_ids_with_charts
            and isinstance(sid, int)
            and sid < 16
        ):
            return g.get(sid) or g.get("default")
        return None

    @staticmethod
    def rank_for(score, ranks):
        if not ranks:
            return "-"
        letter = "F"
        for k, v in zip("CBAST", ranks):
            if score >= v:
                letter = k
        return letter

    def text_outlined(self, x, y, s, col, align="left", scale=1):
        """draw_text_outline: black outline around the text; scale 2 = twice the size."""
        surf = self.font.render(str(s), False, col)
        black = self.font.render(str(s), False, (0, 0, 0))
        if scale != 1:
            surf = pygame.transform.scale_by(surf, scale)
            black = pygame.transform.scale_by(black, scale)
        w = surf.get_width()
        x = x - w if align == "right" else (x - w // 2 if align == "center" else x)
        o = scale
        for dx, dy in ((-o, 0), (o, 0), (0, -o), (0, o), (-o, -o), (o, o), (-o, o), (o, -o)):
            self.screen.blit(black, (x + dx, y + dy))
        self.screen.blit(surf, (x, y))

    def max_combo_at(self, tp, inst=0):
        """A performer's max combo with every note hit: taps count when hit, long notes when they end."""
        n = 0
        for t, _, end, _ in self.charts[inst].notes:
            if (end <= t and t <= tp + 1e-6) or (end > t and end <= tp + 1e-6):
                n += 1
        return n

    def draw_score_bar(self):
        """SCORE and MAX COMBO under the stage, like the game."""
        if self.pt is not None:
            score, combo = self.pt["points"], self.pt["max_combo"]
        else:
            tp = max(self.trackpos, 0.0)
            score, combo = self.score_at(tp)["score"], self.max_combo_at(tp, self.instrument)
        lh = self.line_h()
        big = lh * 2
        c0 = NOTE_COLORS[0][0]
        # combo is for the lane being viewed (Kris in playtest)
        c1 = NOTE_COLORS[0 if self.pt is not None else self.instrument][1]
        self.text_outlined(114, 467 - lh, "SCORE", c0)
        self.text_outlined(20, 470 - big, f"{min(int(score), 999999):06d}", c0, scale=2)
        dx = 0 if self.pt is not None else -24  # keep clear of the editor's song bar on the right
        self.text_outlined(530 + dx, 467 - lh, "MAX COMBO", c1, "right")
        self.text_outlined(620 + dx, 470 - big, f"{min(int(combo), 999999):06d}", c1, "right", scale=2)

    def draw_spotlights(self):
        """The three obj_rhythmgame_spotlight_solo lights, masked by spr_rhythmgame_bg_overlay."""
        mask = getattr(self, "_spot_mask", None)
        if mask is None:
            src = (
                self.sprites.get("spr_rhythmgame_bg_overlay", 1)
                if self.sprites.has("spr_rhythmgame_bg_overlay")
                else None
            )
            if src is None:
                self._spot_mask = False
                return
            mask = pygame.Surface((GAME_W, GAME_H), pygame.SRCALPHA)
            mask.blit(src, (0, 100))
            mask.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)  # white, keep alpha
            self._spot_mask = mask
        if mask is False:
            return
        siner = time.perf_counter() * 30
        floor_y = 370 + math.cos(siner / 20) * (45 / 2)
        layer = pygame.Surface((GAME_W, GAME_H), pygame.SRCALPHA)
        for i in range(3):
            x = 36 + i * 190
            pygame.draw.ellipse(layer, (133, 160, 232, 255), pygame.Rect(x, round(floor_y - 20), 180, 30))
        layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        self.screen.blit(layer, (0, 0))

    def stage_fame(self):
        """(fame, combo) for the side spotlights: the playtest's own, or in the editor what a
        perfect run of Kris's chart would have by now (fame starts at 6000, +100 a note)."""
        if self.pt is not None:
            return self.pt["fame"], self.pt["combo"]
        tp = max(self.trackpos, 0.0)
        n = sum(1 for nt in self.charts[0].notes if nt[0] <= tp and nt[1] != 2)
        return min(12000, 6000 + 100 * n), n

    def spotlight_col(self, i, fame, combo):
        """The lens colour of row i (0 top .. 2 bottom), from obj_rhythmgame's spotlight_col."""
        dark, red, blue, light = (45, 45, 45), (189, 15, 23), (74, 124, 232), (121, 215, 255)
        if fame >= 12000 and combo >= 15:
            # a full crowd: the lights jump to the next rainbow colour on every beat
            # (hue += 106.25), and keep jumping in time while paused
            bpm = self.tempo.bpm_at(max(self.trackpos, 0.0)) or 120
            t = self.trackpos if self.player.playing else time.perf_counter()
            hue = (int(t * bpm / 60) * 106.25 + i * 85) % 255
            r, g, b = colorsys.hsv_to_rgb(hue / 255, 43 / 255, 223 / 255)
            return int(r * 255), int(g * 255), int(b * 255)

        def inv(a, b, v):
            return max(0.0, min(1.0, (v - a) / (b - a)))

        col = merge(red, blue, inv(3000, 4000, fame))
        sscore = fame - 4000 + i * 2000
        if fame < 6000:
            return merge(dark, col, inv(0, 2000, sscore))
        return merge(col, light, inv(6000, 8000, sscore))

    def draw_side_spotlights(self):
        """The six spotlights down the sides of the stage (spr_rhythmgame_spotlight): the lamp,
        its lens in the crowd's colour, and a soft glow once the crowd is loud enough."""
        if not self.sprites.has("spr_rhythmgame_spotlight"):
            return
        fame, combo = self.stage_fame()
        for i, y in enumerate((66, 146, 226)):
            col = self.spotlight_col(i, fame, combo)
            layers = [(1, None, None), (5, col, None)]
            if fame >= (12000, 10000, 8000)[i]:
                layers.append((6, col, 0.1))
            for frame, tint, add in layers:
                spr = self.sprites.get("spr_rhythmgame_spotlight", frame, color=tint)
                if spr is None:
                    continue
                flip = pygame.transform.flip(spr, True, False)
                if add:
                    spr = spr.copy()
                    spr.fill((int(255 * add),) * 3, special_flags=pygame.BLEND_RGB_MULT)
                    flip = pygame.transform.flip(spr, True, False)
                    self.screen.blit(spr, (16, y), special_flags=pygame.BLEND_RGB_ADD)
                    self.screen.blit(flip, (GAME_W - 16 - flip.get_width(), y), special_flags=pygame.BLEND_RGB_ADD)
                else:
                    self.screen.blit(spr, (16, y))
                    self.screen.blit(flip, (GAME_W - 16 - flip.get_width(), y))

    def draw_arrow(self, x, y, col, frame):
        if not self.sprites.draw(self.screen, "spr_rhythmgame_editor_arrow", frame, x, y, color=col):
            pygame.draw.polygon(
                self.screen, col, [(x - 5, y - 5), (x + 5, y), (x - 5, y + 5)], 0 if frame == 0 else 1
            )

    def draw_tempo_gutter(self):
        """BPM and time signature markers left of Susie's lane (Shift/Ctrl+click there to add)."""
        tp, ns = self.trackpos, self.notespeed
        scr = self.screen
        bpms = [[0.0, self.info["bpm"]]] + list(self.info.get("bpm_changes", []))
        for t, b in bpms:
            y = BOTTOM_Y - (t - tp) * ns
            if -20 < y < 404:
                pygame.draw.line(scr, C["white"], (60, y), (115, y))
                self.text(115, y - self.line_h(), f"{fmt_num(b)} BPM", C["white"], "right")
        tss = [[0.0, self.info["signature"]]] + list(self.info.get("ts_changes", []))
        for t, sg in tss:
            y = BOTTOM_Y - (t - tp) * ns
            lab = f"{fmt_num(sg * 2)}/8" if sg % 1 == 0.5 else f"{fmt_num(sg)}/4"
            if -20 < y < 404:
                pygame.draw.line(scr, C["aqua"], (10, y), (55, y))
                self.text(10, y - self.line_h(), lab, C["aqua"])

    def fc(self, col):
        """A colour turned red by the lane's damage flash (scr_rhythmgame_damage_flash)."""
        fl = getattr(self, "_flash", 0.0)
        return merge(col, C["red"], fl) if fl > 0 else col

    def draw_lane(self, inst):
        """One chart lane in the real game's style, with the header icon and name."""
        scr = self.screen
        ns, tp = self.notespeed, self.trackpos
        cx = LANE_X[inst]
        active = inst == self.instrument or self.pt is not None  # playtest shows all three lit
        bright = 1.0 if active else 0.6
        # on a hurt the whole chart flashes red: notes, lines, border and a red glow at the bottom
        self._flash = self.pt_lane_flash(inst)
        try:
            self._draw_lane(inst, scr, ns, tp, cx, active, bright)
        finally:
            self._flash = 0.0

    def _draw_lane(self, inst, scr, ns, tp, cx, active, bright):
        fc = self.fc
        cols = [merge(C["black"], fc(c), bright) for c in NOTE_COLORS[inst]]
        border = merge(C["black"], fc(NOTE_COLORS[inst][1]), bright)

        # header: head icon + battle name, at the game's offsets
        icon, name, hoff = HEADER[inst]
        hurt = self.pt_hurt_frame() if self.pt is not None and inst == self.pt["inst"] else 0
        ok = self.sprites.draw(
            scr, icon, hurt, cx - hoff - 20, BOTTOM_Y - 234, color=merge(C["black"], C["white"], bright)
        )
        if not self.sprites.draw(scr, name, 0, cx - hoff + 20, BOTTOM_Y - 228, color=border):
            self.text(cx - hoff + 20, BOTTOM_Y - 230, WHO[inst].upper(), border)
        if not ok:
            pygame.draw.rect(scr, border, (cx - hoff - 20, BOTTOM_Y - 234, 24, 20), 1)

        top, bot = BOTTOM_Y - 200, BOTTOM_Y + 50
        lane = pygame.Surface((81, bot - top + 1), pygame.SRCALPHA)
        lane.fill((0, 0, 0, 232))  # darker than the game's 0.75 so the faint combo reads
        scr.blit(lane, (cx - 40, top))
        clip = scr.get_clip()
        scr.set_clip(pygame.Rect(cx - 40, top, 81, bot - top + 1))

        gray = merge(C["black"], fc(C["gray"]), bright)
        for t, is_bar, _ in self.tempo.lines(
            max(0.0, tp - (bot - BOTTOM_Y) / ns), tp + (BOTTOM_Y - top) / ns
        ):
            y = round(BOTTOM_Y - (t - tp) * ns)
            if is_bar:
                pygame.draw.rect(scr, gray, (cx - 40, y - 1, 81, 3))
            else:
                pygame.draw.line(scr, gray, (cx - 40, y), (cx + 40, y))
        if self._flash > 0:  # black at the top to red at the bottom, added
            glow = pygame.Surface((81, bot - top + 1))
            h = glow.get_height()
            for yy in range(h):
                glow.fill(merge(C["black"], C["red"], self._flash * yy / (h - 1)), (0, yy, 81, 1))
            scr.blit(glow, (cx - 40, top), special_flags=pygame.BLEND_RGB_ADD)
        if self.pt is not None:
            self.draw_lane_combo(inst, cx)

        # hit zone, like the game: buttons for Kris and Susie, orange bar for Ralsei
        if inst == 0:
            held_btn = self.held_left(0)
            for side in (0, 1):
                # while its long note is held down, the button's outline turns black
                # Kris's buttons keep their colour on a hurt (the game resets _whiteness to white)
                tint = C["black"] if held_btn[side] is not None else merge(C["black"], C["white"], bright)
                if not self.sprites.draw(
                    scr, "spr_rhythmgame_button", side, cx - 20 + side * 40, BOTTOM_Y, color=tint
                ):
                    pygame.draw.rect(scr, C["white"], (cx - 39 + side * 40, BOTTOM_Y - 6, 38, 13), 1)
        elif inst == 1:
            for side in (0, 1):
                if not self.sprites.draw(
                    scr, "spr_rhythmgame_button", 4, cx - 20 + side * 40, BOTTOM_Y, color=cols[side]
                ):
                    pygame.draw.rect(scr, cols[side], (cx - 39 + side * 40, BOTTOM_Y - 6, 38, 13), 1)
        else:
            pygame.draw.rect(scr, C["black"], (cx - 40, BOTTOM_Y - 2, 81, 5))
            pygame.draw.rect(scr, merge(C["black"], fc(C["orange"]), bright), (cx - 40, BOTTOM_Y - 1, 81, 3))

        self.draw_hit_beams(inst, cx, bright)

        self.draw_notes(inst, cols)
        scr.set_clip(clip)

        # lane border in the character colour (thicker on the lane being edited)
        pygame.draw.rect(scr, border, (cx - 41, top - 1, 83, bot - top + 3), 2 if active else 1)

        # bar numbers between lanes (left of Kris) and times (right of Kris)
        if inst == 0 and self.pt is None:
            for t, is_bar, bar_no in self.tempo.lines(
                max(0.0, tp - (bot - BOTTOM_Y) / ns), tp + (BOTTOM_Y - top) / ns
            ):
                if is_bar:
                    y = round(BOTTOM_Y - (t - tp) * ns)
                    self.text(cx - 75, y - 8, bar_no, C["gray"], "center")
                    self.text(cx + 75, y - 8, fmt_num(t), C["gray"], "center")

    def lane_combo(self, inst):
        """Playtest combo of a lane: yours for Kris; Susie and Ralsei never miss, so theirs
        is every note they've played so far."""
        if self.pt is None:
            return 0
        if inst == self.pt["inst"]:
            return self.pt["combo"]
        return self.max_combo_at(self.trackpos, inst)

    def _faded_text(self, s, xs, ys, top, bottom):
        """draw_text_transformed_color at alpha 0.25: stretched, top colour to bottom colour."""
        cache = self.__dict__.setdefault("_combo_cache", {})
        key = (s, xs, ys)
        if key not in cache:
            src = self.font.render(s, False, C["white"]).convert_alpha()
            w, h = src.get_size()
            img = pygame.transform.scale(src, (round(w * xs), round(h * ys)))
            grad = pygame.Surface(img.get_size(), pygame.SRCALPHA)
            gh = img.get_height()
            for yy in range(gh):
                grad.fill(merge(top, bottom, yy / max(1, gh - 1)) + (64,), (0, yy, img.get_width(), 1))
            img.blit(grad, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            cache[key] = img
        return cache[key]

    def draw_lane_combo(self, inst, cx):
        """scr_rhythmgame_draw_combo: the big faint combo number and COMBO behind the notes."""
        combo = self.lane_combo(inst)
        if combo <= 0:
            return
        s = "BIG" if combo > 999 else str(combo)
        num = self._faded_text(s, 3.5 if combo >= 100 else 5, 5, (102, 102, 102), (187, 187, 187))
        self.screen.blit(num, (cx + 2 - num.get_width() // 2, BOTTOM_Y - 121))
        word = self._faded_text("COMBO", 2, 2, (187, 187, 187), (221, 221, 221))
        self.screen.blit(word, (cx + 2 - word.get_width() // 2, BOTTOM_Y - 60))

    def _beam(self, frame, x, xs, ys, col, alpha=255):
        """spr_whitegradientdown_rhythm (origin bottom-centre) stretched like draw_sprite_ext."""
        src = self.sprites.get("spr_whitegradientdown_rhythm", frame, col)
        if src is None:
            g = pygame.Surface((40, 120), pygame.SRCALPHA)
            for i in range(120):
                a = 255 * i // 119 if frame != 2 else (255 if i > 110 else 0)
                pygame.draw.line(g, tuple(col[:3]) + (a,), (0, i), (39, i))
            src = g
        w, h = max(1, int(round(40 * xs))), max(1, int(round(120 * ys)))
        if w < 1 or h < 1:
            return
        img = pygame.transform.scale(src, (w, h))
        if alpha < 255:
            img.set_alpha(alpha)
        self.screen.blit(img, (int(round(x - w / 2)), BOTTOM_Y - h))

    def held_left(self, inst):
        """Pixels left of the note being held in each lane (None = nothing held)."""
        tp, ns = self.trackpos, self.notespeed
        out = [None, None, None]
        notes = self.charts[inst].notes
        if self.pt is not None and inst == self.pt["inst"]:
            for lane, i in self.pt["held"].items():
                out[min(lane, 2)] = max(1.0, (notes[i][2] - tp) * ns)
            return out
        if not self.player.playing:
            return out
        for n in notes:
            if n[0] > tp:
                break
            if n[2] > tp:
                out[min(n[1], 2)] = max(1.0, (n[2] - tp) * ns)
        return out

    def _sprite_ext(self, name, frame, x, y, xs, ys, col, alpha):
        """draw_sprite_ext: scaled around the sprite's origin, tinted, with alpha."""
        src = self.sprites.get(name, frame, col)
        if src is None or alpha <= 0:
            return
        ox, oy = self.sprites.origin(name, self.sprites.frames(name)[0])
        w, h = max(1, int(round(src.get_width() * xs))), max(1, int(round(src.get_height() * ys)))
        img = pygame.transform.scale(src, (w, h))
        img.set_alpha(alpha)
        self.screen.blit(img, (int(round(x - ox * xs)), int(round(y - oy * ys))))

    def _button_glow(self, x, scale, col, alpha):
        """The button's silhouette (rounded corners included), filled with one colour."""
        if alpha <= 0 or not self.sprites.has("spr_rhythmgame_button"):
            return
        cache = self.__dict__.setdefault("_btn_glow", {})
        key = tuple(col[:3])
        surf = cache.get(key)
        if surf is None:
            base = self.sprites.get("spr_rhythmgame_button", 0)
            surf = pygame.Surface(base.get_size(), pygame.SRCALPHA)
            m = pygame.mask.from_surface(base)
            m.to_surface(surf, setcolor=key + (255,), unsetcolor=(0, 0, 0, 0))
            cache[key] = surf
        ox, oy = self.sprites.origin("spr_rhythmgame_button", self.sprites.frames("spr_rhythmgame_button")[0])
        w, h = max(1, round(surf.get_width() * scale)), max(1, round(surf.get_height() * scale))
        img = pygame.transform.scale(surf, (w, h))
        img.set_alpha(alpha)
        self.screen.blit(img, (round(x - ox * scale), round(BOTTOM_Y - oy * scale)))

    def draw_hit_beams(self, inst, cx, bright):
        """Hit beams as scr_rhythmgame_draw does them: a gold gradient with a white core,
        width shrinking with the hit timer (eased), kept up while a note is held."""
        gold = merge(C["black"], (255, 237, 114), bright)
        white = merge(C["black"], self.fc(C["white"]), bright)
        tm = self.hit_timers[inst]
        if inst == 2 and getattr(self, "ralsei_clap", False) and self.held_left(2) == [None, None, None]:
            # clap note: white bar, full-lane gold glow, big note afterimage
            t = max(tm)
            if t > 0:
                beam = (t / 5) ** 2
                ease = t / 5
                bar = pygame.Surface((81, 5), pygame.SRCALPHA)
                bar.fill(tuple(white[:3]) + (int(255 * ease),))
                self.screen.blit(bar, (cx - 40, BOTTOM_Y - 2))
                # the afterimage spills past the lane
                clip = self.screen.get_clip()
                self.screen.set_clip(pygame.Rect(0, 0, GAME_W, GAME_H))
                self._sprite_ext(
                    "spr_rhythmgame_note_hit_big",
                    int((1 - beam) * 2.9),
                    cx,
                    BOTTOM_Y,
                    (1 - beam) * 0.5 + 1,
                    (1 - beam) * 0.5 + 1,
                    merge(white, gold, 1 - ease),
                    int(255 * ease),
                )
                self.screen.set_clip(clip)
                a = int(255 * min(1.0, beam * 2))
                self._beam(1, cx, 2, (1 - beam) + 0.25, gold, a)
                self._beam(2, cx, 2, (1 - beam) + 0.25, white, a)
            return
        if inst == 2:
            # Ralsei: full-height flash, settling to the note's width (9 px)
            left = self.held_left(inst)
            for i in range(3):
                if tm[i] <= 0:
                    continue
                beam = (tm[i] / 5) ** 2
                x = cx - 30 + 30 * i
                w = 9 + 21 * beam
                alpha = 255 if left[i] is not None else int(255 * min(1.0, beam * 1.5))
                self._beam(1, x, w / 40, 1, gold, alpha)
                self._beam(2, x, w / 40, 1, white, alpha)
            return
        held_now = self.held_left(inst)
        for i in range(2):
            if tm[i] <= 0:
                continue
            beam = (tm[i] / 5) ** 2
            if held_now[i] is not None:
                # keep it wider than the tail while held
                beam = max(beam, 0.2 + 0.08 * (min(tm[i], 3) - 1))
            x = cx + (20 if i else -20)
            if inst == 1:
                self.sprites.draw(
                    self.screen,
                    "spr_rhythmgame_button",
                    3,
                    x,
                    BOTTOM_Y,
                    white,
                    alpha=int(255 * min(1.0, tm[i] / 5)),
                )
            ease = min(1.0, tm[i] / 5)
            col = merge(white, gold if self.hit_cool[inst][i] else white, 1 - ease)
            if held_now[i] is not None:
                self._button_glow(x, 1.0, merge(C["black"], self.fc(C["yellow"]), bright), 255)
            self._button_glow(x, 1 + 0.18 * (1 - beam), col, int(255 * ease))
            if self.hit_cool[inst][i]:
                self._beam(1, x, beam, 1, gold)
                self._beam(2, x, beam, 1, white)
            else:
                self._beam(0, x, beam, 1, white)
            glow_a = 215 if held_now[i] is not None else int(230 * ease)
            if glow_a > 0:
                g = pygame.Surface((38, 14), pygame.SRCALPHA)
                g.fill(tuple(merge(gold, white, 0.55)[:3]) + (glow_a,))
                self.screen.blit(g, (x - 19, BOTTOM_Y - 7))

    def draw_clap(self, y, col):
        """Ralsei's clap note: spr_rhythmgame_note_big tinted, keeping its thin black outline
        (scr_rhythmgame_draw_note_clap)."""
        if not self.sprites.draw(self.screen, "spr_rhythmgame_note_big", 0, LANE_X[2], y, color=col):
            pygame.draw.rect(self.screen, C["black"], (LANE_X[2] - 39, int(y) - 3, 79, 6))
            pygame.draw.rect(self.screen, col, (LANE_X[2] - 38, int(y) - 2, 77, 4))

    def draw_note(self, x, y, typ, col, inst):
        scr = self.screen
        if inst == 2:
            if not self.sprites.draw(scr, "spr_rhythmgame_heldnote", 0, x, y, col):
                pygame.draw.rect(scr, col, (x - 10, y - 3, 21, 7))
        elif inst == 1 and typ == 2:
            pygame.draw.rect(scr, col, (LANE_X[1] - 45, y - 1, 91, 3))
        else:
            if not self.sprites.draw(scr, "spr_rhythmgame_note", 0, x, y, col):
                pygame.draw.rect(scr, C["black"], (x - 17, y - 5, 34, 10))
                pygame.draw.rect(scr, col, (x - 15, y - 3, 30, 6))

    def _tail_fill(self, x, top, bot, col, held):
        h = max(1, int(round(bot - top)))
        if held:
            for i in range(h):  # rows top .. bot-1, same rows as the plain fill below
                c = merge(self.fc(C["yellow"]), self.fc(C["orange"]), min(1.0, i / 40))
                pygame.draw.line(self.screen, c, (x - 3, bot - 1 - i), (x + 3, bot - 1 - i))
        else:
            pygame.draw.rect(self.screen, col, (x - 3, top, 7, h))

    def draw_hold(self, x, y, yend, col, inst, held=False, typ=0):
        """Hold note: tail (no outline), then the note on top."""
        scr = self.screen
        x, y, yend = int(round(x)), int(round(y)), int(round(yend))
        if inst == 2:
            self.draw_note(x, y, typ, col, inst)
            self._tail_fill(x, yend, y, col, held)
            if not self.sprites.draw(
                scr, "spr_rhythmgame_heldnote", 0, x, yend, self.fc(C["orange"]) if held else col
            ):
                pygame.draw.rect(scr, col, (x - 10, yend - 3, 21, 7))
            return
        # tail
        self._tail_fill(x, yend, y, col, held)
        # note (keeps its full outline while held)
        self.draw_note(x, y, typ, col, inst)
        # not held: hide the outline where the tail joins
        if not held:
            self._tail_fill(x, y - 5, y - 3, col, held)

    def draw_notes(self, inst, cols):
        scr = self.screen
        ns, tp = self.notespeed, self.trackpos
        playing = self.player.playing
        auto = self.autoplay
        top = BOTTOM_Y - 200 - 20
        for i, (t, typ, end, anim) in enumerate(self.charts[inst].notes):
            y = BOTTOM_Y - (t - tp) * ns
            yend = BOTTOM_Y - (end - tp) * ns if end > 0 else y
            if y < top and yend < top:
                break
            if yend > GAME_H + 20 and y > GAME_H + 20:
                continue
            x = self.note_x(typ, inst)
            col = cols[min(typ, 2)]
            held = False
            if self.pt is not None and inst == self.pt["inst"]:
                st = self.pt["state"].get(i)
                if st == "hit" and not (end > tp and t <= tp):
                    continue
                if st == "held" or (st == "hit" and end > tp):
                    held, y, col = True, BOTTOM_Y, self.fc(C["yellow"])
                elif st in ("miss", "broken"):
                    col = self.fc(C["gray"])
                    if st == "broken":
                        y = min(y, BOTTOM_Y)
                elif st == "skip" and t <= tp:
                    continue
                if anim > 0:
                    pygame.draw.circle(scr, self.fc(C["yellow"]), (x - 15, round(y)), 3)
                    pygame.draw.circle(scr, self.fc(C["yellow"]), (x + 15, round(y)), 3)
                if inst == 2 and end <= 0:
                    self.draw_clap(y, col)
                elif end > 0:
                    if yend < y:
                        self.draw_hold(x, y, yend, col, inst, held, typ)
                else:
                    self.draw_note(x, y, typ, col, inst)
                continue
            if t <= tp:
                if end > tp:
                    # a hold in progress: it was hit, never grey
                    if playing or auto:
                        held = True
                        y = BOTTOM_Y
                        col = self.fc(C["yellow"])
                    elif not auto:
                        col = self.fc(C["gray"])
                elif playing:
                    if auto:
                        continue  # hit and gone
                    if t < tp - 0.12:
                        col = self.fc(C["gray"])  # missed (autoplay off)
                elif not auto and t < tp - 0.12:
                    col = self.fc(C["gray"])
            if (
                self.drag
                and inst == self.instrument
                and self.drag.get("i") == i
                and self.drag["mode"] in (1, 2)
            ):
                col = self.fc(C["yellow"])
            if anim > 0:
                pygame.draw.circle(scr, self.fc(C["yellow"]), (x - 15, round(y)), 3)
                pygame.draw.circle(scr, self.fc(C["yellow"]), (x + 15, round(y)), 3)
            if inst == 2 and end <= 0:
                self.draw_clap(y, col)
                continue
            if end > 0:
                self.draw_hold(x, y, yend, col, inst, held, typ)
            else:
                self.draw_note(x, y, typ, col, inst)

    def _lyric_font(self):
        if getattr(self, "_lfont", None) is None:
            path = None
            for fdir in (
                os.path.join(config.app_dir(), "fonts"),
                os.path.join(getattr(sys, "_MEIPASS", config.app_dir()), "fonts"),
            ):
                if os.path.isdir(fdir):
                    fl = [
                        f
                        for f in sorted(os.listdir(fdir))
                        if f.lower().endswith((".ttf", ".otf")) and not f.lower().startswith("pressstart")
                    ]
                    if fl:
                        path = os.path.join(fdir, fl[0])
                        break
            self._lfont = pygame.font.Font(path, 32) if path else pygame.font.Font(None, 36)
            self._lcache = {}
        return self._lfont

    @staticmethod
    def lyric_layout(text):
        """Split a lyric into cells like scr_draw_text_monospace.

        Returns (glyphs, syllables): glyphs = [(string, cells)], where "[3:SMIL]" is one
        group squeezed into 3 cells; syllables = [cells per syllable] split on '-' and spaces
        (a space belongs to the syllable before it)."""
        for ch in "<>+\uff1c\uff1e\uff0b":
            text = text.replace(ch, "")
        glyphs, syl, cur = [], [], 0
        i = 0
        while i < len(text):
            ch = text[i]
            m = re.match(r"\[(\d+):([^\]]*)\]", text[i:])
            if m:
                n = int(m.group(1))
                inner = m.group(2)
                # hyphens inside a group still split syllables, sharing its cells
                parts = inner.split("-")
                for pi, part in enumerate(parts):
                    share = n * len(part) / max(1, len(inner.replace("-", "")))
                    glyphs.append((part, share))
                    cur += share
                    if pi < len(parts) - 1:
                        syl.append(cur)
                        cur = 0
                i += len(m.group(0))
                continue
            if ch == "-":
                syl.append(cur)
                cur = 0
            elif ch == " ":
                glyphs.append((" ", 1))
                cur += 1
                syl.append(cur)
                cur = 0
            else:
                glyphs.append((ch, 1))
                cur += 1
            i += 1
        if cur:
            syl.append(cur)
        syl = [c for c in syl if c > 0]
        # a lone space at the end of the line isn't drawn
        while glyphs and glyphs[-1][0] == " ":
            glyphs.pop()
            if syl:
                syl[-1] -= 1
        return glyphs, [c for c in syl if c > 0]

    def _lyric_surface(self, text, fill, edge, cell):
        """Monospaced lyric text at 2x like scr_draw_text_monospace: every letter in its own
        cell, [n:TEXT] groups squeezed into n cells, 2px outline in four directions."""
        key = (text, fill, edge, cell)
        if key in self._lcache:
            return self._lcache[key]
        f = self._lyric_font()
        h = f.get_linesize()
        glyphs, _ = self.lyric_layout(text)
        total = sum(c for _, c in glyphs)
        surf = pygame.Surface((int(round(cell * total)) + 4, h + 4), pygame.SRCALPHA)
        x = 0.0
        for g, cells in glyphs:
            w = cell * cells
            if g.strip():
                if len(g) == 1 and cells == 1:
                    gf, ge = f.render(g, False, fill), f.render(g, False, edge)
                    gx = 2 + int(round(x)) + (cell - gf.get_width()) // 2
                else:
                    # squeeze the group: draw each letter in a full cell, then scale to fit
                    tmp_f = pygame.Surface((cell * len(g), h), pygame.SRCALPHA)
                    tmp_e = pygame.Surface((cell * len(g), h), pygame.SRCALPHA)
                    for k, ch in enumerate(g):
                        a, b = f.render(ch, False, fill), f.render(ch, False, edge)
                        tmp_f.blit(a, (k * cell + (cell - a.get_width()) // 2, 0))
                        tmp_e.blit(b, (k * cell + (cell - b.get_width()) // 2, 0))
                    tw = max(1, int(round(w)))
                    gf = pygame.transform.scale(tmp_f, (tw, h))
                    ge = pygame.transform.scale(tmp_e, (tw, h))
                    gx = 2 + int(round(x))
                for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                    surf.blit(ge, (gx + dx, 2 + dy))
                surf.blit(gf, (gx, 2))
            x += w
        if len(self._lcache) > 200:
            self._lcache.clear()
        self._lcache[key] = surf
        return surf

    def draw_lyric_line(self):
        """Karaoke line: white text, wiped blue one syllable per Ralsei note. The blue part
        shows the censored version when there is one."""
        i = self.lyric_index_at(self.trackpos)
        if i < 0 or not self.lyrics[i][1]:
            return
        tp = self.trackpos
        item = self.lyrics[i]
        t0, txt = item[0], item[1]
        cens = item[2] if len(item) > 2 and item[2] else ""
        t1 = self.lyrics[i + 1][0] if i + 1 < len(self.lyrics) else t0 + 3

        sung_text = cens or txt
        g_base, syl_base = self.lyric_layout(txt)
        g_sung, syl_sung = self.lyric_layout(sung_text)
        # syllables come from whichever version marks them with '-'
        syl = syl_sung if ("-" in sung_text or not cens) else syl_base
        if not syl:
            return
        cells_base = sum(c for _, c in g_base)
        cells_sung = sum(c for _, c in g_sung)

        # each syllable's time span: Ralsei's note start to its end (or to the next note)
        notes = [n for n in self.charts[2].notes if t0 - 0.1 <= n[0] < t1 - 0.01]
        spans = []
        if notes:
            for k in range(len(syl)):
                if k < len(notes):
                    st = notes[k][0]
                    nxt = notes[k + 1][0] if k + 1 < len(notes) else t1
                    en = notes[k][2] if notes[k][2] > st else min(nxt, st + 60 / self.tempo.bpm_at(st))
                    spans.append((st, max(st + 0.03, min(en, nxt if k + 1 < len(notes) else en))))
                else:
                    last = spans[-1][1] if spans else t0
                    spans.append((last, last + 0.03))
        else:
            step = (t1 - t0) / len(syl)
            spans = [(t0 + k * step, t0 + (k + 1) * step) for k in range(len(syl))]

        # 16px cells like the game, squeezed if the line is too long
        self._lyric_font()
        cell = min(16, (GAME_W - 24) / max(1, cells_base, cells_sung))
        scale = cells_sung / max(1, sum(syl))
        wipe, acc = 0.0, 0.0
        for k, (st, en) in enumerate(spans):
            w = syl[k] * scale * cell
            if tp >= en:
                wipe = acc + w
            elif tp > st:
                wipe = acc + w * (tp - st) / (en - st)
                break
            else:
                break
            acc += w

        base = self._lyric_surface(txt, C["white"], (16, 16, 40), cell)
        sung = self._lyric_surface(sung_text, C["blue"], C["white"], cell)
        x = GAME_W // 2 - base.get_width() // 2
        y = LYRIC_Y
        cut = int(round(wipe)) + 2
        if cens and cut > 2:
            # hide the real words that Ralsei has already replaced
            self.screen.blit(
                base, (x + cut, y), pygame.Rect(cut, 0, base.get_width() - cut, base.get_height())
            )
        else:
            self.screen.blit(base, (x, y))
        if cut > 2:
            self.screen.blit(sung, (x, y), pygame.Rect(0, 0, min(cut, sung.get_width()), sung.get_height()))


def window_icon_surface(sprites):
    """Dess's angled guitar without its shadow, centred on a square, scaled with hard pixels."""
    src = sprites.get(ICON_SPRITE, 0) if sprites.has(ICON_SPRITE) else None
    if src is None:
        return None
    src = src.copy()
    px = pygame.PixelArray(src)
    for c in ICON_SHADOW:
        px.replace(c + (255,), (0, 0, 0, 0))
    del px
    box = src.get_bounding_rect()
    src = src.subsurface(box).copy()
    side = max(src.get_width(), src.get_height())
    sq = pygame.Surface((side, side), pygame.SRCALPHA)
    sq.blit(src, ((side - src.get_width()) // 2, (side - src.get_height()) // 2))
    k = max(1, 64 // side)
    return pygame.transform.scale(sq, (side * k, side * k))


def kris_sprite(notes, tp):
    """Kris's guitar sprite at time tp and when it last changed, replaying the game's logic:
    a hit sets the sprite by lane (and flag), and when one of two overlapping holds ends,
    the game swaps the pose."""
    spr, changed = "spr_kris_guitar", -1e9
    evs = []
    for n in notes:
        if n[0] > tp + 1e-6:
            break
        evs.append((n[0], 0, n))
        if n[2] > n[0] and n[2] <= tp:
            evs.append((n[2], 1, n))
    evs.sort(key=lambda e: (e[0], e[1], e[2][1]))
    for t, kind, n in evs:
        if kind == 0:
            if n[1] == 0:
                spr = "spr_kris_guitar"
            else:
                spr = "spr_kris_guitar_high_hold" if n[3] else "spr_kris_guitar_high"
            changed = t
            continue
        # hold ended: if the other lane is still holding a note that started at another time, swap
        other = any(
            m[1] != n[1] and m[0] < t < m[2] and abs(t - m[0]) > 0.1 and abs(n[0] - m[0]) > 1e-6
            for m in notes
            if m[0] <= t
        )
        if other:
            if spr == "spr_kris_guitar_high":
                spr = "spr_kris_guitar" if n[1] == 1 else "spr_kris_guitar_high_hold"
            else:
                spr = "spr_kris_guitar_high"
            changed = t
    return spr, changed
