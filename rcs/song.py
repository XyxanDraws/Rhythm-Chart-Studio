"""Song playback.

pygame.mixer.music can't tell us the exact position after a seek, so we keep our own clock:
the position we started from plus the time since we pressed play.
"""

import time

import pygame


class Song:
    def __init__(self, path):
        self.path = path
        self.length = pygame.mixer.Sound(path).get_length()
        pygame.mixer.music.load(path)
        self.playing = False
        self.pos = 0.0  # seconds, while paused
        self._started = 0.0  # perf_counter() when play was pressed

    def time(self):
        if self.playing:
            return self.pos + time.perf_counter() - self._started
        return self.pos

    def play(self):
        if self.pos >= self.length:
            self.pos = 0.0
        pygame.mixer.music.play(start=self.pos)
        self._started = time.perf_counter()
        self.playing = True

    def pause(self):
        self.pos = self.time()
        pygame.mixer.music.stop()
        self.playing = False

    def toggle(self):
        if self.playing:
            self.pause()
        else:
            self.play()

    def seek(self, t):
        t = max(0.0, min(t, self.length))
        was_playing = self.playing
        if was_playing:
            pygame.mixer.music.stop()
            self.playing = False
        self.pos = t
        if was_playing:
            self.play()

    def update(self):
        if self.playing and self.time() >= self.length:
            pygame.mixer.music.stop()
            self.playing = False
            self.pos = self.length
