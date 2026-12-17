"""Side panel: song info, tabs, lyrics and events lists, ranks."""

import os
import re

import pygame

from . import events as evmod
from .constants import (
    C,
    GAME_H,
    GAME_W,
    MENU_COLOR,
    PANEL_TABS,
    PANEL_W,
    READY,
    TOOLTIPS_EXTRA,
    TOOLTIPS_GAME,
    TOOLTIPS_LYRICS,
    W,
    WHO,
)
from .ui import Field, draw_text_box
from .util import fmt_num


def fmt_time(t):
    return f"{max(0.0, float(t)):.2f}"


def time_problem(v):
    """"" if v is a time in seconds, else what's wrong."""
    try:
        if float(v) < 0:
            return "The time can't be below 0"
    except ValueError:
        return "The time needs a number of seconds (like 12.5)"
    return ""


def lyric_problem(v):
    """"" if a lyric's [N:WORD] squeezes are written right, else what's wrong."""
    if v.count("[") != v.count("]"):
        return "A [ needs its ] (like [3:SMIL])"
    for m in re.finditer(r"\[([^\]]*)\]", v):
        if not re.fullmatch(r"\d+:[^:\[\]]+", m.group(1)):
            return f"[{m.group(1)}] should be a number, a colon and a word, like [3:SMIL]"
    return ""


