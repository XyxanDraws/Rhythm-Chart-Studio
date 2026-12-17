"""Rhythm Chart Studio: the main window, input and the song menu."""

import os
import sys
import time

import pygame

from . import config
from .audio import Player
from .constants import (
    C,
    GAME_W,
    H,
    INST_LABEL,
    INST_ORDER,
    LANE_X,
    LIST_EDIT_KEYS,
    MENU_COLOR,
    PANEL_TABS,
    TL_Y,
    W,
    WALK_SPRITE,
    WINDOW_SIZE,
)
from .sprites import Sprites
from .timing import round_to_beat
from .ui import InAppDialogs, caret_at, draw_text_box, edit_key, insert_text
from .updater import Updater
from .util import merge
from .version import VERSION
from .editing import EditingMixin
from .panel import PanelMixin
from .playtest import PlaytestMixin
from .project import ProjectMixin
from .stage import StageMixin, window_icon_surface
from .timeline import TimelineMixin


class App(ProjectMixin, EditingMixin, PlaytestMixin, StageMixin, TimelineMixin, PanelMixin):
    def __init__(self):
        os.environ.setdefault("SDL_HINT_RENDER_SCALE_QUALITY", "0")
        pygame.mixer.pre_init(44100, -16, 2, 1024)
        pygame.init()
        pygame.mixer.set_num_channels(24)
        self.cfg = config.Config()
        self.fullscreen = False
        self.open_window()
        self.screen = pygame.Surface((W, H))  # everything draws here at 1280x720
        self.view = (0, 0, 1.5)
        pygame.display.set_caption("Rhythm Chart Studio")
        self.clock = pygame.time.Clock()
        self.dialogs = InAppDialogs(self)  # prompts are drawn inside the window
        self.font = self._load_font()
        self.text_cache = {}
        self.sprites = Sprites(self.cfg["sprites_dir"], os.path.join(config.app_dir(), "sprite_origins.json"))
        self.load_sprite_ids()
        self.load_datawin_origins()
        self.set_window_icon()
        self.player = Player()
        self.load_sfx()
        self.state = "menu"
        self.quitting = False
        self.updater = Updater()
        if self.cfg.get("check_updates", True):
            self.updater.check()
        self._menu_music_failed = False
        self.menu_sel = 0
        self.instrument = 0
        self.message = ""
        self.message_time = 0
        self.infos = {}
        self.song_ids_with_charts = []
        self.reload_code()
        self.reset_editor_state()

    def _load_font(self):
        size = int(self.cfg.get("font_size", 16))
        cands = [self.cfg.get("font", "")]
        for fdir in (
            os.path.join(config.app_dir(), "fonts"),
            os.path.join(getattr(sys, "_MEIPASS", config.app_dir()), "fonts"),
        ):
            if os.path.isdir(fdir):
                cands += [
                    os.path.join(fdir, f)
                    for f in sorted(os.listdir(fdir))
                    if f.lower().endswith((".ttf", ".otf")) and not f.lower().startswith("pressstart")
                ]
        for p in cands:
            if p and os.path.exists(p):
                try:
                    return pygame.font.Font(p, size)
                except (pygame.error, OSError):
                    pass
        return pygame.font.Font(None, size + 4)

    def say(self, msg):
        print(msg)
        self.message = msg
        self.message_time = time.time()

    def text(self, x, y, s, color=C["white"], align="left", alpha=255):
        s = str(s)
        key = (s, color)
        surf = self.text_cache.get(key)
        if surf is None:
            surf = self.font.render(s, False, color)
            if len(self.text_cache) > 3000:
                self.text_cache.clear()
            self.text_cache[key] = surf
        if align == "right":
            x -= surf.get_width()
        elif align == "center":
            x -= surf.get_width() // 2
        if alpha < 255:
            surf = surf.copy()
            surf.set_alpha(alpha)
        self.screen.blit(surf, (x, y))
        return surf.get_width()

    def line_h(self):
        return self.font.get_linesize()

    def reset_editor_state(self):
        self.info = None
        self.diff = 0
        self.chart_sets = [{}, {}]
        self.tempo = None
        self.notespeed = float(self.cfg.get("notespeed", 150))
        self.trackpos = 0.0
        self.last_pause = -1.0
        self.rem_pos = -1.0
        self.rem_mode = False
        self.sel_a = self.sel_b = -1.0
        self.sel_side = 0
        self.autoplay = True
        self.savecon = 0
        self.typecon = 0
        self.typepos = None  # cursor in typestring (None = end)
        self.typestring = ""
        self.typepos = None
        self.typetime = 0.0
        self.drag = None  # dict for mouse edits
        self.scrolling = False
        self.clip = []
        self.pressed = [10.0, 10.0]
        self.info_dirty = False
        self.autosave_t = time.time()
        self.quickscroll = 0.0
        self.lyrics_mode = False
        self.lyr_sel = 0
        self.events_mode = False
        self.ev_sel = 0
        self.show_help = not self.cfg.get("seen_help")
        self.tl_pps = 70.0  # timeline pixels per second
        self.tl_drag = None
        self.tl_undo = []
        self.sel_kind = None  # "lyric" or "event" (selected in the timeline)
        self._last_click = (0.0, (0, 0))
        self.btn_lyric = self.btn_event = pygame.Rect(0, 0, 0, 0)
        self.panel_page = 0  # see PANEL_TABS
        self.hit_timers = {i: [0.0, 0.0, 0.0] for i in (0, 1, 2)}
        self.hit_cool = {i: [True, True, True] for i in (0, 1, 2)}  # gold beam (perfect) or white
        self.pt = None  # playtest state while playtesting (F4)

    @property
    def chart(self):
        return self.charts[self.instrument]

    @property
    def paused(self):
        return not self.player.playing

    def request_quit(self):
        """Esc on the menu, the Quit item or the window's X: ask first."""
        msg = "Quit Rhythm Chart Studio?"
        if self.state == "editor" and self.any_dirty():
            msg = "You have unsaved changes.\n\nQuit anyway?"
        if self.dialogs.yes_no("Quit", msg):
            self.quitting = True

    def update_check(self):
        """A newer release was found: ask on the song menu, download, then restart into it."""
        up = self.updater
        if self.state != "menu" or self.pt is not None:
            return
        if up.latest and not up.asked and up.progress is None and not up.done:
            up.asked = True
            msg = f"Version {up.latest.lstrip('v')} is out (you have {VERSION}).\n\nDownload it and restart now?"
            if self.any_dirty():
                msg += "\n\nUnsaved changes will be lost."
            if self.dialogs.yes_no("Update", msg):
                up.download()
        elif up.error:
            self.say(f"Update failed: {up.error}")
            up.error = None
        elif up.done:
            up.done = False
            try:
                up.apply()
                self.quitting = True
            except OSError as e:
                self.say(f"Update failed: {e}")

    def menu_music(self):
        """The file select music (mus/menu.ogg from the game) loops while on the song menu."""
        if self.pt is not None:
            return  # the results screen plays its own music
        want = self.state == "menu" and self.cfg.get("menu_music", True)
        playing = pygame.mixer.music.get_busy()
        if want and not playing and not self._menu_music_failed:
            path = os.path.join(self.cfg.get("mus_dir") or "", "menu.ogg")
            try:
                pygame.mixer.music.load(path)
                pygame.mixer.music.set_volume(0.5)
                pygame.mixer.music.play(-1, fade_ms=500)
            except pygame.error:
                self._menu_music_failed = True  # no game folder yet: try again when it's set
        elif not want and playing:
            pygame.mixer.music.fadeout(300)

    def handle_menu_event(self, e):
        n = len(self.menu_items) + 3
        if e.type == pygame.KEYDOWN:
            k = e.key
            if k == pygame.K_UP:
                self.menu_sel = (self.menu_sel - 1) % n
                self.play_sfx("snd_menumove")
            elif k == pygame.K_DOWN:
                self.menu_sel = (self.menu_sel + 1) % n
                self.play_sfx("snd_menumove")
            elif k == pygame.K_LEFT:
                self.instrument = INST_ORDER[(INST_ORDER.index(self.instrument) - 1) % 3]
                self.play_sfx("snd_menumove")
            elif k == pygame.K_RIGHT:
                self.instrument = INST_ORDER[(INST_ORDER.index(self.instrument) + 1) % 3]
                self.play_sfx("snd_menumove")
            elif k in (pygame.K_z, pygame.K_RETURN, pygame.K_KP_ENTER):
                self.play_sfx("snd_select")
                if self.menu_sel == len(self.menu_items):
                    self.import_new_song()
                elif self.menu_sel == len(self.menu_items) + 1:
                    self.import_mod_folder()
                elif self.menu_sel == len(self.menu_items) + 2:
                    self.request_quit()
                else:
                    # fade the file select music out while the select sound plays, then load:
                    # loading while either plays makes them stutter
                    try:
                        pygame.mixer.music.fadeout(250)
                    except pygame.error:
                        pass
                    self.let_sfx_play("snd_select", at_least=0.27)
                    self.open_song(self.menu_items[self.menu_sel])
            elif k == pygame.K_DELETE and self.menu_sel < len(self.menu_items):
                self.delete_song(self.menu_items[self.menu_sel])
            elif k == pygame.K_F2:
                self.setup_folders()
                self._menu_music_failed = False
            elif k == pygame.K_ESCAPE:
                self.request_quit()
            elif k == pygame.K_m:
                self.cfg["menu_music"] = not self.cfg.get("menu_music", True)
                self.cfg.save()
            elif k == pygame.K_u:
                on = not self.cfg.get("check_updates", True)
                self.cfg["check_updates"] = on
                self.cfg.save()
                if on:
                    self.updater.check()
        elif e.type == pygame.MOUSEWHEEL:
            self.menu_sel = (self.menu_sel - e.y) % n
            self.play_sfx("snd_menumove")

    def handle_editor_event(self, e):
        if self.pt is not None:
            self.playtest_event(e)
            return
        mods = pygame.key.get_mods()
        ctrl = mods & pygame.KMOD_CTRL
        shift = mods & pygame.KMOD_SHIFT

        if e.type == pygame.TEXTINPUT and self.typecon:
            txt = (
                e.text
                if self.typecon in (3, 4)
                else "".join(ch for ch in e.text if ch.isdigit() or ch in "./")
            )
            self.typestring, self.typepos = insert_text(self.typestring, self.typepos, txt)
            return

        if e.type == pygame.KEYDOWN:
            k = e.key
            # typing a time signature / bpm
            if self.typecon:
                if edit_key(self.typestring, self.typepos, e) is not None:
                    self.typestring, self.typepos = edit_key(self.typestring, self.typepos, e)
                elif k == pygame.K_ESCAPE:
                    self.typecon = 0
                    self.typestring = ""
                    self.typepos = None
                    pygame.key.stop_text_input()
                elif k in (pygame.K_RETURN, pygame.K_KP_ENTER) or (
                    k == pygame.K_SPACE and self.typecon in (1, 2)
                ):
                    self.commit_typing()
                return

            if k == pygame.K_l and not ctrl and not self.savecon:
                self.events_mode = False
                self.lyrics_mode = not self.lyrics_mode
                self.panel_page = 0
                self.say("Lyrics edit mode " + ("on" if self.lyrics_mode else "off"))
                return
            if (
                self.lyrics_mode
                and not ctrl
                and not self.savecon
                and k not in (pygame.K_UP, pygame.K_DOWN, pygame.K_SPACE)
                and k in LIST_EDIT_KEYS
                and self.guard_play()
            ):
                return
            if self.lyrics_mode and not ctrl and not self.savecon and self.lyric_key(k, bool(shift)):
                return
            if k == pygame.K_k and not ctrl and not self.savecon:
                self.events_mode = not self.events_mode
                self.lyrics_mode = False
                self.panel_page = 4 if self.events_mode else 0
                self.say("Events edit mode " + ("on" if self.events_mode else "off"))
                return
            if (
                self.events_mode
                and not ctrl
                and not self.savecon
                and k in LIST_EDIT_KEYS
                and self.guard_play()
            ):
                return
            if self.events_mode and not ctrl and not self.savecon and self.event_key(k, bool(shift)):
                return

            # save / load prompts
            if self.savecon == 1:
                if k == pygame.K_z:
                    self.save_project()
                    self.savecon = 2
                elif k == pygame.K_x:
                    self.savecon = 0
                return
            if self.savecon in (2, -2):
                if k in (pygame.K_z, pygame.K_x):
                    self.savecon = 0
                return
            if self.savecon == -1:
                self.handle_load_choice(k)
                return

            if ctrl and k in (pygame.K_z, pygame.K_y, pygame.K_v, pygame.K_x) and self.guard_play():
                return
            if ctrl and k == pygame.K_s:
                self.quick_save()
                return
            if ctrl and k == pygame.K_e:
                self.export_everything()
                return
            if ctrl:
                if k == pygame.K_z:
                    self.undo(redo=bool(shift))
                elif k == pygame.K_y:
                    self.undo(redo=True)
                elif k == pygame.K_c:
                    if self.sel_a >= 0 and self.sel_b >= 0:
                        self.copy_notes(use_sel=True)
                    else:
                        self.copy_notes(self.tempo.meter_at(self.trackpos) * (2 if shift else 1))
                elif k == pygame.K_v:
                    self.paste()
                elif k == pygame.K_x:
                    use_sel = self.sel_a >= 0 and self.sel_b >= 0
                    length = self.tempo.meter_at(self.trackpos) * (2 if shift else 1)
                    self.copy_notes(length, use_sel)
                    self.clear_range(use_sel, length)
                elif k == pygame.K_LEFT:
                    self.sel_a = self.trackpos
                    if self.sel_b < 0:
                        self.sel_b = self.trackpos
                    self.sel_side = 1
                elif k == pygame.K_RIGHT:
                    self.sel_b = self.trackpos
                    if self.sel_a < 0:
                        self.sel_a = self.trackpos
                    self.sel_side = -1
                elif k == pygame.K_d:
                    self.sel_a = self.sel_b = -1.0
                    self.sel_side = 0
                elif k == pygame.K_s:
                    self.savecon = 1
                self.update_caption()
                return

            if k in (pygame.K_SPACE, pygame.K_p):
                self.toggle_play()
            elif k == pygame.K_ESCAPE:
                self.leave_editor()
            elif k in (pygame.K_1, pygame.K_2, pygame.K_3):
                self.switch_instrument({pygame.K_1: 1, pygame.K_2: 0, pygame.K_3: 2}[k])
            elif k == pygame.K_DELETE:
                if self.sel_a >= 0 and self.sel_b >= 0 and not self.guard_play():
                    self.clear_range(True)
            elif k == pygame.K_F1:
                self.show_help = not self.show_help
                self.cfg["seen_help"] = True
            elif k == pygame.K_u:
                self.savecon = 1
            elif k == pygame.K_i:
                self.savecon = -1
            elif k == pygame.K_v:
                if shift:
                    self.rem_pos = -1
                else:
                    self.rem_pos = self.trackpos
            elif k == pygame.K_b and self.rem_pos >= 0:
                self.rem_mode = not self.rem_mode
            elif k == pygame.K_n and self.rem_pos >= 0:
                self.seek(self.rem_pos)
            elif k == pygame.K_F4:
                self.ask_playtest()
            elif k == pygame.K_w:
                self.player.set_stem(False)
                self.say("Guitar stem off" if self.player.alt else "No separate guitar stem loaded")
            elif k == pygame.K_e:
                self.player.set_stem(True)
            elif k == pygame.K_t:
                self.say("Notes refreshed.")
            elif k == pygame.K_TAB:
                order = [p for p, _ in PANEL_TABS]
                i = order.index(self.panel_page) if self.panel_page in order else -1
                self.set_panel_page(order[(i + 1) % len(order)])
            elif k == pygame.K_MINUS:
                self.notespeed = max(15, self.notespeed - 15)
            elif k == pygame.K_EQUALS or k == pygame.K_PLUS:
                self.notespeed = min(600, self.notespeed + 15)
            elif k == pygame.K_0:
                self.notespeed = self.song_notespeed()
            elif k == pygame.K_LEFTBRACKET:
                self.change_speed(-1)
            elif k == pygame.K_RIGHTBRACKET:
                self.change_speed(1)
            elif k == pygame.K_COMMA:
                self.cfg["audio_offset_ms"] -= 5
                self.say(f"Audio offset {self.cfg['audio_offset_ms']} ms")
            elif k == pygame.K_PERIOD:
                self.cfg["audio_offset_ms"] += 5
                self.say(f"Audio offset {self.cfg['audio_offset_ms']} ms")
            elif k == pygame.K_g:
                self.cfg["stage_bg"] = not self.cfg.get("stage_bg", True)
            elif k == pygame.K_r:
                self.edit_ranks()
            elif k == pygame.K_j:
                self.edit_notespeed()
            elif k == pygame.K_h:
                self.auto_high(clear=shift)
            elif k == pygame.K_F3:
                self.set_difficulty(1 - self.diff)
            elif k == pygame.K_F8:
                self.export_ers()
            elif k == pygame.K_F9:
                self.export_neo()
            self.update_caption()

        elif e.type == pygame.MOUSEWHEEL and self.mouse_pos()[1] >= TL_Y:
            if ctrl:
                self.tl_pps = max(15.0, min(400.0, self.tl_pps * (1.25 if e.y > 0 else 0.8)))
            else:
                self.seek(self.trackpos - e.y * 40 / self.tl_pps)
        elif e.type == pygame.MOUSEWHEEL:
            if ctrl:
                self.notespeed = max(15, min(600, self.notespeed + 15 * e.y))
            else:
                beat = 60 / self.tempo.bpm_at(self.trackpos)
                step = beat * (2 if shift else 0.5)
                self.seek(self.trackpos + e.y * step)

        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and self.typecon and self.click_in_text_box(e.pos):
            return
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button in (1, 3):
            self.mouse_down(e.pos, e.button)
        elif e.type == pygame.MOUSEBUTTONUP and e.button in (1, 3):
            self.mouse_up(e.pos, e.button)

    def click_in_text_box(self, pos):
        """A click inside the box being typed in moves the caret there."""
        r = getattr(self, "text_box_rect", None)
        if r is None or not r.collidepoint(pos):
            return False
        self.typepos = caret_at(self, r, self.typestring, self.typepos, pos[0])
        return True

    def update(self, dt):
        self._dt = dt
        if getattr(self, "fade_in", 0) > 0:
            self.fade_in = max(0.0, self.fade_in - dt * 1.5)
        if self.state != "editor":
            return
        keys = pygame.key.get_pressed()
        mx, my = self.mouse_pos()
        prev = self.trackpos
        if self.scrolling:
            if pygame.mouse.get_pressed()[0]:
                f = (460 - my) / 440
                self.trackpos = max(0.0, min(self.track_length, f * self.track_length))
                self.player.pos = self.trackpos
        elif self.pt is not None and self.pt["phase"] == "results":
            # the song is over but the stage keeps moving behind the results board
            self.trackpos = self.pt["end_pos"] + (time.perf_counter() - self.pt["end_t0"])
        elif self.player.playing:
            self.trackpos = self.player.position() - self.offset()
        else:
            self.trackpos = self.player.pos
            if self.pt is None and not self.typecon and not (keys[pygame.K_LCTRL] or keys[pygame.K_RCTRL]):
                change = 0.0
                if keys[pygame.K_UP]:
                    change += 0.03125 * 30 * dt
                if keys[pygame.K_DOWN]:
                    change -= 0.03125 * 30 * dt
                if change:
                    if keys[pygame.K_LSHIFT]:
                        self.quickscroll += dt
                        change *= 4 if self.quickscroll > 2 else (3 if self.quickscroll > 1 else 2)
                    elif keys[pygame.K_LALT]:
                        change *= 0.5
                    self.player.pos = max(0.0, min(self.track_length, self.player.pos + change))
                    self.trackpos = self.player.pos
                else:
                    self.quickscroll = 0
        # ctrl+up/down grows the selection like the game
        if (keys[pygame.K_LCTRL] or keys[pygame.K_RCTRL]) and (keys[pygame.K_UP] or keys[pygame.K_DOWN]):
            if self.paused:
                change = 0.03125 * 30 * dt * (1 if keys[pygame.K_UP] else -1)
                self.player.pos = max(0.0, min(self.track_length, self.player.pos + change))
                self.trackpos = self.player.pos
            if self.sel_a < 0 and self.sel_b < 0:
                self.sel_a = self.sel_b = self.trackpos
                self.sel_side = -1 if keys[pygame.K_UP] else 1
            elif self.sel_side == -1:
                self.sel_a = self.trackpos
            else:
                self.sel_b = self.trackpos

        if self.tl_drag is not None and pygame.mouse.get_pressed()[0]:
            self.timeline_drag(mx, my)

        # right-drag erase
        if (
            self.drag
            and self.drag.get("mode") == 4
            and pygame.mouse.get_pressed()[2]
            and self.lane_at(mx, my) == self.instrument
        ):
            self.erase_at(mx, my)

        # autoplay hit flashes on all three lanes (no sound)
        if self.player.playing and self.trackpos > prev:
            for inst, ch in self.charts.items():
                if self.pt is not None and inst == self.pt["inst"]:
                    continue
                for n in ch.notes:
                    if prev < n[0] <= self.trackpos:
                        self.hit_timers[inst][min(n[1], 2)] = 5
                        self.hit_cool[inst][min(n[1], 2)] = True
                        if inst == 2:
                            self.ralsei_clap = n[2] <= n[0]  # taps are his clap notes
                    elif n[0] > self.trackpos:
                        break
        if self.player.playing:
            # held notes keep their beam lit
            tp = self.trackpos
            for inst, ch in self.charts.items():
                if self.pt is not None and inst == self.pt["inst"]:
                    continue
                for n in ch.notes:
                    if n[0] > tp:
                        break
                    if n[2] > tp:
                        tm = self.hit_timers[inst]
                        if tm[min(n[1], 2)] <= 1:  # bounce 3 -> 1 like the game (wobble)
                            tm[min(n[1], 2)] = 3 + 30 * dt
        if self.pt is not None:
            self.playtest_update()
        for tm in self.hit_timers.values():
            for i in range(3):
                tm[i] = max(0.0, tm[i] - 30 * dt)
        for i in range(2):
            self.pressed[i] += 30 * dt

        if time.time() - self.autosave_t > 120:
            self.autosave_t = time.time()
            if self.any_dirty():
                try:
                    self.save_project(self.autosave_path())
                except OSError:
                    pass

    def draw(self):
        self.screen.fill(C["black"])
        if self.state == "editor" and self.pt is not None:
            self.draw_playtest()
            return
        try:
            self._draw()
        finally:
            if getattr(self, "fade_in", 0) > 0:
                black = pygame.Surface(self.screen.get_size())
                black.set_alpha(int(255 * self.fade_in))
                self.screen.blit(black, (0, 0))

    def _draw(self):
        if self.state == "menu":
            self.draw_menu()
        else:
            self.draw_editor()
        if self.message and time.time() - self.message_time < 4:
            if self.state == "menu":
                self.text(10, H - self.line_h() - 2, self.message, C["white"])
            else:
                self.text_outlined(10, 38, self.message, C["white"])

    def draw_menu(self):
        """The song menu is drawn on a 640x360 page and shown at 2x (3x on a 1080p screen)."""
        MW, MH = 640, 360
        page = pygame.Surface((MW, MH))
        page.fill(C["black"])
        real, self.screen = self.screen, page
        try:
            visible = 10
            items = [
                f"{sid:02d} - {self.infos[sid]['name']}"
                + ("" if sid in self.song_ids_with_charts else "  (no chart)")
                for sid in self.menu_items
            ] + ["+ NEW CHART from a song file (easy)", "+ Open a mod chart folder (ERS / .neo)", "Quit"]
            top = max(0, min(self.menu_sel - visible // 2, len(items) - visible))
            shown = items[top : top + visible]
            widest = max((self.font.size(t)[0] for t in items), default=0)
            x, y = max(24, (MW - widest) // 2), 24
            for i, t in enumerate(shown):
                sel = (i + top) == self.menu_sel
                col = C["yellow"] if sel else C["white"]
                if sel:
                    # the SOUL, 20 px left of the text like the game's track select
                    hy = y + i * 16
                    if not self.sprites.draw(page, "spr_heart", 0, x - 20, hy):
                        pygame.draw.polygon(page, C["red"], [(x - 16, hy + 4), (x - 8, hy + 8), (x - 16, hy + 12)])
                self.text(x, y + i * 16, t, col)
            if top > 0:
                self.text(MW // 2, y - 14, "...", C["gray"], "center")
            if top + visible < len(items):
                self.text(MW // 2, y + visible * 16, "...", C["gray"], "center")
            cx, cy = MW // 2, 236
            sid = self.menu_items[self.menu_sel] if self.menu_sel < len(self.menu_items) else -1
            voc = sid in (0, 1, 2, 3, 10, 12, 15) or sid < 0 or sid >= 12
            for inst, dx in ((1, -100), (0, 0), (2, 100)):
                on = self.instrument == inst
                col = MENU_COLOR[inst] if on else merge(MENU_COLOR[inst], C["black"], 0.5)
                label = INST_LABEL[inst] if inst != 2 or voc else "TAMBOURINE"
                if on:
                    walk = {
                        0: "spr_board_kris_walk_down",
                        1: "spr_board_susie_walk_down",
                        2: "spr_board_ralsei_walk_down",
                    }[inst]
                    if not self.sprites.draw(page, walk, 0, cx + dx - 8, cy - 20):
                        pygame.draw.rect(page, col, (cx + dx - 6, cy - 18, 12, 14))
                self.text(cx + dx, cy, label, col, "center")
            hint = [
                "Up/Down: Song   Left/Right: Who   Z/Enter: Open   Del: Delete",
                ("F2: Game folder" if self.is_bundled() else "F2: Set folders")
                + "   M: Music   U: Updates "
                + ("on" if self.cfg.get("check_updates", True) else "off")
                + "   Esc: Quit",
            ]
            for i, t in enumerate(hint):
                self.text(MW // 2, 286 + i * 18, t, C["gray"], "center")
            if not self.cfg.get("game_dir"):
                self.text(MW // 2, 326, "Pick your chapter5_windows folder: press F2", C["red"], "center")
            elif self.updater.progress is not None:
                self.text(MW // 2, 326, f"Downloading update... {int(self.updater.progress * 100)}%", C["yellow"], "center")
            self.text(MW - 4, MH - 14, "v" + VERSION if VERSION != "dev" else "dev build", C["gray"], "right")
        finally:
            self.screen = real
        real.blit(pygame.transform.scale(page, (W, H)), (0, 0))

    SFX = (
        "snd_menumove",
        "snd_select",
        # playtest: hurt, countdown and the results screen
        "snd_hurt1",
        "snd_orchhit",
        "snd_bell",
        "snd_impact",
        "snd_closet_impact",
        "snd_punchmed",
        "snd_bump",
        "snd_drumroll",
        "snd_board_text_main_end",
        "snd_splat",
        "snd_coin",
        "snd_applause_single",
        "snd_crowd_cheer_single",
        "snd_explosion_mmx",
    )

    def load_sfx(self):
        """Menu sounds: bundle/sounds, else sounds/ next to the program, else read from data.win
        (and cached in sounds/)."""
        self.sfx = {}
        dirs = [d for d in (config.bundled("sounds"), os.path.join(config.app_dir(), "sounds")) if d]
        missing = [
            n
            for n in self.SFX
            if not any(os.path.exists(os.path.join(d, n + ext)) for d in dirs for ext in (".wav", ".ogg"))
        ]
        p = self.cfg.get("data_win")
        if missing and p and os.path.exists(p):
            try:
                from .datawin import extract_sounds, sound_ext

                cache = os.path.join(config.app_dir(), "sounds")
                os.makedirs(cache, exist_ok=True)
                for name, data in extract_sounds(p, missing).items():
                    with open(os.path.join(cache, name + sound_ext(data)), "wb") as f:
                        f.write(data)
                if cache not in dirs:
                    dirs.append(cache)
            except Exception:
                pass
        for n in self.SFX:
            for d, ext in ((d, ext) for d in dirs for ext in (".wav", ".ogg")):
                fp = os.path.join(d, n + ext)
                if os.path.exists(fp):
                    try:
                        self.sfx[n] = pygame.mixer.Sound(fp)
                    except Exception:
                        pass
                    break

    def play_sfx(self, name, volume=1.0, pitch=1.0, restart=False):
        """snd_play_x: a sound effect at a volume and pitch (pitch resamples it, like GameMaker)."""
        s = getattr(self, "sfx", {}).get(name)
        if s is None:
            return
        try:
            if pitch != 1.0:
                key = (name, round(pitch, 4))
                cache = self.__dict__.setdefault("_pitched", {})
                if key not in cache:
                    import numpy as np

                    a = pygame.sndarray.array(s)
                    idx = np.arange(0, len(a), pitch).astype(int)
                    cache[key] = pygame.sndarray.make_sound(np.ascontiguousarray(a[idx]))
                s = cache[key]
            if restart:
                s.stop()
            ch = s.play()
            if ch is not None:
                ch.set_volume(volume)
        except Exception:
            pass

    def let_sfx_play(self, name, at_least=0.0):
        """Keep drawing until a short sound has played, so loading a song right after
        doesn't make it stutter."""
        s = getattr(self, "sfx", {}).get(name)
        end = time.perf_counter() + max(at_least, min(s.get_length(), 0.5) if s is not None else 0)
        while time.perf_counter() < end:
            pygame.event.pump()
            self.draw()
            self.present()
            self.clock.tick(60)

    def stop_sfx(self, name):
        s = getattr(self, "sfx", {}).get(name)
        if s is not None:
            s.stop()

    def play_music(self, filename, volume=1.0):
        """A looping track from the game's mus folder (the results screen's music)."""
        try:
            pygame.mixer.music.load(os.path.join(self.cfg.get("mus_dir") or "", filename))
            pygame.mixer.music.set_volume(volume)
            pygame.mixer.music.play(-1)
        except (pygame.error, OSError):
            pass

    def stop_music(self):
        try:
            pygame.mixer.music.stop()
        except pygame.error:
            pass

    def set_window_icon(self):
        """Window icon: Dess's guitar from your Sprites folder (the game's art isn't shipped with the tool)."""
        icon = window_icon_surface(self.sprites)
        if icon is not None:
            pygame.display.set_icon(icon)

    def draw_editor(self):
        scr = self.screen
        tp = self.trackpos
        if self.cfg.get("stage_bg", True):
            self.sprites.draw(scr, "spr_rhythmgame_bg", 1, 0, 100)
            self.draw_spotlights()
        self.draw_miss_glow()
        if self.cfg.get("stage_bg", True):
            self.draw_side_spotlights()
        self.draw_performers()
        if self.pt is None:
            self.draw_tempo_gutter()
        for inst in (1, 0, 2):
            self.draw_lane(inst)
        self.draw_score_bar()
        if self.pt is not None:
            self.draw_miss_spots()
            self.draw_lyric_line()
            return
        self.draw_event_markers()

        self.draw_lyric_line()

        # scrollbar
        red = C["red"]
        pygame.draw.rect(scr, red, (615, 455, 11, 11))
        pygame.draw.rect(scr, red, (615, 15, 11, 11))
        pygame.draw.rect(scr, red, (618, 20, 5, 441))
        L = self.track_length or 1
        remcol = C["red"] if self.rem_mode else C["gray"]

        def sy(t, a=459, b=19):
            return a + (b - a) * (t / L)

        if self.last_pause >= 0:
            self.draw_arrow(602, sy(self.last_pause), remcol, 1)
        if self.rem_pos >= 0:
            self.draw_arrow(602, sy(self.rem_pos), remcol, 0)
            y = self.t_to_y(self.rem_pos)
            for cx in LANE_X.values():
                pygame.draw.line(scr, remcol, (cx - 45, y), (cx + 45, y))
        if self.sel_a >= 0 and self.sel_b >= 0:
            a, b = sy(min(self.sel_a, self.sel_b)) - 1, sy(max(self.sel_a, self.sel_b)) - 1
            srf = pygame.Surface((21, max(1, int(a - b))), pygame.SRCALPHA)
            srf.fill((255, 255, 255, 64))
            scr.blit(srf, (610, b))
            pygame.draw.rect(scr, C["white"], (610, b, 21, max(1, a - b)), 1)
        # walker on the song bar, one step per beat
        head_y = sy(max(0.0, tp), 452, 12)
        walk = WALK_SPRITE[self.instrument]
        frame = int(tp / (60.0 / self.tempo.bpm_at(tp)))
        if self.sprites.has(walk):
            self.sprites.draw(scr, walk, frame, 612, head_y - 1, color=(0, 0, 0))
            self.sprites.draw(scr, walk, frame, 612, head_y + 1, color=(0, 0, 0))
            self.sprites.draw(scr, walk, frame, 612, head_y)
        else:
            pygame.draw.rect(scr, C["black"], (611, head_y - 1, 18, 18))
            pygame.draw.rect(scr, MENU_COLOR[self.instrument], (612, head_y, 16, 16))

        if self.paused:
            self.draw_mouse_edit()
        self.draw_typing_box()
        self.draw_panel()
        self.draw_timeline()
        if self.show_help:
            self.draw_help()

    def draw_help(self):
        lines = [
            ("HOW TO CHART", C["yellow"]),
            ("", None),
            ("1. Click a lane: Susie, Kris or Ralsei.", C["white"]),
            ("2. SPACE plays and pauses. Notes only change while paused.", C["white"]),
            ("3. Paused, inside the lane box:", C["white"]),
            ("   left click = add   right click = delete", C["gray"]),
            ("   drag = move   Shift+drag = make it longer", C["gray"]),
            ("   Ctrl+click = Kris's high note   Ctrl+Z = undo", C["gray"]),
            ("4. F4 playtests Kris (Z / X) to check how it feels.", C["white"]),
            ("5. Ctrl+S saves.  Ctrl+E exports Enhanced Rhythm Songs + NEO.", C["white"]),
            ("", None),
            ("Lyrics and events: the timeline at the bottom. Double-click", C["white"]),
            ("   to add or edit, drag to move, right-click to delete.", C["gray"]),
            ("Click a name (SUSIE / KRIS / RALSEI) to look at their chart.", C["white"]),
            ("Tab = all keys   F1 = this help", C["gray"]),
            ("Press F1 or click to close", C["yellow"]),
        ]
        lh = self.line_h() + 2
        w = max(self.font.size(t)[0] for t, _ in lines) + 32
        h = lh * len(lines) + 24
        x0, y0 = max(4, (GAME_W - w) // 2), 60
        box = pygame.Surface((w, h), pygame.SRCALPHA)
        box.fill((0, 0, 0, 225))
        self.screen.blit(box, (x0, y0))
        pygame.draw.rect(self.screen, C["white"], (x0, y0, w, h), 2)
        for i, (t, col) in enumerate(lines):
            if t:
                self.text(x0 + 16, y0 + 12 + i * lh, t, col)

    def draw_typing_box(self):
        """A clear prompt while typing a BPM or time signature, so it's obvious what keys do."""
        if self.typecon not in (1, 2):
            return
        lh = self.line_h()
        what = "BPM" if self.typecon == 2 else "time signature (like 7/8)"
        lines = [
            (f"New {what} at {self.typetime:.2f}s:", C["white"]),
            (self.typestring + "  ", C["yellow"]),
            ("Enter / Space / click = OK   Esc = cancel", C["gray"]),
            ("Leave it empty to remove the change here", C["gray"]),
        ]
        w = max(self.font.size(t)[0] for t, _ in lines) + 24
        h = lh * len(lines) + 16
        x0, y0 = (GAME_W - w) // 2, 150
        box = pygame.Surface((w, h), pygame.SRCALPHA)
        box.fill((0, 0, 0, 230))
        self.screen.blit(box, (x0, y0))
        pygame.draw.rect(self.screen, C["yellow"], (x0, y0, w, h), 1)
        for i, (t, c) in enumerate(lines):
            if i == 1:
                draw_text_box(
                    self, pygame.Rect(x0 + 6, y0 + 5 + lh, w - 12, lh), self.typestring, self.typepos, c
                )
            else:
                self.text(x0 + 12, y0 + 8 + i * lh, t, c)

    def draw_mouse_edit(self):
        scr = self.screen
        mx, my = self.mouse_pos()
        if self.typecon in (1, 2):
            y = self.t_to_y(self.typetime)
            pygame.draw.line(scr, C["yellow"], (10, y), (115, y))
        inst = self.lane_at(mx, my)
        if inst is not None and not self.scrolling:
            cx = LANE_X[inst]
            xstart = cx - 40 if inst == 2 else cx - 35
            xwidth = 30 if inst == 2 else 40
            rx = xwidth - 10
            t = self.mouse_pos_time(my)
            yh = self.t_to_y(t)
            side = self.mouse_side(mx, inst)
            d = self.drag if inst == self.instrument else None
            notes = self.charts[inst].notes
            if d and d["mode"] == 2 and 0 <= d["i"] < len(notes):
                n = notes[d["i"]]
                ny = self.t_to_y(n[0])
                lx = self.note_x(n[1], inst)
                top, bot = sorted((yh, ny))
                pygame.draw.rect(scr, C["white"], (lx - 3, top, 7, bot - top))
            if d and d["mode"] == 1 and 0 <= d["i"] < len(notes):
                n = notes[d["i"]]
                ny = self.t_to_y(n[0])
                nx = n[1] * xwidth
                pygame.draw.rect(scr, C["yellow"], (xstart + nx - 2, ny - 5, rx + 5, 11))
                pygame.draw.rect(scr, C["gray"], (xstart + nx, ny - 3, rx + 1, 7))
            elif self.note_at(mx, my, inst) >= 0:
                pygame.draw.rect(scr, C["yellow"], (xstart + side * xwidth, yh - 3, rx + 1, 7))
            r = (
                (cx - 45, yh - 3, 91, 7)
                if (inst == 1 and side == 2)
                else (xstart + side * xwidth, yh - 3, rx + 1, 7)
            )
            pygame.draw.rect(scr, C["red"], r, 0 if pygame.mouse.get_pressed()[0] else 1)
        elif mx <= 115:
            raw = self.y_to_t(my)
            t = round_to_beat(raw, self.tempo.bpm_at(raw), 2, self.tempo.segment_at(raw)[0])
            y = self.t_to_y(t)
            keys = pygame.key.get_pressed()
            col = (
                C["red"]
                if (keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT])
                else C["aqua"]
                if (keys[pygame.K_LCTRL] or keys[pygame.K_RCTRL])
                else C["dark"]
            )
            pygame.draw.rect(scr, col, (10, y, 106, 2))

    def open_window(self):
        if self.fullscreen:
            pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            return
        pygame.display.set_mode(WINDOW_SIZE, pygame.RESIZABLE)
        try:
            desk = pygame.display.get_desktop_sizes()[0]
            if desk[0] <= WINDOW_SIZE[0] or desk[1] <= WINDOW_SIZE[1]:
                pygame.Window.from_display_module().maximize()
        except Exception:
            pass

    def present(self):
        win = pygame.display.get_surface()
        ww, wh = win.get_size()
        s = min(ww / W, wh / H)
        sw, sh = int(W * s), int(H * s)
        ox, oy = (ww - sw) // 2, (wh - sh) // 2
        self.view = (ox, oy, s)
        if (sw, sh) == (W, H):
            win.blit(self.screen, (0, 0))
        else:
            if ox or oy:
                win.fill((0, 0, 0))
            win.blit(pygame.transform.scale(self.screen, (sw, sh)), (ox, oy))
        pygame.display.flip()

    def to_canvas(self, pos):
        ox, oy, s = self.view
        return int((pos[0] - ox) / s), int((pos[1] - oy) / s)

    def mouse_pos(self):
        return self.to_canvas(pygame.mouse.get_pos())

    def map_event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_F11:
            self.fullscreen = not self.fullscreen
            self.open_window()
            return None
        if e.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION):
            d = dict(e.dict)
            d["pos"] = self.to_canvas(e.pos)
            if "rel" in d:
                s = self.view[2]
                d["rel"] = (int(d["rel"][0] / s), int(d["rel"][1] / s))
            return pygame.event.Event(e.type, d)
        return e

    def run(self):
        if not self.cfg.get("game_dir"):
            self.draw()
            self.present()
            self.dialogs.info(
                "Rhythm Chart Studio",
                "Pick your DELTARUNE chapter5_windows folder (the one with data.win). "
                "You can change it later with F2 on the song menu.",
            )
            if self.is_bundled():
                self.pick_game_folder(first=True)
            else:
                self.setup_folders()
        running = True
        while running:
            dt = min(self.clock.tick(60) / 1000.0, 0.1)
            for e in pygame.event.get():
                e = self.map_event(e)
                if e is None:
                    continue
                if e.type == pygame.QUIT:
                    self.request_quit()
                elif self.state == "menu":
                    self.handle_menu_event(e)
                else:
                    self.handle_editor_event(e)
            want = (500, 35) if self.typecon else (0, 0)
            if pygame.key.get_repeat() != want:
                pygame.key.set_repeat(*want)  # hold Backspace while typing
            self.update_check()
            if self.quitting:
                running = False
            self.update(dt)
            self.menu_music()
            self.draw()
            self.present()
        pygame.mixer.music.stop()
        self.cfg["notespeed"] = self.cfg.get("notespeed", 150)
        self.cfg.save()
        pygame.quit()


def main():
    import traceback

    try:
        App().run()
    except Exception:
        tb = traceback.format_exc()
        path = os.path.join(config.app_dir(), "error_log.txt")
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n" + tb + "\n")
        except OSError:
            pass
        try:
            import tkinter
            from tkinter import messagebox

            tkinter.Tk().withdraw()
            messagebox.showerror(
                "Rhythm Chart Studio crashed", f"Details were saved to {path}\n\n{tb[-1500:]}"
            )
        except Exception:
            print(tb)
