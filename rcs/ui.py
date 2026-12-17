"""Dialogs drawn inside the editor window: prompts, yes/no, messages, forms and a file browser.
Each call blocks until it's answered."""

import os
import string
import sys
import time

import pygame

BG = (14, 14, 24)
EDGE = (110, 110, 160)
FIELD = (28, 28, 44)
FIELD_ON = (44, 44, 72)
WHITE = (255, 255, 255)
GRAY = (150, 150, 160)
DIM = (90, 90, 110)
YELLOW = (255, 255, 0)
RED = (255, 80, 80)
SEL = (60, 60, 20)


def wrap(font, text, width):
    out = []
    for para in str(text).split("\n"):
        line = ""
        for word in para.split(" "):
            test = (line + " " + word) if line else word
            if font.size(test)[0] <= width or not line:
                line = test
            else:
                out.append(line)
                line = word
        out.append(line)
    return out


def clipboard_text():
    try:
        return pygame.scrap.get_text() or ""
    except Exception:
        return ""


def edit_key(value, pos, e):
    """Cursor keys for a one-line text box. Returns (value, pos), or None if the key isn't one."""
    pos = len(value) if pos is None else max(0, min(pos, len(value)))
    k, ctrl = e.key, e.mod & pygame.KMOD_CTRL
    if k == pygame.K_LEFT:
        if ctrl:  # a word at a time
            while pos and value[pos - 1] == " ":
                pos -= 1
            while pos and value[pos - 1] != " ":
                pos -= 1
            return value, pos
        return value, max(0, pos - 1)
    if k == pygame.K_RIGHT:
        if ctrl:
            while pos < len(value) and value[pos] != " ":
                pos += 1
            while pos < len(value) and value[pos] == " ":
                pos += 1
            return value, pos
        return value, min(len(value), pos + 1)
    if k == pygame.K_HOME:
        return value, 0
    if k == pygame.K_END:
        return value, len(value)
    if k == pygame.K_BACKSPACE:
        return (value[: pos - 1] + value[pos:], pos - 1) if pos else (value, pos)
    if k == pygame.K_DELETE:
        return value[:pos] + value[pos + 1 :], pos
    return None


def insert_text(value, pos, txt):
    pos = len(value) if pos is None else max(0, min(pos, len(value)))
    return value[:pos] + txt + value[pos:], pos + len(txt)


def _scroll_start(app, rect, value, pos):
    """First character shown in a box, so the caret stays in view."""
    pos = len(value) if pos is None else max(0, min(pos, len(value)))
    start = 0
    while start < pos and app.font.size(value[start:pos])[0] > rect.w - 14:
        start += 1
    return start


def caret_at(app, rect, value, pos, mx):
    """The caret position for a click at x = mx in a box drawn by draw_text_box."""
    start = _scroll_start(app, rect, value, pos)
    x = mx - (rect.x + 6)
    best, best_d = start, abs(x)
    for i in range(start + 1, len(value) + 1):
        d = abs(app.font.size(value[start:i])[0] - x)
        if d < best_d:
            best, best_d = i, d
    return best


def draw_text_box(app, rect, value, pos, color, caret_on=True):
    """value in rect with a caret at pos, scrolled so the caret stays in view.
    The box is remembered so a click in it can move the caret (see caret_at)."""
    start = _scroll_start(app, rect, value, pos)
    pos = len(value) if pos is None else max(0, min(pos, len(value)))
    clip = app.screen.get_clip()
    app.screen.set_clip(rect.clip(clip) if clip else rect)
    app.text(rect.x + 6, rect.y + 3, value[start:], color)
    if caret_on and int(time.time() * 2) % 2 == 0:
        x = rect.x + 6 + app.font.size(value[start:pos])[0]
        pygame.draw.line(app.screen, color, (x, rect.y + 3), (x, rect.y + 3 + app.line_h() - 2), 2)
    app.screen.set_clip(clip)
    if caret_on:
        app.text_box_rect = pygame.Rect(rect)


class KeyRepeat:
    """Held keys repeat while typing (hold Backspace to delete a run of letters)."""

    def __enter__(self):
        self.old = pygame.key.get_repeat()
        pygame.key.set_repeat(400, 35)

    def __exit__(self, *a):
        pygame.key.set_repeat(*self.old)


