"""The lyrics/events timeline under the stage."""

import copy
import time

import pygame

from . import events as evmod
from .constants import BOTTOM_Y, C, HEADER, LANE_X, MENU_COLOR, READY, TL_H, TL_ROWS, TL_X0, TL_Y, W, WHO


class TimelineMixin:
    def header_at(self, mx, my):
        """Character whose head icon / name was clicked (above their lane)."""
        if not (0 <= my <= BOTTOM_Y - 205):
            return None
        for inst, (_, _, hoff) in HEADER.items():
            x0 = LANE_X[inst] - hoff - 22
            if x0 <= mx <= x0 + hoff + 90:
                return inst
        return None

    def tl_x(self, t):
        cx = (TL_X0 + W) / 2
        return cx + (t - self.trackpos) * self.tl_pps

    def tl_t(self, x):
        cx = (TL_X0 + W) / 2
        return self.trackpos + (x - cx) / self.tl_pps

    def tl_row_at(self, my):
        for key, (y, h) in TL_ROWS.items():
            if y <= my < y + h:
                return key
        return None

    def tl_item_at(self, mx, my):
        """("lyric", index) or ("event", index) under the mouse, else None."""
        row = self.tl_row_at(my)
        if row in ("lyric", "cens"):
            t = self.tl_t(mx)
            for i in range(len(self.lyrics) - 1, -1, -1):
                item = self.lyrics[i]
                if abs(self.tl_x(item[0]) - mx) <= 4:
                    return ("lyric", i)
                if item[0] <= t and item[1]:
                    nxt = self.lyrics[i + 1][0] if i + 1 < len(self.lyrics) else item[0] + 3
                    if t < nxt:
                        return ("lyric", i)
                    break
            return None
        if row in ("kris", "susie", "ralsei", "game"):
            near = []
            for i, e in enumerate(self.events):
                if e.get("off"):
                    continue
                r = e["who"] if e["who"] in evmod.PERFORMERS else "game"
                if r == row and abs(self.tl_x(e["t"]) - mx) <= 7:
                    near.append(i)
            if not near:
                return None
            # several events at the same spot: each click picks the next one
            if self.sel_kind == "event" and self.ev_sel in near and not self.tl_drag:
                return ("event", near[(near.index(self.ev_sel) + 1) % len(near)])
            return ("event", near[0])
        return None

    def tl_select(self, kind, idx):
        self.sel_kind = kind
        if kind == "lyric":
            self.lyr_sel = idx
        else:
            self.ev_sel = idx

    def timeline_down(self, mx, my, button):
        now = time.time()
        dbl = now - self._last_click[0] < 0.35 and abs(mx - self._last_click[1][0]) < 6
        self._last_click = (now, (mx, my))
        # header buttons
        if TL_Y <= my < TL_Y + 20:
            if self.btn_lyric.collidepoint(mx, my):
                self.tl_add("lyric", self.trackpos)
            elif self.btn_event.collidepoint(mx, my):
                self.tl_add(WHO[self.instrument].lower(), self.trackpos)
            return
        hit = self.tl_item_at(mx, my)
        row = self.tl_row_at(my)
        if dbl and getattr(self, "_last_hit", None) and button == 1:
            # the first click seeks, which scrolls the timeline under the mouse: the second
            # click of a double-click means the item the first one picked
            hit, row = self._last_hit
        self._last_hit = (hit, row) if button == 1 else None
        if button == 3:
            if hit and not self.guard_play():
                self.push_tl()
                if hit[0] == "lyric":
                    del self.lyrics[hit[1]]
                    self.lyrics_changed()
                else:
                    del self.events[hit[1]]
                    self.events_changed()
                self.sel_kind = None
                self.say("Deleted. (Ctrl+Z brings it back)")
            return
        if hit:
            self.tl_select(*hit)
            if dbl:
                self.tl_edit(hit, row)
                return
            if self.player.playing:
                return
            item = self.lyrics[hit[1]] if hit[0] == "lyric" else self.events[hit[1]]
            t0 = item[0] if hit[0] == "lyric" else item["t"]
            self.tl_drag = {
                "kind": hit[0],
                "item": item,
                "t0": t0,
                "mx0": mx,
                "moved": False,
                "pushed": False,
            }
            return
        if dbl and row and not self.guard_play():
            t = round(self.tl_t(mx), 2)
            self.tl_add("lyric" if row in ("lyric", "cens") else row, t)

    def timeline_drag(self, mx, my):
        d = self.tl_drag
        if abs(mx - d["mx0"]) < 3 and not d["moved"]:
            return
        if not d["pushed"]:
            self.push_tl()
            d["pushed"] = True
        d["moved"] = True
        t = max(0.0, d["t0"] + (mx - d["mx0"]) / self.tl_pps)
        keys = pygame.key.get_pressed()
        if keys[pygame.K_LALT] or keys[pygame.K_RALT]:
            t = self.tempo.snap(t, 4)
        elif d["kind"] == "lyric":
            # snap to Ralsei's notes
            near = [n[0] for n in self.charts[2].notes if abs(n[0] - t) < 8 / self.tl_pps]
            if near:
                t = min(near, key=lambda x: abs(x - t))
        t = round(t, 2)
        if d["kind"] == "lyric":
            d["item"][0] = t
        else:
            d["item"]["t"] = t

    def timeline_up(self, mx, my, button):
        d = self.tl_drag
        self.tl_drag = None
        if d["moved"]:
            if d["kind"] == "lyric":
                self.lyrics_changed()
                self.lyr_sel = self.lyrics.index(d["item"])
            else:
                self.events_changed(d["item"])
        else:
            self.seek(max(0.0, d["t0"]))

    def tl_add(self, row, t):
        if self.guard_play():
            return
        if row == "lyric":
            r = self.lyric_form(f"New lyric at {max(0.0, t):.2f}s", "", "", t=max(0.0, t))
            if r is None:
                return
            text, cens, t = r
            self.push_tl()
            item = [round(max(0.0, t), 2), text.strip(), cens.strip()]
            self.lyrics.append(item)
            self.lyrics_changed()
            self.tl_select("lyric", self.lyrics.index(item))
        else:
            who = row if row in evmod.PERFORMERS else WHO[self.instrument].lower()
            e = {
                "t": round(max(0.0, t), 2),
                "who": who,
                "prop": "sprite_index",
                "value": READY[{"kris": 0, "susie": 1, "ralsei": 2}[who]],
                "extra": ["true"],
            }
            if self.ask_event(e):
                self.push_tl()
                self.events.append(e)
                self.events_changed(e)
                self.tl_select("event", self.events.index(e))

    def tl_edit(self, hit, row):
        if self.guard_play():
            return
        if hit[0] == "lyric":
            item = self.lyrics[hit[1]]
            while len(item) < 3:
                item.append("")
            r = self.lyric_form(
                f"Lyric at {item[0]:.2f}s", item[1], item[2], focus_cens=(row == "cens"), t=item[0]
            )
            if r is not None:
                self.push_tl()
                item[1], item[2], item[0] = r
            self.lyrics_changed()
            if item in self.lyrics:
                self.lyr_sel = self.lyrics.index(item)
        else:
            e = self.events[hit[1]]
            before = copy.deepcopy(self.events)
            if self.ask_event(e):
                self.tl_undo.append((time.time(), copy.deepcopy(self.lyrics), before))
                self.events_changed(e)

    def draw_timeline(self):
        scr = self.screen
        pygame.draw.rect(scr, (10, 10, 18), (0, TL_Y, W, TL_H))
        pygame.draw.line(scr, (70, 70, 90), (0, TL_Y), (W, TL_Y))
        lh = self.line_h()
        # header
        self.text(6, TL_Y + 3, "TIMELINE", C["white"])
        self.btn_lyric = pygame.Rect(96, TL_Y + 2, 96, 16)
        self.btn_event = pygame.Rect(200, TL_Y + 2, 150, 16)
        for r, label in (
            (self.btn_lyric, "+ Lyric here"),
            (self.btn_event, f"+ {WHO[self.instrument]} event here"),
        ):
            pygame.draw.rect(scr, (40, 40, 64), r)
            pygame.draw.rect(scr, (110, 110, 150), r, 1)
            self.text(r.x + 5, r.y + 1, label, C["white"])
        self.text(
            W - 6,
            TL_Y + 3,
            "double-click: add/edit  drag: move  right-click: delete  wheel: scroll",
            C["gray"],
            "right",
        )
        # row labels
        labels = {
            "lyric": ("Lyrics", (200, 200, 120)),
            "cens": ("Censored", (255, 150, 220)),
            "kris": ("Kris", MENU_COLOR[0]),
            "susie": ("Susie", MENU_COLOR[1]),
            "ralsei": ("Ralsei", MENU_COLOR[2]),
        }
        for key, (y, h) in TL_ROWS.items():
            pygame.draw.rect(
                scr, (18, 18, 30) if key in ("lyric", "cens") else (14, 14, 24), (TL_X0, y, W - TL_X0, h)
            )
            self.text(6, y + (h - lh) // 2, labels[key][0], labels[key][1])
        clip = scr.get_clip()
        scr.set_clip(pygame.Rect(TL_X0, TL_Y + 20, W - TL_X0, TL_H - 20))
        t0, t1 = self.tl_t(TL_X0), self.tl_t(W)
        # beat grid
        for t, is_bar, bar_no in self.tempo.lines(max(0.0, t0), t1):
            x = round(self.tl_x(t))
            pygame.draw.line(
                scr, (55, 55, 75) if is_bar else (28, 28, 42), (x, TL_Y + 22), (x, TL_Y + TL_H - 6)
            )
            if is_bar:
                self.text(x + 2, TL_Y + TL_H - lh - 1, bar_no, (70, 70, 95))
        # Ralsei's notes as ticks under the lyrics
        ly, lhh = TL_ROWS["lyric"]
        for n in self.charts[2].notes:
            if n[0] > t1:
                break
            if n[0] >= t0 - 5:
                x = self.tl_x(n[0])
                xe = self.tl_x(n[2]) if n[2] > 0 else x + 2
                pygame.draw.rect(scr, (60, 110, 40), (x, ly + lhh - 4, max(2, xe - x), 3))
        # lyrics
        cy, ch_ = TL_ROWS["cens"]
        for i, item in enumerate(self.lyrics):
            t, txt = item[0], item[1]
            cens = item[2] if len(item) > 2 else ""
            nxt = self.lyrics[i + 1][0] if i + 1 < len(self.lyrics) else t + 3
            if nxt < t0 or t > t1:
                continue
            x, xe = self.tl_x(t), self.tl_x(nxt)
            sel = self.sel_kind == "lyric" and i == self.lyr_sel
            if not txt:
                pygame.draw.line(scr, C["yellow"] if sel else C["gray"], (x, ly), (x, cy + ch_))
                continue
            r = pygame.Rect(x, ly + 1, max(4, xe - x - 2), lhh + ch_ - 3)
            pygame.draw.rect(scr, (52, 40, 70), r)
            pygame.draw.rect(scr, C["yellow"] if sel else (120, 100, 150), r, 2 if sel else 1)
            old = scr.get_clip()
            scr.set_clip(r.clip(old))
            self.text(x + 4, ly + 3, txt.replace("-", ""), C["white"])
            if cens:
                self.text(x + 4, cy + 1, cens, (255, 150, 220))
            scr.set_clip(old)
        # events
        for i, e in enumerate(self.events):
            if e.get("off") or not (t0 - 2 <= e["t"] <= t1 + 2):
                continue
            row = e["who"] if e["who"] in evmod.PERFORMERS else "game"
            y, h = TL_ROWS[row]
            x = self.tl_x(e["t"])
            yc = y + h // 2
            sel = self.sel_kind == "event" and i == self.ev_sel
            col = C["yellow"] if sel else labels[row][1]
            pygame.draw.polygon(scr, col, [(x, yc - 6), (x + 6, yc), (x, yc + 6), (x - 6, yc)])
            val = str(e["value"]).replace("spr_", "")
            short = {
                "sprite_index": "",
                "shakeamt": "shake ",
                "animspeed": "speed ",
                "mid": "sing ",
                "idle": "rest ",
            }.get(e["prop"], e["prop"] + " ")
            same = [
                j
                for j, o in enumerate(self.events)
                if (o["who"] if o["who"] in evmod.PERFORMERS else "game") == row
                and abs(o["t"] - e["t"]) < 1e-3
            ]
            if same and same[0] == i:
                label = (short + val)[:22] + (f"  +{len(same) - 1}" if len(same) > 1 else "")
                nxt = [
                    o["t"]
                    for o in self.events
                    if o["t"] > e["t"] + 1e-3
                    and (o["who"] if o["who"] in evmod.PERFORMERS else "game") == row
                ]
                room = (self.tl_x(min(nxt)) - x - 18) if nxt else 400
                if room > 12:
                    surf = self.font.render(label, False, col)
                    scr.blit(surf, (x + 9, yc - lh // 2), pygame.Rect(0, 0, int(room), surf.get_height()))
        # playhead
        x = round(self.tl_x(self.trackpos))
        pygame.draw.line(scr, C["red"], (x, TL_Y + 20), (x, TL_Y + TL_H))
        scr.set_clip(clip)

    def draw_event_markers(self):
        """Small diamonds left of each performer's lane where their events happen."""
        tp, ns = self.trackpos, self.notespeed
        lane_of = {"kris": 0, "susie": 1, "ralsei": 2, "drums": 1, "vocals": 2, "lead": 0}
        for i, e in enumerate(self.events):
            inst = lane_of.get(e["who"])
            if inst is None or e.get("off"):
                continue
            y = BOTTOM_Y - (e["t"] - tp) * ns
            if y < BOTTOM_Y - 205 or y > BOTTOM_Y + 52:
                continue
            x = LANE_X[inst] - 47
            sel = self.events_mode and i == self.ev_sel
            col = (
                C["yellow"] if sel else (MENU_COLOR[inst] if e["prop"] in evmod.PREVIEW_PROPS else C["gray"])
            )
            pygame.draw.polygon(self.screen, col, [(x, y - 4), (x + 4, y), (x, y + 4), (x - 4, y)])