class PanelMixin:
    @property
    def lyrics(self):
        return self.info.setdefault("lyrics", [])

    def lyric_index_at(self, t):
        idx = -1
        for i, item in enumerate(self.lyrics):
            if item[0] <= t + 1e-6:
                idx = i
            else:
                break
        return idx

    def lyrics_changed(self):
        self.lyrics.sort(key=lambda x: x[0])
        self.info["lyrics_dirty"] = True
        self.info_dirty = True
        for c in self.charts.values():
            c.dirty = True
        self.update_caption()

    def draw_preview(self, x0, y):
        """Small preview of the lyric or event selected in the timeline. Returns the new y."""
        scr = self.screen
        lh = self.line_h()
        if self.sel_kind == "lyric" and 0 <= self.lyr_sel < len(self.lyrics):
            item = self.lyrics[self.lyr_sel]
            t, txt = item[0], item[1]
            cens = item[2] if len(item) > 2 else ""
            self.text(x0 + 6, y, f"LYRIC (Ralsei) at {t:.2f}s", C["yellow"])
            y += lh
            self.text(x0 + 6, y, (txt.replace("-", "") or "(blank: clears lyrics)")[:30], C["white"])
            y += lh
            if cens:
                self.text(x0 + 6, y, ("sings: " + cens)[:30], (255, 150, 220))
                y += lh
            if txt:
                nxt = self.lyrics[self.lyr_sel + 1][0] if self.lyr_sel + 1 < len(self.lyrics) else t + 3
                syl = len(self.lyric_layout(cens if (cens and "-" in cens) else txt)[1])
                nn = len(self.syllable_times(t, nxt))
                ok = nn == syl
                self.text(
                    x0 + 6,
                    y,
                    f"{syl} syllables, {nn} Ralsei notes" + ("  OK" if ok else "  (should match)"),
                    C["lime"] if ok else C["orange"],
                )
                y += lh
            return y + 4
        if self.sel_kind == "event" and 0 <= self.ev_sel < len(self.events):
            e = self.events[self.ev_sel]
            who = e["who"].capitalize()
            self.text(x0 + 6, y, f"EVENT: {who} at {e['t']:.2f}s", C["yellow"])
            y += lh
            self.text(x0 + 6, y, f"{e['prop']} = {e['value']}"[:32], C["white"])
            y += lh
            spr = evmod.resolve_sprite(e["value"]) if e["prop"] in ("sprite_index", "idle", "mid") else None
            if spr and self.sprites.has(spr):
                surf = self.sprites.get(spr, 0, scale=2)
                scale = min(1.0, 96 / surf.get_height(), (PANEL_W - 20) / surf.get_width())
                if scale < 1:
                    surf = pygame.transform.scale(
                        surf, (int(surf.get_width() * scale), int(surf.get_height() * scale))
                    )
                scr.blit(surf, (x0 + (PANEL_W - surf.get_width()) // 2, y + 2))
                y += surf.get_height() + 6
            elif e["prop"] not in evmod.PREVIEW_PROPS or e["who"] not in evmod.PERFORMERS:
                self.text(x0 + 6, y, "(only does something in the game)", C["gray"])
                y += lh
            elif spr is None and e["prop"] in ("sprite_index", "idle", "mid"):
                self.text(x0 + 6, y, "(sprite number: add it to sprite_ids.json)", C["gray"])
                y += lh
            return y + 4
        return y

    def visible_events(self):
        """Indexes of the events shown and edited (not the ones that only run in Chapter 3)."""
        return [i for i, e in enumerate(self.events) if not e.get("off")]

    def draw_event_list(self, x0, y, lh):
        scr = self.screen
        rows = (GAME_H - y - lh - 4) // lh
        vis = self.visible_events()
        cur = -1
        for j, i in enumerate(vis):
            if self.events[i]["t"] <= self.trackpos + 1e-6:
                cur = j
        sel = vis.index(self.ev_sel) if self.ev_sel in vis else 0
        focus = sel if self.events_mode else max(cur, 0)
        first = max(0, min(focus - rows // 2, len(vis) - rows))
        self.ev_rows = vis[first : first + rows]
        if not vis:
            self.text(x0 + 6, y, "No events. K then A to add.", C["gray"])
        for j, i in enumerate(self.ev_rows, start=first):
            e = self.events[i]
            if self.events_mode and i == self.ev_sel:
                pygame.draw.rect(scr, (50, 50, 20), (x0 + 2, y - 1, PANEL_W - 4, lh))
            col = C["yellow"] if j == cur else C["white"]
            val = str(e["value"]).replace("spr_", "")
            label = f"{e['who'][:6]} {e['prop'].replace('sprite_index', 'sprite')} {val}"
            self.text(x0 + 6, y, f"{e['t']:7.2f}", C["gray"])
            tx = x0 + 14 + self.font.size("0000.00")[0]
            surf = self.font.render(label, False, col)
            scr.blit(surf, (tx, y), pygame.Rect(0, 0, x0 + PANEL_W - 4 - tx, surf.get_height()))
            y += lh

    def events_changed(self, keep=None):
        self.events.sort(key=lambda e: e["t"])
        if keep is not None:
            self.ev_sel = self.events.index(keep)
        self.info["events_dirty"] = True
        self.info_dirty = True
        for c in self.charts.values():
            c.dirty = True
        self.update_caption()

    def lyric_form(self, title, text, cens, focus_cens=False, t=None):
        """Lyric + censored lyric (and its time, if t is given) in one in-window box.
        Returns (text, cens), or (text, cens, t) when t was given; None if cancelled."""
        fields = [
            Field(
                "text",
                "Lyric (put - between syllables, e.g. fol-low)",
                text,
                hint="Leave empty for a blank line that clears the lyrics.",
                validate=lambda v, _: lyric_problem(v),
            ),
            Field(
                "cens",
                "Censored version (what Ralsei sings instead, optional)",
                cens,
                hint="[3:SMIL] squeezes a word into 3 letters. Leave empty if he sings it as written.",
                validate=lambda v, _: lyric_problem(v),
            ),
        ]
        if focus_cens:
            fields.reverse()
        if t is not None:
            fields.append(
                Field("t", "Time (seconds)", fmt_time(t), kind="number", validate=lambda v, _: time_problem(v))
            )
        r = self.dialogs.form(title, fields)
        if r is None:
            return None
        text = (r.get("text") or "").strip()
        out = (text, (r.get("cens") or "").strip() if text else "")
        if t is not None:
            out += (round(float(r["t"]), 2),)
        return out

    def sprite_choices(self, who):
        """Sprite folder names for a performer, for the event value list."""
        d = self.cfg.get("sprites_dir") or ""
        cache = self.__dict__.setdefault("_sprite_list", {})
        if d not in cache:
            try:
                cache[d] = sorted(
                    n for n in os.listdir(d) if n.startswith("spr_") and os.path.isdir(os.path.join(d, n))
                )
            except OSError:
                cache[d] = []
        prefix = {"kris": ("spr_kris_",), "susie": ("spr_susie_",), "ralsei": ("spr_ralsei_",)}.get(who, ())
        return [n for n in cache[d] if n.startswith(prefix)]

    def ask_event(self, e):
        """Edit an event in one in-window box: who, what, value (with a sprite list and preview)."""
        sprite_props = ("sprite_index", "idle", "mid")

        def suggest(v):
            if v.get("prop") not in sprite_props:
                return []
            typed = (v.get("value") or "").lower()
            names = self.sprite_choices(v.get("who"))
            return [n for n in names if typed in n.lower()] or names

        def preview(v):
            spr = evmod.resolve_sprite(v.get("value", "")) if v.get("prop") in sprite_props else None
            return self.sprites.get(spr, 0, scale=2) if spr and self.sprites.has(spr) else None

        def kind_of(v):
            return "text" if v.get("prop") in sprite_props else "number"

        def check_value(val, v):
            val = val.strip()
            if v.get("prop") not in sprite_props:
                try:
                    float(val)
                except ValueError:
                    return f"{v.get('prop')} needs a number (like 1, 0.5 or 10)"
                return ""
            if not val:
                return "Pick a sprite from the list"
            if not re.fullmatch(r"[A-Za-z0-9_]+", val):
                return "A sprite name only has letters, numbers and _"
            if val.isdigit() and not evmod.resolve_sprite(val):
                return f"Sprite number {val} isn't known (see sprite_ids.json in the README)"
            names = self.sprite_choices(v.get("who"))
            if names and not val.isdigit():
                full = val if val.startswith("spr_") else None
                hits = [n for n in names if val.lower() in n.lower()]
                if full not in names and not hits and not self.sprites.has(val):
                    return f"No sprite called {val}"
            return ""

        fields = [
            Field("who", "Who", e["who"], kind="choice", options=list(evmod.PERFORMERS)),
            Field(
                "prop",
                "What changes",
                e["prop"],
                kind="choice",
                options=list(evmod.PREVIEW_PROPS),
                hint="sprite_index = pose   mid / idle = Ralsei's singing / resting sprite   "
                "shakeamt = shake   animspeed / image_speed = animation speed",
            ),
            Field(
                "value",
                "Value: a sprite name for poses, a number for shake and speed",
                str(e["value"]),
                suggest=suggest,
                kind_of=kind_of,
                validate=check_value,
            ),
            Field("t", "Time (seconds)", fmt_time(e["t"]), kind="number", validate=lambda v, _: time_problem(v)),
        ]
        r = self.dialogs.form(f"Event at {e['t']:.2f}s", fields, preview=preview)
        if r is None:
            return False
        who, prop, val = r["who"].strip().lower(), r["prop"].strip(), r["value"].strip()
        if who not in evmod.PERFORMERS or prop not in evmod.PREVIEW_PROPS:
            self.dialogs.info(
                "Event",
                "Events can only be for kris, susie or ralsei, and only change\n"
                "sprite_index, mid, idle, shakeamt, animspeed or image_speed.",
            )
            return False
        if prop not in sprite_props:
            val = fmt_num(float(val))
        if (
            prop in sprite_props
            and val
            and not (evmod.resolve_sprite(val) and self.sprites.has(evmod.resolve_sprite(val)))
        ):
            # complete a unique partial name
            hits = [n for n in self.sprite_choices(who) if val.lower() in n.lower()]
            exact = [n for n in hits if n.lower().endswith("_" + val.lower())]
            if len(exact) == 1:
                hits = exact
            if len(hits) == 1:
                val = hits[0]
        if "t" in r:
            e["t"] = round(float(r["t"]), 2)
        e["who"], e["prop"], e["value"] = who, prop, val
        if (
            prop in sprite_props
            and evmod.resolve_sprite(val)
            and not self.sprites.has(evmod.resolve_sprite(val))
        ):
            self.say(f"Note: {val} isn't in your Sprites folder, so it can't be previewed.")
        return True

    def event_key(self, k, shift):
        """Keys while events edit mode is on. Returns True if handled."""
        E = self.events
        if k in (pygame.K_a, pygame.K_DELETE, pygame.K_t, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_RETURN):
            self.push_tl()
        if k == pygame.K_a:
            e = {
                "t": round(self.trackpos, 2),
                "who": WHO[self.instrument].lower(),
                "prop": "sprite_index",
                "value": READY[self.instrument],
                "extra": ["true"],
            }
            if self.ask_event(e):
                E.append(e)
                self.events_changed(e)
            return True
        vis = self.visible_events()
        if not vis:
            return k in (pygame.K_UP, pygame.K_DOWN, pygame.K_DELETE, pygame.K_t, pygame.K_RETURN)
        if self.ev_sel not in vis:
            self.ev_sel = min(vis, key=lambda i: abs(i - self.ev_sel))
        e = E[self.ev_sel]
        j = vis.index(self.ev_sel)
        if k == pygame.K_UP:
            self.ev_sel = vis[max(0, j - 1)]
            self.seek(E[self.ev_sel]["t"])
        elif k == pygame.K_DOWN:
            self.ev_sel = vis[min(len(vis) - 1, j + 1)]
            self.seek(E[self.ev_sel]["t"])
        elif k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if self.ask_event(e):
                self.events_changed(e)
        elif k == pygame.K_DELETE:
            del E[self.ev_sel]
            self.ev_sel = vis[max(0, j - 1)] if j > 0 else 0
            self.events_changed()
        elif k == pygame.K_t:
            e["t"] = round(self.trackpos, 2)
            self.events_changed(e)
        elif k in (pygame.K_LEFT, pygame.K_RIGHT):
            step = 0.1 if shift else 0.01
            e["t"] = round(max(0.0, e["t"] + (step if k == pygame.K_RIGHT else -step)), 2)
            self.events_changed(e)
            self.seek(max(0.0, e["t"]))
        else:
            return False
        return True

    def syllable_times(self, t0, t1):
        """Start times of Ralsei's notes that belong to the lyric line running from t0 to t1."""
        return [n[0] for n in self.charts[2].notes if t0 - 0.1 <= n[0] < t1 - 0.01]

    def snap_lyric_to_ralsei(self, idx):
        """Move a lyric line's start onto Ralsei's first note near it. Returns True if moved."""
        t = self.lyrics[idx][0]
        nxt = self.lyrics[idx + 1][0] if idx + 1 < len(self.lyrics) else t + 10
        cands = [n[0] for n in self.charts[2].notes if t - 0.5 <= n[0] < nxt]
        if not cands or not self.lyrics[idx][1]:
            return False
        best = min(cands, key=lambda c: abs(c - t))
        self.lyrics[idx][0] = round(best, 2)
        return True

    def draw_panel(self):
        scr = self.screen
        x0 = GAME_W
        pygame.draw.rect(scr, (14, 14, 22), (x0, 0, PANEL_W, GAME_H))
        pygame.draw.line(scr, (60, 60, 80), (x0, 0), (x0, GAME_H))
        lh = self.line_h()
        tp = self.trackpos
        seg = self.tempo.segment_at(tp)
        sig = seg[2]
        sigmul = sig % 1 or 1
        y = 4
        status = "PLAYING - pause (Space) to edit" if self.player.playing else "PAUSED - edit in the lanes"
        info = [
            (status, C["lime"] if self.player.playing else C["yellow"]),
            (self.info["name"][:24], C["white"]),
            (f"Time {tp:.3f} / {self.track_length:.1f}", C["red"]),
            (
                f"Bar {self.tempo.bar_count(max(tp, 0))}  BPM {fmt_num(seg[1])}  "
                f"{fmt_num(sig / sigmul)}/{fmt_num(4 / sigmul)}",
                C["red"],
            ),
            (
                f"Note speed {fmt_num(self.song_notespeed())}  (J / click: change)"
                + (
                    f"   zoomed to {int(self.notespeed)}, 0 resets"
                    if self.notespeed != self.song_notespeed()
                    else ""
                ),
                C["white"],
            ),
            (
                (
                    "Difficulty: HARD   (F3 / click: Normal)"
                    if self.diff
                    else "Difficulty: Normal   (F3 / click: Hard)"
                ),
                (255, 160, 64) if self.diff else C["white"],
            ),
            (
                f"Notes S{len(self.charts[1].notes)} K{len(self.charts[0].notes)} R{len(self.charts[2].notes)}",
                C["gray"],
            ),
            (
                "Autoplay ON   F4: Playtest"
                + (f"  {int(self.player.speed * 100)}%" if self.player.speed != 1 else ""),
                C["gray"],
            ),
        ]
        ch = self.chart
        holds = sum(1 for n in ch.notes if n[2] > 0)
        info.append(
            (
                f"Viewing {WHO[self.instrument]}: {len(ch.notes)} notes, {holds} holds",
                MENU_COLOR[self.instrument],
            )
        )
        for line, col in info:
            if line.startswith("Difficulty"):
                self.diff_rect = pygame.Rect(x0, y, PANEL_W, lh)
            elif line.startswith("Note speed"):
                self.speed_rect = pygame.Rect(x0, y, PANEL_W, lh)
            self.text(x0 + 6, y, line, col)
            y += lh
        if self.any_dirty():
            self.text(W - 6, 4, "Unsaved changes (Ctrl+S)", C["red"], "right")
        y += 4
        pygame.draw.line(scr, (60, 60, 80), (x0, y), (W, y))
        y += 4
        if self.sel_kind:
            y = self.draw_preview(x0, y)
            pygame.draw.line(scr, (60, 60, 80), (x0, y), (W, y))
            y += 4

        msg = []
        if self.savecon == 1:
            msg = ["Save this song?", "Z: Yes   X: No"]
        elif self.savecon == 2:
            msg = ["Saved.", "Z/X: OK"]
        elif self.savecon == -1:
            msg = [
                "Load what?",
                "1/Z: Manual save",
                "2: Auto-save",
                "3: Chart in code",
                "5: Browse a file",
                "6: Mod chart folder",
                "4/X: Cancel",
            ]
        elif self.savecon == -2:
            msg = ["Loaded.", "Z/X: OK"]
        if msg:
            for m in msg:
                self.text(x0 + 6, y, m, C["red"])
                y += lh
            y += 4

        # tabs
        self.panel_tabs = []
        tx = x0 + 4
        for page, label in PANEL_TABS:
            w = self.font.size(label)[0] + 14
            r = pygame.Rect(tx, y, w, lh + 4)
            on = page == self.panel_page
            pygame.draw.rect(scr, (60, 60, 96) if on else (26, 26, 40), r)
            pygame.draw.rect(scr, (140, 140, 190) if on else (60, 60, 80), r, 1)
            self.text(r.x + 7, r.y + 2, label, C["white"] if on else C["gray"])
            self.panel_tabs.append((r, page))
            tx += w + 4
        y += lh + 8
        editing = (self.lyrics_mode and self.panel_page == 0) or (self.events_mode and self.panel_page == 4)
        if self.panel_page in (0, 4):
            hint = (
                ("EDIT MODE - " + ("L" if self.panel_page == 0 else "K") + " to stop")
                if editing
                else ("L: edit lyrics" if self.panel_page == 0 else "K: edit events")
            )
            self.text(x0 + 6, y, hint, C["yellow"] if editing else C["gray"])
            y += lh + 2
        self.panel_list_top = y
        if self.panel_page == 0:
            cur = self.lyric_index_at(tp)
            rows = (GAME_H - y - lh - 4) // lh
            focus = self.lyr_sel if self.lyrics_mode else max(cur, 0)
            first = max(0, min(focus - rows // 2, len(self.lyrics) - rows))
            self.panel_first = first
            if not self.lyrics:
                self.text(x0 + 6, y, "No lyrics. L then A to add.", C["gray"])
            for i in range(first, min(len(self.lyrics), first + rows)):
                t, txt = self.lyrics[i][0], self.lyrics[i][1]
                cens = self.lyrics[i][2] if len(self.lyrics[i]) > 2 else ""
                sel = self.lyrics_mode and i == self.lyr_sel
                if sel:
                    pygame.draw.rect(scr, (50, 50, 20), (x0 + 2, y - 1, PANEL_W - 4, lh))
                col = C["yellow"] if i == cur else (C["gray"] if not txt else C["white"])
                self.text(x0 + 6, y, f"{t:7.2f}", C["gray"])
                tx = x0 + 14 + self.font.size("0000.00")[0]
                if self.typecon in (3, 4) and sel:
                    col = C["yellow"] if self.typecon == 3 else (255, 150, 220)
                    if self.typecon == 4:
                        self.text(tx, y, "Ralsei:", col)
                        tx += self.font.size("Ralsei: ")[0]
                    box = pygame.Rect(tx - 6, y - 3, x0 + PANEL_W - tx, lh)
                    draw_text_box(self, box, self.typestring, self.typepos, col)
                    y += lh
                    continue
                label = (txt or "(clear)") + (f"  /  {cens}" if cens else "")
                surf = self.font.render(label, False, col)
                scr.blit(surf, (tx, y), pygame.Rect(0, 0, x0 + PANEL_W - 4 - tx, surf.get_height()))
                y += lh
        elif self.panel_page == 4:
            self.draw_event_list(x0, y, lh)
        elif self.panel_page == 5:
            self.draw_ranks_page(x0, y, lh)
        else:
            lines = {1: TOOLTIPS_GAME, 2: TOOLTIPS_EXTRA, 3: TOOLTIPS_LYRICS}[self.panel_page]
            for ln in lines:
                self.text(x0 + 6, y, ln, C["red"])
                y += lh

    def draw_ranks_page(self, x0, y, lh):
        """Ranks tab: the score each rank needs, the rank reached so far, and the best possible."""
        ranks = self.song_ranks()
        tp = max(self.trackpos, 0.0)
        sc = self.score_at(tp)
        best = self.score_at(1e9)["max"]
        own = bool(self.info.get("ranks"))
        self.text(x0 + 6, y, "R or click here: edit the ranks", C["yellow"])
        self.ranks_rect = pygame.Rect(x0, y, PANEL_W, lh * 9)
        y += lh + 4
        if not ranks:
            self.text(x0 + 6, y, "Ranks not set (exports use the mods' defaults)", C["gray"])
            return
        now = self.rank_for(sc["score"], ranks)
        top = self.rank_for(best, ranks)
        for k, v in zip("TSABC", reversed(ranks)):
            col = C["yellow"] if k == now else (C["white"] if best >= v else C["gray"])
            self.text(x0 + 6, y, f"{k}", col)
            self.text(x0 + 40, y, f"{v:,}", col)
            if best < v:
                self.text(x0 + 160, y, "out of reach (chart max below it)", C["red"])
            y += lh
        self.text(x0 + 6, y, "F   below C", C["yellow"] if now == "F" else C["gray"])
        y += lh + 4
        self.text(x0 + 6, y, f"Score now {sc['score']:,}  Rank {now}", C["white"])
        y += lh
        self.text(x0 + 6, y, f"Best possible {best:,}  Rank {top}  (Kris, all perfect)", C["gray"])
        y += lh
        self.text(x0 + 6, y, "Song's own ranks" if own else "Base game's ranks", C["gray"])

    def panel_click(self, mx, my, button):
        r = getattr(self, "speed_rect", None)
        if r and r.collidepoint(mx, my) and button == 1:
            self.edit_notespeed()
            return
        r = getattr(self, "diff_rect", None)
        if r and r.collidepoint(mx, my) and button == 1:
            self.set_difficulty(1 - self.diff)
            return
        for r, page in getattr(self, "panel_tabs", []):
            if r.collidepoint(mx, my) and button == 1:
                self.set_panel_page(page)
                return
        if self.panel_page == 5 and button == 1:
            r = getattr(self, "ranks_rect", None)
            if r and r.collidepoint(mx, my):
                self.edit_ranks()
            return
        if self.panel_page == 4 and button == 1:
            top = getattr(self, "panel_list_top", 0)
            rows = getattr(self, "ev_rows", [])
            j = (my - top) // self.line_h()
            if my >= top and 0 <= j < len(rows):
                self.ev_sel = rows[j]
                self.seek(self.events[rows[j]]["t"])
            return
        if self.panel_page != 0 or button != 1:
            return
        top = getattr(self, "panel_list_top", 0)
        if my < top:
            return
        i = getattr(self, "panel_first", 0) + (my - top) // self.line_h()
        if 0 <= i < len(self.lyrics):
            self.lyr_sel = i
            self.seek(self.lyrics[i][0])

    def set_panel_page(self, page):
        self.panel_page = page
        if page != 0:
            self.lyrics_mode = False
        if page != 4:
            self.events_mode = False

    def lyric_key(self, k, shift):
        """Keys while lyrics edit mode is on. Returns True if handled."""
        L = self.lyrics
        if k in (pygame.K_a, pygame.K_DELETE, pygame.K_t, pygame.K_m, pygame.K_LEFT, pygame.K_RIGHT):
            self.push_tl()
        if k == pygame.K_a:
            t = round(self.trackpos, 2)
            L.append([t, "", ""])
            self.lyrics_changed()
            self.lyr_sel = next(i for i, x in enumerate(L) if x[0] == t and x[1] == "")
            if not shift:
                self.typecon, self.typestring = 3, ""
                self.typepos = None
                pygame.key.start_text_input()
            return True
        if not L:
            return k in (pygame.K_UP, pygame.K_DOWN, pygame.K_DELETE, pygame.K_t, pygame.K_RETURN)
        self.lyr_sel = max(0, min(self.lyr_sel, len(L) - 1))
        if k == pygame.K_UP:
            self.lyr_sel = max(0, self.lyr_sel - 1)
            self.seek(L[self.lyr_sel][0])
        elif k == pygame.K_DOWN:
            self.lyr_sel = min(len(L) - 1, self.lyr_sel + 1)
            self.seek(L[self.lyr_sel][0])
        elif k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.typecon, self.typestring = 3, L[self.lyr_sel][1]
            self.typepos = None
            pygame.key.start_text_input()
        elif k == pygame.K_c:
            item = L[self.lyr_sel]
            self.typecon, self.typestring = 4, (item[2] if len(item) > 2 else "")
            self.typepos = None
            pygame.key.start_text_input()
        elif k == pygame.K_DELETE:
            del L[self.lyr_sel]
            self.lyr_sel = max(0, self.lyr_sel - 1)
            self.lyrics_changed()
        elif k == pygame.K_m:
            item = L[self.lyr_sel]
            if shift:
                n = sum(self.snap_lyric_to_ralsei(i) for i in range(len(L)))
                self.say(f"Snapped {n} lyric lines to Ralsei's notes.")
            else:
                self.say(
                    "Snapped to Ralsei's note."
                    if self.snap_lyric_to_ralsei(self.lyr_sel)
                    else "No Ralsei note near this line."
                )
            self.lyrics_changed()
            self.lyr_sel = L.index(item)
        elif k == pygame.K_t:
            item = L[self.lyr_sel]
            item[0] = round(self.trackpos, 2)
            self.lyrics_changed()
            self.lyr_sel = L.index(item)
        elif k in (pygame.K_LEFT, pygame.K_RIGHT):
            item = L[self.lyr_sel]
            step = 0.1 if shift else 0.01
            item[0] = round(max(0.0, item[0] + (step if k == pygame.K_RIGHT else -step)), 2)
            self.lyrics_changed()
            self.lyr_sel = L.index(item)
            self.seek(item[0])
        else:
            return False
        return True

    def song_notespeed(self):
        return float(self.info.get("notespeed") or 120)

    def edit_notespeed(self):
        """How fast notes scroll in the game for this song (pixels a second). Saved in ERS (line 5)
        and NEO ("Note speed"). The editor's own zoom (- and =) is separate."""
        v = self.dialogs.ask_float(
            "Note speed", "Note speed in the game (base songs use 60 to 150)", fmt_num(self.song_notespeed())
        )
        if v is None:
            return
        if not 15 <= v <= 600:
            self.dialogs.info("Note speed", "Pick a note speed between 15 and 600.")
            return
        self.info["notespeed"] = v
        self.notespeed = v
        self.info_dirty = True
        for c in self.charts.values():
            c.dirty = True
        self.say(f"Note speed {fmt_num(v)}")

    def edit_ranks(self):
        cur = self.song_ranks() or [0, 0, 0, 0, 0]
        best = self.score_at(1e9)["max"]
        fields = [Field(k, f"{k} rank: score needed", str(v), kind="int") for k, v in zip("CBAST", cur)]
        r = self.dialogs.form(
            "Ranks (below C is F)",
            fields,
            note=f"Best possible score (Kris, every note perfect): {best:,}. Each rank needs at least the one before it.",
        )
        if r is None:
            return
        vals = [int(r[k]) for k in "CBAST"]
        if any(b < a for a, b in zip(vals, vals[1:])):
            self.dialogs.info(
                "Ranks",
                "Each rank has to need at least as much score as the one before it (C <= B <= A <= S <= T).",
            )
            return
        self.info["ranks"] = vals
        self.info_dirty = True
        for c in self.charts.values():
            c.dirty = True
        self.say("Ranks updated: " + "  ".join(f"{k} {v:,}" for k, v in zip("CBAST", vals)))
