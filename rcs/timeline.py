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
        if row == "lyric":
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
        if row == "events":
            near = [
                i for i, e in enumerate(self.events) if not e.get("off") and abs(self.tl_x(e["t"]) - mx) <= 7
            ]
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
        hit = self.tl_item_at(mx, my)
        row = self.tl_row_at(my)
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
            self.tl_add(row, t)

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
            r = self.lyric_form(f"New lyric at {max(0.0, t):.2f}s", "", "")
            if r is None:
                return
            text, cens = r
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
            r = self.lyric_form(f"Lyric at {item[0]:.2f}s", item[1], item[2])
            if r is not None:
                self.push_tl()
                item[1], item[2] = r
            self.lyrics_changed()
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
        self.text(6, TL_Y + 4, "TIMELINE (beta)", C["white"])
        self.text(W - 6, TL_Y + 4, "double-click: add/edit   right-click: delete", C["gray"], "right")
        labels = {"lyric": ("Lyrics", (200, 200, 120)), "events": ("Events", C["white"])}
        for key, (y, h) in TL_ROWS.items():
            pygame.draw.rect(scr, (18, 18, 30), (TL_X0, y, W - TL_X0, h))
            self.text(6, y + (h - lh) // 2, labels[key][0], labels[key][1])
        clip = scr.get_clip()
        scr.set_clip(pygame.Rect(TL_X0, TL_Y + 20, W - TL_X0, TL_H - 20))
        t0, t1 = self.tl_t(TL_X0), self.tl_t(W)
        bottom = TL_ROWS["events"][0] + TL_ROWS["events"][1]
        for t, is_bar, bar_no in self.tempo.lines(max(0.0, t0), t1):
            if is_bar:
                x = round(self.tl_x(t))
                pygame.draw.line(scr, (45, 45, 65), (x, TL_Y + 24), (x, bottom))
                self.text(x + 2, bottom + 2, bar_no, (70, 70, 95))
        # lyrics: one box each, until the next lyric
        ly, lhh = TL_ROWS["lyric"]
        for i, item in enumerate(self.lyrics):
            t, txt = item[0], item[1]
            nxt = self.lyrics[i + 1][0] if i + 1 < len(self.lyrics) else t + 3
            if nxt < t0 or t > t1:
                continue
            x, xe = self.tl_x(t), self.tl_x(nxt)
            sel = self.sel_kind == "lyric" and i == self.lyr_sel
            if not txt:
                pygame.draw.line(scr, C["yellow"] if sel else C["gray"], (x, ly), (x, ly + lhh))
                continue
            r = pygame.Rect(x, ly + 2, max(4, xe - x - 2), lhh - 4)
            pygame.draw.rect(scr, (52, 40, 70), r)
            pygame.draw.rect(scr, C["yellow"] if sel else (120, 100, 150), r, 1)
            old = scr.get_clip()
            scr.set_clip(r.clip(old))
            self.text(x + 4, ly + (lhh - lh) // 2, txt.replace("-", ""), C["white"])
            scr.set_clip(old)
        # events: a diamond in the performer's colour
        ey, eh = TL_ROWS["events"]
        lane_of = {"kris": 0, "susie": 1, "ralsei": 2}
        for i, e in enumerate(self.events):
            if e.get("off") or not (t0 - 2 <= e["t"] <= t1 + 2):
                continue
            x, yc = self.tl_x(e["t"]), ey + eh // 2
            sel = self.sel_kind == "event" and i == self.ev_sel
            col = C["yellow"] if sel else MENU_COLOR.get(lane_of.get(e["who"]), C["gray"])
            pygame.draw.polygon(scr, col, [(x, yc - 6), (x + 6, yc), (x, yc + 6), (x - 6, yc)])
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
