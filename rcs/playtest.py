"""F4 playtest, run like the game's own: a 3 2 1 countdown, the song from the start with Kris
in your hands, and the CONCERT RESULTS screen at the end."""

import time

import pygame

from .constants import C, GAME_H, GAME_W, H, PT_KEYS, PT_WINDOWS, W
from .results import Countdown, Results
from .util import merge

HURT_RED = (189, 15, 23)  # spotlight_color[1], #BD0F17
CANCEL_TIME = 15  # frames of holding C before the playtest quits (obj_minigame_quit_ui)
INVINCIBLE = 60  # frames after a hurt in which misses make no sound (invc)
FAME_MAX = 12000


class PlaytestMixin:
    def ask_playtest(self):
        """F4: ask first, like choosing a song in the game."""
        if not self.charts[0].notes:
            self.say("Kris has no notes to playtest yet")
            return
        if self.dialogs.yes_no("Playtest", "Playtest Kris's chart?"):
            self.start_playtest()

    def start_playtest(self, countdown=True):
        """Play Kris's chart yourself while Susie and Ralsei autoplay. The screen goes black for
        a 3 2 1 countdown, then the song plays from the beginning."""
        inst = 0
        notes = self.charts[inst].notes
        if not notes:
            self.say("Kris has no notes to playtest yet")
            return
        if self.player.playing:
            self.player.pause()
        self.charts[inst].sort()
        self.pt = {
            "zoom": self.notespeed,
            "inst": inst,
            "state": {},
            "held": {},
            "keys": set(),
            "combo": 0,
            "max_combo": 0,
            "counts": {"PERFECT": 0, "GOOD": 0, "OK": 0, "MISS": 0, "DROPPED": 0},
            "points": 0,
            "scan": 0,
            "return_pos": self.trackpos,
            "stem": self.player.stem_on,
            "anim": [],  # your presses as notes, for Kris's poses
            "anim_hold": {},
            "phase": "countdown",
            "frac": 0.0,  # part of a game frame (30 a second) not stepped yet
            "invc": 0,  # frames left without the hurt sound
            "miss_timer": 0,  # red glow on a hurt, 10 frames
            "shake": 0,  # Kris shakes on a hurt
            "hurt_flash": 0,  # the chart flashes red: full for 6 frames, then fades over 6
            "fame": 6000,  # the crowd meter that colours the side spotlights
            "cancel": 0,  # frames C has been held
            "lerp": 0.0,  # "Hold C : Quit" sliding in
            "button_alpha": 9.0,  # the Z / X labels under Kris's lane, fading out
            "z": False,
            "any": False,
        }
        self.notespeed = self.song_notespeed()  # notes scroll like they will in the game
        self.drag = None
        self.hit_timers = {i: [0.0, 0.0, 0.0] for i in (0, 1, 2)}
        self.player.set_stem(True)
        self.seek(0.0)
        self.pt["screen"] = Countdown(self)
        if not countdown:
            self.pt_begin_song()

    def pt_begin_song(self):
        pt = self.pt
        pt["phase"] = "play"
        pt["screen"] = None
        self.seek(0.0)
        self.player.loop = False
        self.player.play(self.count_in_start(0.0))

    def pt_show_results(self):
        pt = self.pt
        if self.player.playing:
            self.player.pause()
        c = pt["counts"]
        notes = [n for n in self.charts[pt["inst"]].notes if n[1] != 2]
        pt["end_pos"] = self.trackpos
        pt["end_t0"] = time.perf_counter()
        pt["phase"] = "results"
        pt["screen"] = Results(
            self,
            missed=c["MISS"] + c["DROPPED"],
            normal=c["GOOD"] + c["OK"],
            gold=c["PERFECT"],
            max_combo=pt["max_combo"],
            max_note=len(notes),
            score=pt["points"],
            ranks=self.song_ranks(),
        )

    def stop_playtest(self):
        pt = self.pt
        if pt is None:
            return
        if self.player.playing:
            self.player.pause()
        self.stop_music()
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
        return 100.0 * sum(c[k] * p for _, k, p in PT_WINDOWS) / (100 * judged) if judged else 100.0

    def pt_now(self):
        return self.player.position() - self.offset() if self.player.playing else self.trackpos

    def playtest_event(self, e):
        pt = self.pt
        if e.type == pygame.KEYDOWN:
            k = e.key
            if k == pygame.K_ESCAPE:
                self.stop_playtest()
                return
            pt["any"] = True
            if k in (pygame.K_z, pygame.K_RETURN):
                pt["z"] = True
            if pt["phase"] == "play" and k in PT_KEYS and self.player.playing:
                self.pt_press(PT_KEYS[k])
        elif e.type == pygame.KEYUP and e.key in PT_KEYS and pt["phase"] == "play":
            self.pt_release(PT_KEYS[e.key])

    def pt_judge(self, label, points, hold=0):
        pt = self.pt
        pt["counts"][label] += 1
        pt["points"] += points + hold
        if points > 0:
            pt["fame"] = min(FAME_MAX, pt["fame"] + (100 if points >= 100 else (60 if pt["fame"] < 5950 else 50)))
            pt["combo"] += 1
            pt["max_combo"] = max(pt["max_combo"], pt["combo"])
        else:
            self.pt_hurt()
        if pt["inst"] == 0:
            self.player.set_stem(points > 0)  # a miss mutes the guitar stem

    def pt_hurt(self):
        """A miss: the combo resets every time, but the hurt sound, red glow and shake only come
        when Kris isn't still invincible from the last one (2 seconds)."""
        pt = self.pt
        pt["combo"] = 0
        if pt["invc"] <= 0:
            self.play_sfx("snd_hurt1", volume=0.6, pitch=0.9)
            pt["fame"] = max(0, pt["fame"] - (100 if pt["fame"] <= 2000 else 200) * 5)
            pt["miss_timer"] = 10
            pt["hurt_flash"] = 12
            pt["shake"] = 10
            pt["invc"] = INVINCIBLE

    def hold_points(self, n):
        bar = self.tempo.meter_at(n[0]) or 1.0
        return int((n[2] - n[0]) / bar * 40) * 10 + 50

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
            pt["points"] += self.hold_points(n)

    def playtest_update(self):
        pt = self.pt
        dt = getattr(self, "_dt", 1 / 60)
        pt["frac"] += dt * 30
        steps = int(pt["frac"])
        pt["frac"] -= steps
        c_held = bool(pygame.key.get_pressed()[pygame.K_c])
        for _ in range(min(steps, 10)):
            self.pt_frame(c_held)
            if self.pt is None:
                return
            pt["z"] = pt["any"] = False  # a key press counts for one frame
        if pt["phase"] == "play":
            self.pt_play_update()

    def pt_frame(self, c_held):
        """One game frame (1/30 s)."""
        pt = self.pt
        scr = pt.get("screen")
        if pt["phase"] == "countdown":
            scr.step()
            if scr.done:
                self.pt_begin_song()
            return
        if pt["phase"] == "results":
            scr.step(pt["z"], c_held, pt["any"])
            if scr.finished:
                self.stop_playtest()
                self.fade_in = 1.0  # the editor fades back in from black
            return
        # playing
        if pt["miss_timer"] > 0:
            pt["miss_timer"] -= 1
        if pt["invc"] > 0:
            pt["invc"] -= 1
            pt["hurt_flash"] -= 1
        if pt["shake"] > 0:
            pt["shake"] -= 2
        pt["lerp"] = min(1.0, pt["lerp"] + 0.1)
        pt["button_alpha"] = max(0.0, pt["button_alpha"] - 0.05)
        pt["cancel"] = pt["cancel"] + 1 if c_held else 0
        if pt["cancel"] >= CANCEL_TIME:
            self.stop_playtest()

    def pt_play_update(self):
        pt = self.pt
        inst = pt["inst"]
        notes = self.charts[inst].notes
        tp = self.trackpos
        for a, end in pt["anim_hold"].values():  # Kris holds his pose while you hold the note
            a[2] = max(a[2], min(tp, end))
        for lane, i in list(pt["held"].items()):
            if tp >= notes[i][2]:
                pt["state"][i] = "hit"
                pt["points"] += self.hold_points(notes[i])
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
        if not self.player.playing:  # nothing pauses a playtest, so the song has ended
            self.pt_show_results()

    # ------------------------------------------------------------------ drawing
    def pt_lane_flash(self, inst):
        """0..1: how red the playtested chart is (hurt_flash 12 -> 0, full until it drops below 6)."""
        pt = self.pt
        if pt is None or inst != pt["inst"] or pt["invc"] <= 0:
            return 0.0
        return max(0.0, min(1.0, pt["hurt_flash"] / 6))

    def pt_hurt_frame(self):
        """Kris's head icon shows frame 5 (hurt) right after a hurt and while the chart flashes."""
        pt = self.pt
        if pt is None:
            return 0
        return 5 if pt["invc"] > INVINCIBLE - 10 or self.pt_lane_flash(pt["inst"]) > 0 else 0

    def pt_shake(self, inst):
        pt = self.pt
        if pt is None or inst != pt["inst"] or pt["shake"] <= 0:
            return 0
        return pt["shake"] * (1 if pt["shake"] % 4 < 2 else -1)

    def draw_miss_glow(self):
        """On a hurt: the stage glows red (spr_rhythmgame_bg_mask, added) at miss_timer / 20."""
        pt = self.pt
        if pt is None or pt["miss_timer"] <= 0:
            return
        a = pt["miss_timer"] / 20
        col = tuple(int(c * a) for c in HURT_RED)
        mask = self.sprites.get("spr_rhythmgame_bg_mask", 0, color=col)
        if mask is not None:
            self.screen.blit(mask, (0, 100), special_flags=pygame.BLEND_RGB_ADD)
        else:
            self.screen.fill(col, (0, 100, GAME_W, GAME_H - 100), special_flags=pygame.BLEND_RGB_ADD)

    def draw_miss_spots(self):
        """And six red spotlights (frame 6) down both sides of the screen."""
        pt = self.pt
        if pt is None or pt["miss_timer"] <= 0:
            return
        a = pt["miss_timer"] / 20
        col = tuple(int(c * a) for c in HURT_RED)
        spot = self.sprites.get("spr_rhythmgame_spotlight", 6, color=col)
        if spot is None:
            return
        flip = pygame.transform.flip(spot, True, False)
        ystart = 116
        for y in (ystart - 50, ystart + 30, ystart + 110):
            self.screen.blit(spot, (16, y), special_flags=pygame.BLEND_RGB_ADD)
            self.screen.blit(flip, (GAME_W - 16 - flip.get_width(), y), special_flags=pygame.BLEND_RGB_ADD)

    def draw_pt_buttons(self):
        """draw_rhythm_buttons: the Z and X key names beside Kris's hit line, yellow while pressed,
        fading out a few seconds in."""
        pt = self.pt
        a = min(1.0, pt["button_alpha"])
        if a <= 0:
            return
        tm = self.hit_timers[pt["inst"]]
        for lane, name, x, align in ((0, "[Z]", 320 - 80 + 34, "right"), (1, "[X]", 320 + 82 - 34, "left")):
            played = tm[lane] > 0
            col = C["yellow"] if played else C["white"]
            surf = pygame.Surface((160, 60), pygame.SRCALPHA)
            real, self.screen = self.screen, surf
            try:
                self.text_outlined(80, 10, name, col, "center", scale=2)
            finally:
                self.screen = real
            surf.set_alpha(int(255 * a))
            w = self.font.size(name)[0] * 2
            left = x - w if align == "right" else x
            self.screen.blit(surf, (left - 80 + w // 2, 240 - 16 + 2 * played - 10))

    def draw_quit_ui(self):
        """'Hold [C] : Quit' in the bottom corner, going red as you hold it, with the timer ring."""
        pt = self.pt
        eased = 1 - (1 - pt["lerp"]) ** 3
        x = round(720 - 210 - eased * 100)
        y = 380 + 28 * 2
        red = min(1.0, pt["cancel"] / (CANCEL_TIME * 1.2))
        col = merge(C["white"], C["red"], red)
        s = "Hold [C] : Quit"
        surf = self.font.render(s, False, col)
        surf = pygame.transform.scale_by(surf, 2)
        w = surf.get_width()
        self.text_outlined(x, y, s, col, "right", scale=2)
        if pt["cancel"] > 0:
            frame = 0 if pt["cancel"] >= CANCEL_TIME else int(28 - pt["cancel"] / CANCEL_TIME * 29)
            ring = self.sprites.get("spr_quiz_hud_timer", max(0, frame), color=col, scale=2)
            if ring is not None:
                ring = ring.copy()
                ring.set_alpha(int(255 * min(1.0, pt["cancel"] / 8)))
                self.screen.blit(ring, (x - w - 36, y + 3))

    def draw_playtest(self):
        """Just the game, scaled up: no editor and no side text."""
        scr = self.screen
        pt = self.pt
        game = pygame.Surface((GAME_W, GAME_H))
        if pt["phase"] == "play":
            self.draw_editor()
            game.blit(scr.subsurface((0, 0, GAME_W, GAME_H)), (0, 0))
            real, self.screen = self.screen, game
            try:
                self.draw_pt_buttons()
                self.draw_quit_ui()
            finally:
                self.screen = real
        elif pt["phase"] == "results":
            # the stage stays behind the board until the board covers it
            if pt["screen"].con == 0:
                self.draw_editor()
                game.blit(scr.subsurface((0, 0, GAME_W, GAME_H)), (0, 0))
            pt["screen"].draw(game)
        else:
            pt["screen"].draw(game)
        scr.fill(C["black"])
        gw, gh = GAME_W * H // GAME_H, H
        scr.blit(pygame.transform.scale(game, (gw, gh)), ((W - gw) // 2, 0))
