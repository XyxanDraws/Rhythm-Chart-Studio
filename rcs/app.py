import array
import json
import math
import os
import sys

import pygame

from .chart import PERFORMERS, Project, chart_path
from .song import Song

W, H = 1280, 720
HIT_Y = 600
BTN_W = 50
COL_X = {"susie": 700, "kris": 880, "ralsei": 1060}  # centre of each performer's lane
NAMES = {"susie": "Susie", "kris": "Kris", "ralsei": "Ralsei"}
COLORS = {
    "kris": ((1, 234, 158), (23, 238, 255)),
    "susie": ((209, 23, 106), (234, 121, 200)),
    "ralsei": ((0, 128, 0), (181, 230, 29)),
}
SNAPS = (1, 2, 3, 4, 6, 8, 12, 16)
BG = (12, 12, 24)


def tick_sound(freq, ms=40, volume=0.4):
    rate = pygame.mixer.get_init()[0]
    n = int(rate * ms / 1000)
    buf = array.array("h")
    for i in range(n):
        v = int(32767 * volume * math.sin(2 * math.pi * freq * i / rate) * (1 - i / n))
        buf.extend((v, v))
    return pygame.mixer.Sound(buffer=buf.tobytes())


class App:
    def __init__(self, song_path=None):
        pygame.mixer.pre_init(44100, -16, 2, 1024)
        pygame.init()
        self.screen = pygame.display.set_mode((W, H))
        self.font = pygame.font.SysFont("consolas", 18)
        self.clock = pygame.time.Clock()
        self.song = None
        self.project = Project()
        self.current = "kris"
        self.zoom = 300  # pixels per second
        self.snap_i = 3  # 1/4 beats
        self.dirty = False
        self.undo_stack, self.redo_stack = [], []
        self.drag = None  # (performer, note) while pulling out a hold
        self.prompt = None  # (label, text, apply) while typing a value
        self.metronome = False
        self.ticks = (tick_sound(1500), tick_sound(1000))
        self.msg = "Drop an .ogg file on the window to start"
        self.flash = {}
        self.last_t = 0.0
        if song_path:
            self.open(song_path)

    @property
    def snap(self):
        return SNAPS[self.snap_i]

    @property
    def tempo(self):
        return self.project.tempo

    # --- files ---------------------------------------------------------------------

    def open(self, path):
        if self.dirty and self.song:
            self.save()
        try:
            self.song = Song(path)
        except pygame.error as e:
            self.msg = f"Couldn't open {os.path.basename(path)}: {e}"
            return
        self.project = Project.load(chart_path(path))
        self.dirty = False
        self.undo_stack, self.redo_stack = [], []
        self.last_t = 0.0
        self.msg = "Opened " + os.path.basename(path)

    def save(self):
        if not self.song:
            return
        self.project.save(chart_path(self.song.path))
        self.dirty = False
        self.msg = "Saved " + os.path.basename(chart_path(self.song.path))

    # --- undo ----------------------------------------------------------------------

    def checkpoint(self):
        """Call before changing anything."""
        self.undo_stack.append(json.dumps(self.project.to_json()))
        del self.undo_stack[:-200]
        self.redo_stack.clear()
        self.dirty = True

    def undo(self, redo=False):
        src, dst = (self.redo_stack, self.undo_stack) if redo else (self.undo_stack, self.redo_stack)
        if not src:
            self.msg = "Nothing to redo" if redo else "Nothing to undo"
            return
        dst.append(json.dumps(self.project.to_json()))
        self.project.from_json(json.loads(src.pop()))
        self.dirty = True
        self.msg = "Redo" if redo else "Undo"

    # --- coordinates ---------------------------------------------------------------

    def y_for(self, t):
        return HIT_Y - (t - self.song.time()) * self.zoom

    def t_for(self, y):
        return self.song.time() + (HIT_Y - y) / self.zoom

    def button_x(self, performer, button):
        return COL_X[performer] + (button * 2 - 1) * (BTN_W // 2 + 2)

    def lane_at(self, x):
        for p in PERFORMERS:
            for b in (0, 1):
                if abs(x - self.button_x(p, b)) <= BTN_W // 2:
                    return p, b
        return None

    def snapped(self, t):
        if pygame.key.get_mods() & pygame.KMOD_ALT:
            return t
        return self.tempo.snap(t, self.snap)

    # --- mouse ---------------------------------------------------------------------

    def mouse_down(self, pos, button):
        hit = self.lane_at(pos[0])
        if hit is None or not self.song:
            return
        if self.song.playing:
            self.msg = "Pause (Space) to edit"
            return
        p, b = hit
        self.current = p
        chart = self.project.charts[p]
        t = self.t_for(pos[1])
        if button == 3:
            i = chart.at(t, b, within=10 / self.zoom, tails=True)
            if i is not None:
                self.checkpoint()
                chart.remove(i)
            return
        i = chart.at(t, b, within=8 / self.zoom)
        if i is not None:
            note = chart.notes[i]  # grab an existing note to change its hold
            self.drag = (p, note, note[2], json.dumps(self.project.to_json()))
            return
        t = self.snapped(t)
        if t >= 0:
            self.checkpoint()
            self.drag = (p, chart.add(t, b), None, None)

    def mouse_move(self, pos):
        if not self.drag:
            return
        note = self.drag[1]
        end = self.snapped(self.t_for(pos[1]))
        # shorter than half a grid step is a tap
        note[2] = round(end, 3) if end - note[0] >= self.tempo.beat / self.snap / 2 else note[0]

    def mouse_up(self):
        if self.drag:
            _, note, old_end, before = self.drag
            # an existing note only counts as an edit if its length changed
            if before is not None and note[2] != old_end:
                self.undo_stack.append(before)
                self.redo_stack.clear()
                self.dirty = True
        self.drag = None

    # --- keys ----------------------------------------------------------------------

    def ask(self, label, text, apply):
        self.prompt = (label, text, apply)

    def prompt_key(self, e):
        label, text, apply = self.prompt
        if e.key == pygame.K_ESCAPE:
            self.prompt = None
        elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.prompt = None
            try:
                apply(text)
            except ValueError:
                self.msg = f"Not a valid {label.lower()}: {text}"
        elif e.key == pygame.K_BACKSPACE:
            self.prompt = (label, text[:-1], apply)
        elif e.unicode and (e.unicode.isdigit() or e.unicode in "./"):
            self.prompt = (label, text + e.unicode, apply)

    def set_bpm(self, text):
        bpm = float(text)
        if not 20 <= bpm <= 400:
            raise ValueError
        self.checkpoint()
        self.tempo.bpm = bpm
        self.msg = f"BPM {bpm:g}"

    def set_meter(self, text):
        beats = int(text.split("/")[0])
        if not 1 <= beats <= 16:
            raise ValueError
        self.checkpoint()
        self.tempo.beats_per_bar = beats
        self.msg = f"Time signature {beats}/4"

    def key(self, e):
        if self.prompt:
            self.prompt_key(e)
            return
        if not self.song:
            return
        ctrl = e.mod & pygame.KMOD_CTRL
        shift = e.mod & pygame.KMOD_SHIFT
        k = e.key
        if k == pygame.K_SPACE:
            self.song.toggle()
        elif k == pygame.K_s and ctrl:
            self.save()
        elif k == pygame.K_z and ctrl:
            self.undo()
        elif k == pygame.K_y and ctrl:
            self.undo(redo=True)
        elif k in (pygame.K_1, pygame.K_2, pygame.K_3):
            self.current = PERFORMERS[k - pygame.K_1]
        elif k in (pygame.K_UP, pygame.K_DOWN):
            step = self.tempo.beat * (self.tempo.beats_per_bar if shift else 1)
            self.song.seek(self.song.time() + (step if k == pygame.K_UP else -step))
        elif k in (pygame.K_LEFT, pygame.K_RIGHT):
            self.snap_i = max(0, min(len(SNAPS) - 1, self.snap_i + (1 if k == pygame.K_RIGHT else -1)))
        elif k == pygame.K_HOME:
            self.song.seek(0)
        elif k in (pygame.K_MINUS, pygame.K_EQUALS):
            self.zoom = max(100, min(1200, self.zoom + (-50 if k == pygame.K_MINUS else 50)))
        elif k == pygame.K_b:
            self.ask("BPM", f"{self.tempo.bpm:g}", self.set_bpm)
        elif k == pygame.K_t:
            self.ask("Beats per bar", str(self.tempo.beats_per_bar), self.set_meter)
        elif k == pygame.K_o:
            self.checkpoint()
            self.tempo.offset = round(self.song.time(), 3)
            self.msg = f"First beat at {self.tempo.offset:.3f}s"
        elif k == pygame.K_m:
            self.metronome = not self.metronome
            self.msg = "Metronome on" if self.metronome else "Metronome off"

    # --- drawing -------------------------------------------------------------------

    def draw(self):
        self.screen.fill(BG)
        if not self.song:
            self.text(W // 2, H // 2, self.msg, center=True)
            return
        now = self.song.time()
        left = self.button_x("susie", 0) - BTN_W
        right = self.button_x("ralsei", 1) + BTN_W

        for p in PERFORMERS:
            for b in (0, 1):
                x = self.button_x(p, b)
                r = pygame.Rect(x - BTN_W // 2, 0, BTN_W, H)
                pygame.draw.rect(self.screen, (30, 30, 52) if p == self.current else (22, 22, 40), r)
                glow = int(200 * self.flash.get((p, b), 0))
                pygame.draw.rect(self.screen, (glow, glow, glow), (r.x, HIT_Y - 5, r.w, 10))
                pygame.draw.rect(self.screen, COLORS[p][b], (r.x, HIT_Y - 2, r.w, 4))
            col = (255, 255, 255) if p == self.current else (130, 130, 150)
            self.text(COL_X[p], HIT_Y + 30, NAMES[p], color=col, center=True)

        grid = {2: (110, 110, 140), 1: (60, 60, 85), 0: (36, 36, 56)}
        for t, kind in self.tempo.lines(self.t_for(H), self.t_for(0), self.snap):
            if t < 0:
                continue
            y = self.y_for(t)
            pygame.draw.line(self.screen, grid[kind], (left, y), (right, y))
            if kind == 2:
                self.text(left - 40, y - 9, str(self.tempo.bar_beat(t + 1e-4)[0]), color=(110, 110, 140))

        for p in PERFORMERS:
            for t, b, end in self.project.charts[p].notes:
                y, ye = self.y_for(t), self.y_for(end)
                if ye > H + 20 or y < -20:
                    continue
                x = self.button_x(p, b)
                color = COLORS[p][b]
                if end > t:
                    pygame.draw.rect(self.screen, color, (x - 8, ye, 16, y - ye))
                    pygame.draw.rect(self.screen, (0, 0, 0), (x - 8, ye, 16, y - ye), 2)
                r = pygame.Rect(0, 0, BTN_W - 12, 14)
                r.center = (x, y)
                pygame.draw.rect(self.screen, color, r, border_radius=4)
                pygame.draw.rect(self.screen, (0, 0, 0), r, 2, border_radius=4)

        m, s = divmod(now, 60)
        bar, beat = self.tempo.bar_beat(now)
        counts = "   ".join(f"{NAMES[p]} {len(self.project.charts[p].notes)}" for p in PERFORMERS)
        lines = [
            os.path.basename(self.song.path) + (" *" if self.dirty else ""),
            f"{int(m)}:{s:05.2f}   bar {bar} beat {beat}",
            f"BPM {self.tempo.bpm:g}   {self.tempo.beats_per_bar}/4   snap 1/{self.snap}",
            counts,
            "",
            "Space        play / pause",
            "Up/Down      one beat (Shift: one bar)",
            "Wheel        one grid step",
            "1 2 3        Susie / Kris / Ralsei",
            "LMB          add, drag up for a hold",
            "RMB          delete",
            "Alt          place without snapping",
            "Left/Right   snap",
            "B / T        BPM / beats per bar",
            "O            first beat is here",
            "M            metronome",
            "Ctrl+Z / Y   undo / redo",
            "- =          zoom",
            "Ctrl+S       save",
        ]
        for i, line in enumerate(lines):
            self.text(16, 14 + i * 22, line)
        if self.prompt:
            label, text, _ = self.prompt
            self.text(16, H - 56, f"{label}: {text}_   (Enter / Esc)", color=(255, 255, 255))
        self.text(16, H - 30, self.msg, color=(255, 230, 120))

    def text(self, x, y, s, color=(230, 230, 230), center=False):
        img = self.font.render(s, True, color)
        r = img.get_rect(center=(x, y)) if center else img.get_rect(topleft=(x, y))
        self.screen.blit(img, r)

    # --- loop ----------------------------------------------------------------------

    def update(self, dt):
        if not self.song:
            return
        self.song.update()
        now = self.song.time()
        # flash buttons and tick the metronome when things pass the line (not when jumping)
        if self.song.playing and 0 <= now - self.last_t < 0.25:
            for p in PERFORMERS:
                for t, b, _ in self.project.charts[p].notes:
                    if self.last_t <= t < now:
                        self.flash[(p, b)] = 1.0
            if self.metronome:
                for t, kind in self.tempo.lines(self.last_t, now, 1):
                    if self.last_t <= t < now and kind:
                        self.ticks[0 if kind == 2 else 1].play()
        self.last_t = now
        for k in self.flash:
            self.flash[k] = max(0.0, self.flash[k] - dt * 6)
        name = os.path.basename(self.song.path)
        pygame.display.set_caption(f"Rhythm Chart Studio - {name}{' *' if self.dirty else ''}")

    def run(self):
        pygame.display.set_caption("Rhythm Chart Studio")
        while True:
            dt = self.clock.tick(120) / 1000
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    if self.dirty:
                        self.save()
                    return
                if e.type == pygame.DROPFILE:
                    self.open(e.file)
                elif e.type == pygame.MOUSEBUTTONDOWN and e.button in (1, 3):
                    self.mouse_down(e.pos, e.button)
                elif e.type == pygame.MOUSEMOTION:
                    self.mouse_move(e.pos)
                elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
                    self.mouse_up()
                elif e.type == pygame.MOUSEWHEEL and self.song and not self.prompt:
                    self.song.seek(self.snapped(self.song.time() + e.y * self.tempo.beat / self.snap))
                elif e.type == pygame.KEYDOWN:
                    self.key(e)
            self.update(dt)
            self.draw()
            pygame.display.flip()


def main():
    App(sys.argv[1] if len(sys.argv) > 1 else None).run()
    pygame.quit()
