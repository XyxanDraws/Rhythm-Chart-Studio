"""F4 playtest: you play Kris, Susie and Ralsei play themselves."""

import time

import pygame

from .constants import BOTTOM_Y, C, GAME_H, GAME_W, H, LANE_X, MENU_COLOR, PT_KEYS, PT_WINDOWS, W, WHO


class PlaytestMixin:
    def start_playtest(self):
        """Play Kris's chart yourself while Susie and Ralsei autoplay.
        Only the game view is shown (no timeline, panel or editor bar)."""
        inst = 0
        notes = self.charts[inst].notes
        if not notes:
            self.say("Kris has no notes to playtest yet")
            return
        if self.player.playing:
            self.player.pause()
        self.charts[inst].sort()
        tp = self.trackpos
        if tp >= self.track_length - 1 or tp < 0.01:
            tp = 0.0
        meter = 60.0 / self.tempo.bpm_at(tp) * 4
        start = max(0.0, tp - meter)  # one bar of lead-in
        state = {i: "skip" for i, n in enumerate(notes) if n[0] < start + 0.05 and start > 0}
        self.pt = {
            "zoom": self.notespeed,
            "inst": inst,
            "state": state,
            "held": {},
            "keys": set(),
            "combo": 0,
            "max_combo": 0,
            "counts": {"PERFECT": 0, "GOOD": 0, "OK": 0, "MISS": 0, "DROPPED": 0},
            "points": 0,
            "judge": ("", 0.0),
            "scan": 0,
            "return_pos": self.trackpos,
            "done": False,
            "stem": self.player.stem_on,
            "anim": [],  # your presses as notes, for Kris's poses
            "anim_hold": {},
        }
        self.notespeed = self.song_notespeed()  # notes scroll like they will in the game
        self.drag = None
        self.hit_timers = {i: [0.0, 0.0, 0.0] for i in (0, 1, 2)}
        self.player.set_stem(True)
        self.seek(start)
        self.player.loop = False
        self.player.play(self.count_in_start(start))

    def stop_playtest(self):
        pt = self.pt
        if pt is None:
            return
        if self.player.playing:
            self.player.pause()
        self.player.loop = True
        self.player.set_stem(pt["stem"])
        c = pt["counts"]
        self.notespeed = pt["zoom"]
        self.pt = None
        self.seek(pt["return_pos"])
        self.say(
            f"Playtest: {self.playtest_accuracy(pt):.1f}%  Perfect {c['PERFECT']}  Good {c['GOOD']}  "
            f"OK {c['OK']}  Miss {c['MISS'] + c['DROPPED']}  Max combo {pt['max_combo']}"
        )

    def playtest_accuracy(self, pt):
        c = pt["counts"]
        judged = sum(c.values())
        return 100.0 * pt["points"] / (100 * judged) if judged else 100.0

    def pt_now(self):
        return self.player.position() - self.offset() if self.player.playing else self.trackpos

    def playtest_event(self, e):
        pt = self.pt
        if e.type == pygame.KEYDOWN:
            k = e.key
            if k in (pygame.K_ESCAPE, pygame.K_F4):
                self.stop_playtest()
            elif k in (pygame.K_SPACE, pygame.K_p) and not pt["done"]:
                if self.player.playing:
                    self.player.pause()
                    for lane in list(pt["keys"]):
                        self.pt_release(lane)
                else:
                    self.player.play(self.trackpos)
            elif k == pygame.K_r:
                back = pt["return_pos"]
                self.stop_playtest()
                self.seek(back)
                self.start_playtest()
            elif k in PT_KEYS and self.player.playing:
                self.pt_press(PT_KEYS[k])
        elif e.type == pygame.KEYUP and e.key in PT_KEYS:
            self.pt_release(PT_KEYS[e.key])

    def pt_judge(self, label, points):
        pt = self.pt
        pt["counts"][label] += 1
        pt["points"] += points
        pt["judge"] = (label, time.time())
        if points > 0:
            pt["combo"] += 1
            pt["max_combo"] = max(pt["max_combo"], pt["combo"])
        else:
            pt["combo"] = 0
        if pt["inst"] == 0:
            self.player.set_stem(points > 0)  # a miss mutes the guitar stem

    def pt_press(self, lane):
        pt = self.pt
        inst = pt["inst"]
        if inst == 0 and lane == 2:
            return
        tp = self.pt_now()
        pt["keys"].add(lane)
        self.hit_timers[inst][lane] = 5
        self.hit_cool[inst][lane] = False
        best = None
        for i, n in enumerate(self.charts[inst].notes):
            if n[0] - tp > PT_WINDOWS[-1][0]:
                break
            if n[1] == lane and i not in pt["state"] and abs(n[0] - tp) <= PT_WINDOWS[-1][0]:
                best = i
                break
        flag = self.charts[inst].notes[best][3] if best is not None else 0
        pt["anim"].append([tp, lane, tp, flag])
        if best is None:
            return
        n = self.charts[inst].notes[best]
        d = abs(n[0] - tp)
        label, points = next((lb, pts) for w, lb, pts in PT_WINDOWS if d <= w)
        self.hit_cool[inst][lane] = points >= 100
        if n[2] > n[0]:
            pt["state"][best] = "held"
            pt["held"][lane] = best
            pt["anim_hold"][lane] = (pt["anim"][-1], n[2])
        else:
            pt["state"][best] = "hit"
        self.pt_judge(label, points)

    def pt_release(self, lane):
        pt = self.pt
        pt["keys"].discard(lane)
        pt["anim_hold"].pop(lane, None)
        i = pt["held"].pop(lane, None)
        if i is None:
            return
        n = self.charts[pt["inst"]].notes[i]
        if self.pt_now() < n[2] - 0.12:
            pt["state"][i] = "broken"
            self.pt_judge("DROPPED", 0)
        else:
            pt["state"][i] = "hit"

    def playtest_update(self):
        pt = self.pt
        inst = pt["inst"]
        notes = self.charts[inst].notes
        tp = self.trackpos
        for a, end in pt["anim_hold"].values():  # Kris holds his pose while you hold the note
            a[2] = max(a[2], min(tp, end))
        for lane, i in list(pt["held"].items()):
            if tp >= notes[i][2]:
                pt["state"][i] = "hit"
                del pt["held"][lane]
            else:
                if self.hit_timers[inst][lane] <= 1:
                    self.hit_timers[inst][lane] = 3 + 30 * getattr(self, "_dt", 1 / 60)
        while pt["scan"] < len(notes) and notes[pt["scan"]][0] < tp - PT_WINDOWS[-1][0]:
            i = pt["scan"]
            if i not in pt["state"] and not (inst == 0 and notes[i][1] == 2):
                pt["state"][i] = "miss"
                self.pt_judge("MISS", 0)
            pt["scan"] += 1
        if not self.player.playing and tp >= self.track_length - 0.1:
            pt["done"] = True

    def draw_playtest(self):
        """Just the game: stage, performers, the three charts and the lyric line, scaled up."""
        scr = self.screen
        self.draw_editor()
        game = scr.subsurface((0, 0, GAME_W, GAME_H)).copy()
        scr.fill(C["black"])
        gw, gh = GAME_W * H // GAME_H, H
        gx = (W - gw) // 2
        scr.blit(pygame.transform.scale(game, (gw, gh)), (gx, 0))
        pt = self.pt
        lh = self.line_h()
        # left column: score; right column: keys
        x0 = 12
        acc = self.playtest_accuracy(pt)
        rows = [
            (f"PLAYTEST - {WHO[pt['inst']].upper()}", MENU_COLOR[pt["inst"]]),
            (f"Accuracy {acc:.1f}%", C["white"]),
            (f"Combo {pt['combo']}", C["white"]),
            (f"Max combo {pt['max_combo']}", C["gray"]),
        ]
        for lb in ("PERFECT", "GOOD", "OK", "MISS", "DROPPED"):
            rows.append((f"{lb.capitalize()} {pt['counts'][lb]}", C["gray"]))
        for i, (t, c) in enumerate(rows):
            self.text(x0, 12 + i * (lh + 4), t, c)
        keys = "Z / X"
        help_rows = [f"{keys}: play", "Space: pause", "R: restart", "Esc: back to editor"]
        for i, t in enumerate(help_rows):
            self.text(W - 12, 12 + i * (lh + 4), t, C["gray"], "right")
        label, when = pt["judge"]
        if label and time.time() - when < 0.6:
            col = {"PERFECT": C["yellow"], "GOOD": C["lime"], "OK": C["white"]}.get(label, C["red"])
            cx = gx + LANE_X[pt["inst"]] * gw // GAME_W
            self.text(cx, int((BOTTOM_Y + 60) * gh / GAME_H), label, col, "center")
        if not self.player.playing:
            msg = "FINISHED - Esc: back to editor   R: again" if pt["done"] else "PAUSED - Space: resume"
            self.text(W // 2, H // 2, msg, C["yellow"], "center")
