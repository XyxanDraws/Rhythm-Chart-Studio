import os
import sys

import pygame

from .chart import Chart, chart_path
from .song import Song

W, H = 1280, 720
HIT_Y = 600
LANE_W = 70
LANE_X = (W // 2 - 40, W // 2 + 40)  # centre of each lane
LANE_COLOR = ((1, 234, 158), (23, 238, 255))
BG = (12, 12, 24)


class App:
    def __init__(self, song_path=None):
        pygame.mixer.pre_init(44100, -16, 2, 1024)
        pygame.init()
        self.screen = pygame.display.set_mode((W, H))
        self.font = pygame.font.SysFont("consolas", 18)
        self.clock = pygame.time.Clock()
        self.song = None
        self.chart = Chart()
        self.zoom = 300  # pixels per second
        self.dirty = False
        self.msg = "Drop an .ogg file on the window to start"
        self.flash = [0.0, 0.0]
        self.last_t = 0.0
        if song_path:
            self.open(song_path)

    # --- files -----------------------------------------------------------------

    def open(self, path):
        if self.dirty and self.song:
            self.save()
        try:
            self.song = Song(path)
        except pygame.error as e:
            self.msg = f"Couldn't open {os.path.basename(path)}: {e}"
            return
        self.chart = Chart.load(chart_path(path))
        self.dirty = False
        self.last_t = 0.0
        self.msg = f"{len(self.chart.notes)} notes"

    def save(self):
        if not self.song:
            return
        self.chart.save(chart_path(self.song.path))
        self.dirty = False
        self.msg = "Saved " + os.path.basename(chart_path(self.song.path))

    # --- coordinates -------------------------------------------------------------

    def y_for(self, t):
        return HIT_Y - (t - self.song.time()) * self.zoom

    def t_for(self, y):
        return self.song.time() + (HIT_Y - y) / self.zoom

    def lane_at(self, x):
        for lane, cx in enumerate(LANE_X):
            if abs(x - cx) <= LANE_W // 2:
                return lane
        return None

    # --- input -------------------------------------------------------------------

    def click(self, pos, button):
        lane = self.lane_at(pos[0])
        if lane is None or not self.song:
            return
        if self.song.playing:
            self.msg = "Pause (Space) to edit"
            return
        t = self.t_for(pos[1])
        if button == 1 and t >= 0:
            self.chart.add(t, lane)
            self.dirty = True
        elif button == 3:
            # nearest note within 10 px
            i = self.chart.at(t, lane, within=10 / self.zoom)
            if i is not None:
                self.chart.remove(i)
                self.dirty = True

    def key(self, e):
        if not self.song:
            return
        ctrl = e.mod & pygame.KMOD_CTRL
        if e.key == pygame.K_SPACE:
            self.song.toggle()
        elif e.key == pygame.K_s and ctrl:
            self.save()
        elif e.key in (pygame.K_UP, pygame.K_DOWN):
            step = 1.0 if e.mod & pygame.KMOD_SHIFT else 0.1
            self.song.seek(self.song.time() + (step if e.key == pygame.K_UP else -step))
        elif e.key == pygame.K_HOME:
            self.song.seek(0)
        elif e.key in (pygame.K_MINUS, pygame.K_EQUALS):
            self.zoom = max(100, min(1200, self.zoom + (-50 if e.key == pygame.K_MINUS else 50)))

    # --- drawing -----------------------------------------------------------------

    def draw(self):
        self.screen.fill(BG)
        if not self.song:
            self.text(W // 2, H // 2, self.msg, center=True)
            return
        now = self.song.time()
        for lane, cx in enumerate(LANE_X):
            r = pygame.Rect(cx - LANE_W // 2, 0, LANE_W, H)
            pygame.draw.rect(self.screen, (24, 24, 44), r)
            glow = int(200 * self.flash[lane])
            pygame.draw.rect(self.screen, (glow, glow, glow), (r.x, HIT_Y - 4, r.w, 8))
            pygame.draw.rect(self.screen, (90, 90, 120), (r.x, HIT_Y - 2, r.w, 4))

        # second lines, so it's easier to see where you are
        first = int(self.t_for(H)) - 1
        for s in range(max(0, first), int(self.t_for(0)) + 2):
            y = self.y_for(s)
            pygame.draw.line(self.screen, (50, 50, 70), (LANE_X[0] - 60, y), (LANE_X[1] + 60, y))
            self.text(LANE_X[0] - 100, y - 9, f"{s}s", color=(90, 90, 110))

        for t, lane in self.chart.notes:
            y = self.y_for(t)
            if -20 < y < H + 20:
                r = pygame.Rect(0, 0, LANE_W - 16, 14)
                r.center = (LANE_X[lane], y)
                pygame.draw.rect(self.screen, LANE_COLOR[lane], r, border_radius=4)
                pygame.draw.rect(self.screen, (0, 0, 0), r, 2, border_radius=4)

        m, s = divmod(now, 60)
        lm, ls = divmod(self.song.length, 60)
        lines = [
            os.path.basename(self.song.path) + (" *" if self.dirty else ""),
            f"{int(m)}:{s:05.2f} / {int(lm)}:{ls:05.2f}",
            f"notes {len(self.chart.notes)}   zoom {self.zoom}",
            "",
            "Space play/pause   Up/Down seek (Shift: 1s)   Home start",
            "LMB add   RMB delete (while paused)   - = zoom   Ctrl+S save",
        ]
        for i, line in enumerate(lines):
            self.text(16, 14 + i * 22, line)
        self.text(16, H - 30, self.msg, color=(255, 230, 120))

    def text(self, x, y, s, color=(230, 230, 230), center=False):
        img = self.font.render(s, True, color)
        r = img.get_rect(center=(x, y)) if center else img.get_rect(topleft=(x, y))
        self.screen.blit(img, r)

    # --- loop --------------------------------------------------------------------

    def update(self, dt):
        if not self.song:
            return
        self.song.update()
        now = self.song.time()
        # flash the lane when a note passes the line (but not when jumping around)
        if self.song.playing and 0 <= now - self.last_t < 0.25:
            for t, lane in self.chart.notes:
                if self.last_t <= t < now:
                    self.flash[lane] = 1.0
        self.last_t = now
        self.flash = [max(0.0, f - dt * 6) for f in self.flash]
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
                    self.click(e.pos, e.button)
                elif e.type == pygame.MOUSEWHEEL and self.song:
                    self.song.seek(self.song.time() + e.y * 0.1)
                elif e.type == pygame.KEYDOWN:
                    self.key(e)
            self.update(dt)
            self.draw()
            pygame.display.flip()


def main():
    App(sys.argv[1] if len(sys.argv) > 1 else None).run()
    pygame.quit()
