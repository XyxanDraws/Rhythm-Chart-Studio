"""After a playtest: the countdown before it and the CONCERT RESULTS screen after it,
following obj_dw_countdown and obj_minigame_evaluation (the rhythm game's replay board).
Both run in game frames (30 a second) and draw on a 640x480 page."""

import math
import os
import sys

import pygame

from . import config

from .util import merge

SHADOW = (6, 11, 60)  # #060B3C
PINK = (255, 51, 150)  # #FF3396
YELLOW = (255, 255, 0)
WHITE = (255, 255, 255)
DEFAULT_RANKS = [14500, 18000, 22000, 25000, 28000]
FADE_FRAMES = 20


def ease_out_bounce(t, b, c, d):
    t = min(max(t / d, 0.0), 1.0)
    if t < 1 / 2.75:
        v = 7.5625 * t * t
    elif t < 2 / 2.75:
        t -= 1.5 / 2.75
        v = 7.5625 * t * t + 0.75
    elif t < 2.5 / 2.75:
        t -= 2.25 / 2.75
        v = 7.5625 * t * t + 0.9375
    else:
        t -= 2.625 / 2.75
        v = 7.5625 * t * t + 0.984375
    return b + c * v


_FONTS = {}


def results_font(size):
    """Press Start 2P (fonts/), the results board's pixel font; None if it's missing."""
    if size not in _FONTS:
        _FONTS[size] = None
        for d in (config.app_dir(), getattr(sys, "_MEIPASS", ""), os.path.join(os.path.dirname(__file__), "..")):
            p = os.path.join(d, "fonts", "PressStart2P-Regular.ttf")
            if d and os.path.exists(p):
                try:
                    _FONTS[size] = pygame.font.Font(p, size)
                    break
                except (pygame.error, OSError):
                    pass
    return _FONTS[size]