class Field:
    """kind: text | number | int | choice | list. `suggest(values)` gives picks shown under a
    text field; `preview(values)` gives a Surface shown next to the form."""

    def __init__(
        self, key, label, value="", kind="text", options=None, hint="", suggest=None, kind_of=None, validate=None
    ):
        self.key, self.label, self.kind, self.hint = key, label, kind, hint
        self.kind_of = kind_of  # kind_of(values): the kind can follow another field (text or number)
        self.validate = validate  # validate(value, values): "" if fine, else what's wrong
        self.options = list(options or [])
        self.value = str(value) if value is not None else ""
        self.suggest = suggest
        self.scroll = 0
        self.pos = None  # cursor; None = at the end


class InAppDialogs:
    def __init__(self, app):
        self.app = app

    # ------------------------------------------------------------- public API
    def info(self, title, msg):
        self._message(title, msg, [("OK", True)])

    def yes_no(self, title, msg):
        return bool(
            self._message(
                title, msg, [("Yes", True), ("No", False)], keys={pygame.K_y: True, pygame.K_n: False}
            )
        )

    def ask_string(self, title, prompt, initial=""):
        r = self.form(title, [Field("v", prompt, initial)])
        return None if r is None else r["v"]

    def ask_int(self, title, prompt, initial=0):
        r = self.form(title, [Field("v", prompt, initial, kind="int")])
        return None if r is None else int(r["v"])

    def ask_float(self, title, prompt, initial=0.0):
        r = self.form(title, [Field("v", prompt, initial, kind="number")])
        return None if r is None else float(r["v"])

    def open_file(self, title, types, initial=""):
        exts = set()
        for _, pat in types:
            for p in pat.split():
                if p not in ("*.*", "*"):
                    exts.add(p.replace("*", "").lower())
        return self._browse(title, initial, exts, folder=False)

    def folder(self, title, initial=""):
        return self._browse(title, initial, set(), folder=True)

    # ------------------------------------------------------------- loop helpers
    def _frame_start(self):
        """Snapshot of the editor behind the dialog, dimmed."""
        snap = self.app.screen.copy()
        shade = pygame.Surface(snap.get_size(), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 150))
        snap.blit(shade, (0, 0))
        return snap

    def _events(self):
        out = []
        for e in pygame.event.get():
            e = self.app.map_event(e)
            if e is None:
                continue
            if e.type == pygame.QUIT:
                pygame.event.post(pygame.event.Event(pygame.QUIT))  # let the main loop see it too
                return None
            out.append(e)
        return out

    def _box(self, w, h):
        W, H = self.app.screen.get_size()
        r = pygame.Rect((W - w) // 2, (H - h) // 2, w, h)
        pygame.draw.rect(self.app.screen, BG, r)
        pygame.draw.rect(self.app.screen, EDGE, r, 2)
        return r

    def _button(self, rect, label, hot=False):
        scr = self.app.screen
        pygame.draw.rect(scr, (70, 70, 110) if hot else (40, 40, 64), rect)
        pygame.draw.rect(scr, EDGE, rect, 1)
        self.app.text(rect.centerx, rect.y + (rect.h - self.app.line_h()) // 2, label, WHITE, "center")

    def _tick(self):
        self.app.present()
        pygame.time.wait(15)

    # ------------------------------------------------------------- message / yes-no
    def _message(self, title, msg, buttons, keys=None):
        app, lh = self.app, self.app.line_h()
        snap = self._frame_start()
        lines = wrap(app.font, msg, 620)
        w = 680
        h = 60 + lh * len(lines) + 50
        sel = 0
        while True:
            evs = self._events()
            if evs is None:
                return buttons[-1][1]
            app.screen.blit(snap, (0, 0))
            r = self._box(w, min(h, app.screen.get_height() - 20))
            app.text(r.x + 20, r.y + 14, title, YELLOW)
            for i, ln in enumerate(lines):
                app.text(r.x + 20, r.y + 44 + i * lh, ln, WHITE)
            rects = []
            bx = r.right - 20
            for label, _ in reversed(buttons):
                bw = max(90, app.font.size(label)[0] + 30)
                rr = pygame.Rect(bx - bw, r.bottom - 40, bw, 28)
                rects.insert(0, rr)
                bx -= bw + 10
            for i, (label, _) in enumerate(buttons):
                self._button(rects[i], label, i == sel)
            for e in evs:
                if e.type == pygame.KEYDOWN:
                    if keys and e.key in keys:
                        return keys[e.key]
                    if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                        return buttons[sel][1]
                    if e.key == pygame.K_ESCAPE:
                        return buttons[-1][1]
                    if e.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_TAB):
                        sel = (sel + (1 if e.key != pygame.K_LEFT else -1)) % len(buttons)
                elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                    for i, rr in enumerate(rects):
                        if rr.collidepoint(e.pos):
                            return buttons[i][1]
                elif e.type == pygame.MOUSEMOTION:
                    for i, rr in enumerate(rects):
                        if rr.collidepoint(e.pos):
                            sel = i
            self._tick()

    # ------------------------------------------------------------- forms
    def form(self, title, fields, preview=None, note=""):
        """Fields in one box. Tab / Up / Down move between fields, Enter = OK, Esc = cancel.
        Returns {key: value} or None."""
        app, lh = self.app, self.app.line_h()
        snap = self._frame_start()
        cur = next((i for i, f in enumerate(fields) if f.kind != "choice"), 0)
        err = ""
        pygame.key.start_text_input()
        repeat = KeyRepeat()
        repeat.__enter__()
        try:
            while True:
                evs = self._events()
                if evs is None:
                    return None
                values = {f.key: f.value for f in fields}
                self._sync_kinds(fields)
                app.screen.blit(snap, (0, 0))
                prev_surf = preview(values) if preview else None
                w = 720 + (180 if prev_surf is not None else 0)
                # layout
                rows = []
                y = 50
                for f in fields:
                    label_lines = wrap(app.font, f.label, 660)
                    hint_lines = wrap(app.font, f.hint, 660) if f.hint else []
                    sugg = f.suggest(values) if f.suggest else []
                    sh = min(len(sugg), 6) * lh + (4 if sugg else 0)
                    hgt = len(label_lines) * lh + lh + 10 + len(hint_lines) * lh + sh + 10
                    rows.append((f, y, label_lines, hint_lines, sugg))
                    y += hgt
                note_lines = wrap(app.font, note, 660) if note else []
                h = y + len(note_lines) * lh + 60
                r = self._box(w, min(h, app.screen.get_height() - 10))
                app.text(r.x + 20, r.y + 14, title, YELLOW)
                hit = []  # (rect, action)
                for i, (f, fy, label_lines, hint_lines, sugg) in enumerate(rows):
                    yy = r.y + fy
                    for ln in label_lines:
                        app.text(r.x + 20, yy, ln, WHITE if i == cur else GRAY)
                        yy += lh
                    if f.kind == "choice":
                        bx = r.x + 20
                        for opt in f.options:
                            bw = app.font.size(opt)[0] + 24
                            rr = pygame.Rect(bx, yy, bw, lh + 6)
                            on = opt == f.value
                            pygame.draw.rect(app.screen, (80, 80, 130) if on else FIELD, rr)
                            pygame.draw.rect(app.screen, YELLOW if (on and i == cur) else EDGE, rr, 1)
                            app.text(rr.x + 12, rr.y + 3, opt, WHITE if on else GRAY)
                            hit.append((rr, ("choice", i, opt)))
                            bx += bw + 6
                    else:
                        rr = pygame.Rect(r.x + 20, yy, 680, lh + 6)
                        pygame.draw.rect(app.screen, FIELD_ON if i == cur else FIELD, rr)
                        pygame.draw.rect(app.screen, YELLOW if i == cur else EDGE, rr, 1)
                        draw_text_box(app, rr, f.value, f.pos if i == cur else None, WHITE, i == cur)
                        hit.append((rr, ("focus", i, f.pos if i == cur else None)))
                    yy += lh + 10
                    for ln in hint_lines:
                        app.text(r.x + 20, yy, ln, DIM)
                        yy += lh
                    if sugg:
                        f.scroll = max(0, min(f.scroll, len(sugg) - 6))
                        for s in sugg[f.scroll : f.scroll + 6]:
                            rr = pygame.Rect(r.x + 30, yy, 660, lh)
                            if s == f.value:
                                pygame.draw.rect(app.screen, SEL, rr)
                            app.text(rr.x + 4, rr.y, s, YELLOW if s == f.value else GRAY)
                            hit.append((rr, ("pick", i, s)))
                            yy += lh
                        hit.append((pygame.Rect(r.x + 30, yy - 6 * lh, 660, 6 * lh), ("scroll", i)))
                for ln in note_lines:
                    app.text(
                        r.x + 20, r.bottom - 50 - len(note_lines) * lh + note_lines.index(ln) * lh, ln, DIM
                    )
                if prev_surf is not None:
                    pr = pygame.Rect(r.right - 190, r.y + 50, 170, 170)
                    pygame.draw.rect(app.screen, (0, 0, 0), pr)
                    pygame.draw.rect(app.screen, EDGE, pr, 1)
                    s = prev_surf
                    k = min(1.0, 160 / max(1, s.get_width()), 160 / max(1, s.get_height()))
                    if k < 1:
                        s = pygame.transform.scale(s, (int(s.get_width() * k), int(s.get_height() * k)))
                    app.screen.blit(s, (pr.centerx - s.get_width() // 2, pr.centery - s.get_height() // 2))
                ok = pygame.Rect(r.right - 220, r.bottom - 40, 95, 28)
                cancel = pygame.Rect(r.right - 115, r.bottom - 40, 95, 28)
                self._button(ok, "OK", True)
                self._button(cancel, "Cancel")
                if err:
                    app.text(r.x + 20, r.bottom - 36, err, RED)
                app.text(
                    r.x + 20 if not err else r.x + 20,
                    r.bottom - 18 if err else r.bottom - 36,
                    "" if err else "Enter = OK   Esc = cancel   Tab = next",
                    DIM,
                )
                for e in evs:
                    self._sync_kinds(fields)
                    f = fields[cur]
                    if e.type == pygame.TEXTINPUT and f.kind != "choice":
                        txt = e.text
                        if f.kind == "int":
                            txt = "".join(c for c in txt if c.isdigit() or (c == "-" and "-" not in f.value))
                        elif f.kind == "number":
                            txt = "".join(
                                c for c in txt if c.isdigit() or (c == "." and "." not in f.value) or (c == "-" and "-" not in f.value)
                            )
                        f.value, f.pos = insert_text(f.value, f.pos, txt)
                        err = ""
                    elif e.type == pygame.KEYDOWN:
                        k = e.key
                        if k == pygame.K_ESCAPE:
                            return None
                        if k in (pygame.K_RETURN, pygame.K_KP_ENTER):
                            err = self._check(fields)
                            if not err:
                                return {fl.key: fl.value for fl in fields}
                        elif k in (pygame.K_TAB, pygame.K_DOWN) and not (e.mod & pygame.KMOD_SHIFT):
                            cur = (cur + 1) % len(fields)
                        elif k in (pygame.K_TAB, pygame.K_UP):
                            cur = (cur - 1) % len(fields)
                        elif k == pygame.K_v and (e.mod & pygame.KMOD_CTRL) and f.kind != "choice":
                            paste = clipboard_text().replace("\r", "").split("\n")[0]
                            if f.kind in ("int", "number"):
                                paste = "".join(c for c in paste if c.isdigit() or c in ".-")
                            f.value, f.pos = insert_text(f.value, f.pos, paste)
                        elif f.kind != "choice" and edit_key(f.value, f.pos, e) is not None:
                            f.value, f.pos = edit_key(f.value, f.pos, e)
                            err = ""
                        elif k in (pygame.K_LEFT, pygame.K_RIGHT) and f.kind == "choice" and f.options:
                            j = f.options.index(f.value) if f.value in f.options else 0
                            f.value = f.options[(j + (1 if k == pygame.K_RIGHT else -1)) % len(f.options)]
                    elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                        if ok.collidepoint(e.pos):
                            err = self._check(fields)
                            if not err:
                                return {fl.key: fl.value for fl in fields}
                        elif cancel.collidepoint(e.pos):
                            return None
                        for rr, act in hit:
                            if rr.collidepoint(e.pos):
                                if act[0] == "choice":
                                    cur = act[1]
                                    fields[act[1]].value = act[2]
                                elif act[0] == "focus":
                                    cur = act[1]
                                    fl = fields[cur]
                                    fl.pos = caret_at(app, rr, fl.value, act[2], e.pos[0])
                                elif act[0] == "pick":
                                    fields[act[1]].value = act[2]
                                    fields[act[1]].pos = None
                                    cur = act[1]
                                break
                    elif e.type == pygame.MOUSEWHEEL:
                        mp = app.mouse_pos()
                        for rr, act in hit:
                            if act[0] == "scroll" and rr.collidepoint(mp):
                                fields[act[1]].scroll -= e.y
                self._tick()
        finally:
            repeat.__exit__()
            pygame.key.stop_text_input()

    @staticmethod
    def _sync_kinds(fields):
        """Fields whose kind follows another one (an event value: text for a sprite,
        a number for shake and speed)."""
        values = {f.key: f.value for f in fields}
        for f in fields:
            if f.kind_of:
                kind = f.kind_of(values)
                if kind != f.kind and kind in ("number", "int"):
                    try:
                        float(f.value)
                    except ValueError:
                        f.value, f.pos = "", None  # a sprite name can't stay in a number box
                f.kind = kind

    @staticmethod
    def _check(fields):
        values = {f.key: f.value for f in fields}
        for f in fields:
            if f.validate:
                msg = f.validate(f.value, values)
                if msg:
                    return msg
            if f.kind == "int":
                try:
                    int(f.value)
                except ValueError:
                    return f"'{f.label.splitlines()[0][:30]}' needs a whole number"
            elif f.kind == "number":
                try:
                    float(f.value)
                except ValueError:
                    return f"'{f.label.splitlines()[0][:30]}' needs a number"
        return ""

    # ------------------------------------------------------------- file / folder browser
    def _browse(self, title, initial, exts, folder):
        app, lh = self.app, self.app.line_h()
        snap = self._frame_start()
        path = (
            initial
            if initial and os.path.isdir(initial)
            else (
                os.path.dirname(initial) if initial and os.path.isfile(initial) else os.path.expanduser("~")
            )
        )
        path = os.path.abspath(path)
        sel, top, typed = 0, 0, ""
        last_click = (0.0, -1)

        def listing(p):
            if p == "":  # Windows drive list
                return [(f"{d}:\\", True) for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]
            try:
                names = os.listdir(p)
            except OSError:
                return []
            dirs = sorted(
                (n for n in names if os.path.isdir(os.path.join(p, n)) and not n.startswith(".")),
                key=str.lower,
            )
            files = (
                []
                if folder
                else sorted(
                    (
                        n
                        for n in names
                        if os.path.isfile(os.path.join(p, n))
                        and (not exts or os.path.splitext(n)[1].lower() in exts)
                    ),
                    key=str.lower,
                )
            )
            return [("..", True)] + [(d, True) for d in dirs] + [(f, False) for f in files]

        def up(p):
            parent = os.path.dirname(p.rstrip("\\/"))
            if sys.platform.startswith("win") and (parent == p or len(p.rstrip("\\/")) <= 2):
                return ""
            return parent or p

        items = listing(path)
        while True:
            evs = self._events()
            if evs is None:
                return ""
            app.screen.blit(snap, (0, 0))
            W, H = app.screen.get_size()
            r = self._box(W - 160, H - 60)
            app.text(r.x + 20, r.y + 12, title, YELLOW)
            app.text(r.x + 20, r.y + 12 + lh + 4, path or "This PC", WHITE)
            # quick places
            home = os.path.expanduser("~")
            places = [
                (n, os.path.join(home, n))
                for n in ("Desktop", "Documents", "Downloads", "Music")
                if os.path.isdir(os.path.join(home, n))
            ]
            places = (
                [("Home", home)]
                + places
                + ([("This PC", "")] if sys.platform.startswith("win") else [("/", "/")])
            )
            px, py = r.x + 20, r.y + 2 * lh + 24
            place_rects = []
            for name, target in places:
                bw = app.font.size(name)[0] + 20
                pr = pygame.Rect(px, py, bw, lh + 6)
                self._button(pr, name, target == path)
                place_rects.append((pr, target))
                px += bw + 6
            rows = (r.h - 180) // lh
            list_r = pygame.Rect(r.x + 20, py + lh + 14, r.w - 40, rows * lh)
            pygame.draw.rect(app.screen, (8, 8, 14), list_r)
            sel = max(0, min(sel, len(items) - 1))
            if sel < top:
                top = sel
            if sel >= top + rows:
                top = sel - rows + 1
            for j, (name, is_dir) in enumerate(items[top : top + rows]):
                i = top + j
                rr = pygame.Rect(list_r.x, list_r.y + j * lh, list_r.w, lh)
                if i == sel:
                    pygame.draw.rect(app.screen, SEL, rr)
                label = name + ("\\" if is_dir and name != ".." and not name.endswith("\\") else "")
                app.text(rr.x + 6, rr.y, label, (140, 200, 255) if is_dir else WHITE)
            if not items or items == [("..", True)]:
                app.text(
                    list_r.x + 6,
                    list_r.y + lh,
                    "(nothing here" + ("" if folder else " with the right file type") + ")",
                    DIM,
                )
            hint = (
                "Enter / double-click = open   Backspace = up   Esc = cancel"
                if not folder
                else "Enter / double-click = open   Backspace = up   Esc = cancel"
            )
            app.text(r.x + 20, r.bottom - 66, hint, DIM)
            if exts:
                app.text(r.x + 20, r.bottom - 66 + lh, "Showing: " + " ".join(sorted(exts)), DIM)
            choose = pygame.Rect(r.right - 330, r.bottom - 40, 200, 28) if folder else None
            cancel = pygame.Rect(r.right - 115, r.bottom - 40, 95, 28)
            if folder:
                self._button(choose, "Use this folder", True)
            self._button(cancel, "Cancel")
            for e in evs:
                if e.type == pygame.KEYDOWN:
                    k = e.key
                    if k == pygame.K_ESCAPE:
                        return ""
                    if k == pygame.K_UP:
                        sel -= 1
                    elif k == pygame.K_DOWN:
                        sel += 1
                    elif k == pygame.K_PAGEUP:
                        sel -= rows
                    elif k == pygame.K_PAGEDOWN:
                        sel += rows
                    elif k == pygame.K_BACKSPACE:
                        path = up(path)
                        items, sel, top = listing(path), 0, 0
                    elif k in (pygame.K_RETURN, pygame.K_KP_ENTER) and items:
                        name, is_dir = items[sel]
                        if is_dir:
                            path = (
                                up(path)
                                if name == ".."
                                else (name if path == "" else os.path.join(path, name))
                            )
                            items, sel, top = listing(path), 0, 0
                        else:
                            return os.path.join(path, name)
                    elif folder and k == pygame.K_SPACE and path:
                        return path
                    elif e.unicode and e.unicode.isprintable():
                        # type to jump to a name
                        typed = e.unicode.lower()
                        for i, (name, _) in enumerate(items):
                            if name.lower().startswith(typed):
                                sel = i
                                break
                elif e.type == pygame.MOUSEWHEEL:
                    top = max(0, min(top - e.y * 3, max(0, len(items) - rows)))
                    sel = max(top, min(sel, top + rows - 1))
                elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                    if cancel.collidepoint(e.pos):
                        return ""
                    for pr, target in place_rects:
                        if pr.collidepoint(e.pos):
                            path = target
                            items, sel, top = listing(path), 0, 0
                    if folder and choose.collidepoint(e.pos) and path:
                        return path
                    if list_r.collidepoint(e.pos):
                        i = top + (e.pos[1] - list_r.y) // lh
                        if 0 <= i < len(items):
                            now = time.time()
                            double = last_click[1] == i and now - last_click[0] < 0.4
                            last_click = (now, i)
                            sel = i
                            if double:
                                name, is_dir = items[i]
                                if is_dir:
                                    path = (
                                        up(path)
                                        if name == ".."
                                        else (name if path == "" else os.path.join(path, name))
                                    )
                                    items, sel, top = listing(path), 0, 0
                                else:
                                    return os.path.join(path, name)
            self._tick()