class Countdown:
    """Black screen, then 3 2 1: an orchestra hit each second (pitch rising by 1/16), a bell at 0,
    and one more second of black before the song starts."""

    def __init__(self, app):
        self.app = app
        self.timer = 0
        self.text = 3
        self.pitch = 1
        self.counting = True
        self.wait = 0
        self.done = False
        app.play_sfx("snd_orchhit")

    def step(self):
        if self.counting:
            self.timer += 1
            if self.timer % 30 == 0:
                self.text -= 1
                if self.text <= 0:
                    self.app.play_sfx("snd_bell")
                    self.counting = False
                    self.wait = 30
                else:
                    self.app.play_sfx("snd_orchhit", pitch=1 + self.pitch / 16)
                    self.pitch += 1
        else:
            self.wait -= 1
            if self.wait <= 0:
                self.done = True

    def draw(self, page):
        page.fill((0, 0, 0))
        if self.counting:
            s = self.app.font.render(str(self.text), False, WHITE)
            s = pygame.transform.scale_by(s, 6)
            page.blit(s, (320 - s.get_width() // 2, 240 - 50))


class Results:
    """CONCERT RESULTS: missed / normal / gold notes, longest combo, the score counting up,
    then the rank. Any button afterwards goes back to the editor."""

    def __init__(self, app, missed, normal, gold, max_combo, max_note, score, ranks):
        self.app = app
        self.missed, self.normal, self.gold = missed, normal, gold
        self.max_combo, self.max_note = max_combo, max_note
        self.score = int(score)
        self.ranks = ranks or DEFAULT_RANKS
        self.con = 0
        self.timer = 0
        self.rtimer = 0
        self.star = 0.0
        self.bg_x_extra = 0
        self.bg_y = -640
        self.bg_speed, self.bg_speed_y = 1, 1
        self.bouncebuff = self.bouncecount = 0
        self.shake = 0
        self.cur = 0
        self.gradecon = 0.0
        self.delays = []  # [frames left, action]
        self.grade = ""
        self.madesound = False
        self.music = False
        self.siner = 0.0
        self.leaving = 0  # frames of fading to black after a button press
        self.finished = False  # faded out: back to the editor

    # ---------------------------------------------------------------- logic
    def later(self, frames, fn):
        self.delays.append([frames, fn])

    def set_grade(self):
        s, r = self.cur, self.ranks
        if s == 0:
            self.grade, snd = "NO RANK", ("snd_splat",)
        elif s < r[0]:
            self.grade, snd = "Z-RANK", ("snd_splat",)
        elif s < r[1]:
            self.grade, snd = "C-RANK", ("snd_splat",)
        elif s < r[2]:
            self.grade, snd = "B-RANK", ("snd_coin",)
        elif s < r[3]:
            self.grade, snd = "A-RANK", ("snd_coin",)
        elif s < r[4]:
            self.grade, snd = "S-RANK", ("snd_punchmed", "snd_applause_single")
        else:
            self.grade, snd = "T-RANK", ("snd_punchmed", "snd_applause_single")
        for n in snd:
            self.app.play_sfx(n)
        self.madesound = True

    def skip(self, a, b, z, c):
        """rcheckskip: hold C or press Z to jump to the next line."""
        if (a + 5 < self.rtimer < b - 1 and c) or (a + 1 < self.rtimer < b - 1 and z):
            self.rtimer = b - 1

    def step(self, z, c, anykey):
        """One game frame. z: Z pressed this frame, c: C held, anykey: any button pressed."""
        app = self.app
        if self.leaving:
            # the board keeps scrolling while it fades out
            self.leaving += 1
            if self.leaving > FADE_FRAMES:
                self.finished = True
            self.star += 0.5
            self.siner += 0.3
            self.bg_speed -= 3
            self.bg_speed_y += 3
            return
        for d in list(self.delays):
            d[0] -= 1
            if d[0] <= 0:
                self.delays.remove(d)
                d[1]()
        self.star += 0.5
        self.shake = max(0, self.shake - 1)
        if self.con == 0:
            self.timer += 1
            if self.timer > 10 and c:
                self.timer = 60
            self.bg_y = ease_out_bounce(self.timer, -640, 640, 60)
            self.bg_x_extra -= 3
            self.bouncebuff -= 1
            if self.bg_y > -6:
                if self.bouncebuff <= 0:
                    self.bouncecount += 1
                    app.play_sfx("snd_impact", volume=max(0.0, 1 - self.bouncecount / 8))
                self.bouncebuff = 3
            if self.timer >= 60:
                self.con, self.timer = 0.5, 0
                self.bg_speed -= 20
                self.bg_speed_y -= 8
            return
        self.bg_speed -= 3
        self.bg_speed_y += 3
        if self.bg_speed < -640:
            self.bg_speed += 640
        if self.bg_speed_y > -480:
            self.bg_speed_y -= 480
        if self.con == 0.5:
            self.timer += 1
            if self.timer >= 24:
                self.con, self.timer = 1, 0
            return
        self.rtimer += 1
        r = self.rtimer
        if r == 1:
            app.play_sfx("snd_closet_impact")
            self.shake = 12
        for a, b in ((1, 28), (28, 42), (42, 56), (56, 70), (70, 84), (84, 98), (98, 112)):
            self.skip(a, b, z, c)
        if self.rtimer in (28, 42, 56, 70, 84):
            app.play_sfx("snd_punchmed")
        if self.rtimer > 98 and self.cur < self.score:
            self.cur += 200
            if self.cur % 400 == 0:
                app.play_sfx("snd_bump", restart=True)
            if (c and self.cur > 100) or z:
                self.cur = self.score
            self.cur = min(self.cur, self.score)
        if self.rtimer > 112 and self.cur == self.score and self.gradecon == 0:
            self.gradecon = 0.05
            self.later(1 if c else 14, lambda: setattr(self, "gradecon", 0.1))
        if self.gradecon == 0.1:
            roll, dl = (1, 2) if c else (40, 68)
            self.later(roll, lambda: setattr(self, "gradecon", max(self.gradecon, 1)))
            self.later(dl, lambda: setattr(self, "gradecon", 2))
            self.later(dl + 1, lambda: app.play_sfx("snd_board_text_main_end"))
            app.stop_sfx("snd_applause_single")
            app.play_sfx("snd_drumroll")
            self.gradecon = 0.2
        if self.gradecon >= 1 and not self.madesound:
            self.set_grade()
        if self.gradecon >= 2:
            self.siner += 0.3
            if not self.music:
                self.music = True
                if self.grade in ("Z-RANK", "NO RANK"):
                    app.play_music("tv_changingroom.ogg", 0.7)
                else:
                    app.play_music("nes_intro_extended_part2.ogg", 0.7)
                    app.play_sfx("snd_crowd_cheer_single")
            elif anykey:
                self.leaving = 1
                app.stop_music()
                app.play_sfx("snd_explosion_mmx")

    # ---------------------------------------------------------------- drawing
    def _render(self, s, col, scale):
        """fnt_8bit at a scale: Press Start 2P at 16 px a unit (falls back to the editor font)."""
        f = results_font(max(8, int(16 * scale)))
        if f is not None:
            return f.render(s, False, col)
        return pygame.transform.scale_by(self.app.font.render(s, False, col), 2 * scale)

    def _text(self, page, x, y, s, col, align="left", scale=1, shadow=True, alpha=255):
        surf = self._render(s, col, scale)
        w = surf.get_width()
        x = x - w if align == "right" else (x - w // 2 if align == "center" else x)
        if shadow:
            sh = self._render(s, SHADOW, scale)
            sh.set_alpha(166)
            page.blit(sh, (x + 2, y + 2))
        if alpha < 255:
            surf.set_alpha(alpha)
        page.blit(surf, (x, y))
        return w

    def _gradient_text(self, page, x, y, s, top, bottom, scale):
        """draw_text_transformed_color: top colour fading to the bottom colour."""
        white = self._render(s, WHITE, scale).convert_alpha()
        w, h = white.get_size()
        grad = pygame.Surface((w, h), pygame.SRCALPHA)
        for yy in range(h):
            grad.fill(merge(top, bottom, yy / max(1, h - 1)) + (255,), (0, yy, w, 1))
        white.blit(grad, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        sh = self._render(s, SHADOW, scale)
        sh.set_alpha(166)
        page.blit(sh, (x - w // 2 + 2, y + 2))
        page.blit(white, (x - w // 2, y))

    def _tiles(self, page, ox, oy):
        tile = self.app.sprites.get("spr_dw_tv_starbgtile", int(self.star), scale=2)
        if tile is None:
            page.fill((20, 24, 90))
            return
        tw, th = tile.get_size()
        x0 = ox % tw - tw
        y0 = oy % th - th
        y = y0
        while y < 480:
            x = x0
            while x < 640:
                page.blit(tile, (x, y))
                x += tw
            y += th

    def draw(self, page):
        """page already holds the stage: the star board drops over it, bouncing, then covers it."""
        self._draw(page)
        if self.leaving:
            black = pygame.Surface(page.get_size())
            black.set_alpha(int(255 * min(1.0, self.leaving / FADE_FRAMES)))
            page.blit(black, (0, 0))

    def _draw(self, page):
        if self.con == 0:
            tile = self.app.sprites.get("spr_dw_tv_starbgtile", int(self.star), scale=2)
            if tile is None:
                page.fill((20, 24, 90), (0, int(self.bg_y) + 320 - 320, 640, 480))
            else:
                for xi in range(6):
                    for yi in range(5):
                        page.blit(tile, (xi * 160 + self.bg_x_extra, yi * 160 + int(self.bg_y) - 320))
            return
        self._tiles(page, self.bg_speed, self.bg_speed_y)
        if self.con < 1:
            return
        sx = self.shake * (1 if self.rtimer % 2 else -1)
        yy, mspace = 96, 32
        leftx, rightx, midx = 140 + sx, 500 + sx, 320 + sx
        title = "CONCERT RESULTS"
        w = self._text(page, midx, yy, title, WHITE, "center")
        half = round(w / 2 + 10)
        for col, off, a in ((SHADOW, 2, 166), (WHITE, 0, 255)):
            bar = pygame.Surface((80, 2), pygame.SRCALPHA)
            bar.fill(col + (a,))
            page.blit(bar, (midx - half - 80 + off, yy + 6 + off))
            page.blit(bar, (midx + half - 2 + off, yy + 6 + off))
        r = self.rtimer
        rows = (
            (28, "MISSED NOTES", self.missed, PINK),
            (42, "NORMAL NOTES", self.normal, WHITE),
            (56, "GOLD NOTES", self.gold, YELLOW),
            (70, "LONGEST COMBO", self.max_combo, WHITE),
        )
        for i, (t, label, val, col) in enumerate(rows, 1):
            if r > t:
                self._text(page, leftx, yy + mspace * i, label, col)
                self._text(page, rightx, yy + mspace * i, str(int(val)), col, "right")
        if r > 70 and self.max_note > 0 and self.max_combo >= self.max_note:
            s = pygame.transform.rotate(self._render("FULL CLEAR!", YELLOW, 0.5), 20)
            page.blit(s, (rightx - 30, yy + mspace * 4 + 20 - s.get_height() // 2))
        if r > 84:
            self._text(page, leftx, yy + mspace * 5, "TOTAL SCORE", WHITE)
        if r > 98:
            self._text(page, rightx, yy + mspace * 5, str(int(self.cur)), WHITE, "right")
        if self.gradecon >= 1 and self.grade:
            top = YELLOW if self.cur == self.score else (255, 192, 203)
            self._gradient_text(page, 320, yy + mspace * 6 + 10, self.grade, top, WHITE, 3)
        if self.gradecon >= 2:
            col = merge(WHITE, YELLOW, 0.4 + math.sin(self.siner) / 3)
            self._text(page, 320, int(yy + mspace * 8.5), "PRESS ANY BUTTON", col, "center")
