"""Self-update from GitHub Releases.

On start the exe asks GitHub for the latest release. If its tag is newer than this build's
version, the song menu offers to update: the new RhythmChartStudio.exe is downloaded next to
the running one, a small script waits for this exe to close, swaps the files and starts the
new one. Settings and caches live outside the exe, so they carry over.

Only a released exe updates itself: running from source, or a build without a version, never does.
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import urllib.request

from .version import VERSION

REPO = "XyxanDraws/Rhythm-Chart-Studio"
ASSET = "RhythmChartStudio.exe"
API = f"https://api.github.com/repos/{REPO}/releases/latest"


def parse_version(tag):
    """'v1.4.0' -> (1, 4, 0); None if it isn't a version."""
    tag = (tag or "").strip().lstrip("vV")
    try:
        return tuple(int(p) for p in tag.split("."))
    except ValueError:
        return None


def is_newer(latest, current):
    a, b = parse_version(latest), parse_version(current)
    return a is not None and b is not None and a > b


def can_update():
    """Only the released Windows exe replaces itself."""
    return getattr(sys, "frozen", False) and sys.platform == "win32" and parse_version(VERSION) is not None


def _get(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": "RhythmChartStudio/" + VERSION})
    return urllib.request.urlopen(req, timeout=timeout)


def clean_env():
    """This exe's environment without PyInstaller's own variables. The new exe is started
    from here, and if it inherits them it thinks it is part of this (closed) exe and looks
    for its deleted _MEI folder: "Failed to load Python DLL"."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("_PYI", "_MEIPASS"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


class Updater:
    def __init__(self):
        self.latest = None  # tag of a newer release, once found
        self.url = None
        self.size = 0
        self.progress = None  # 0..1 while downloading
        self.done = False  # downloaded and checked
        self.error = None
        self.asked = False  # the menu asked this session
        self.new_path = None

    # ---------------------------------------------------------------- check
    def check(self):
        """Look for a newer release in the background (never blocks the app)."""
        if can_update():
            threading.Thread(target=self._check, daemon=True).start()

    def _check(self):
        try:
            with _get(API, 5) as r:
                data = json.load(r)
            tag = data.get("tag_name", "")
            if not is_newer(tag, VERSION):
                return
            for a in data.get("assets", []):
                if a.get("name") == ASSET:
                    self.url, self.size = a["browser_download_url"], int(a.get("size") or 0)
                    self.latest = tag
                    return
        except Exception:
            pass  # offline or GitHub is busy: try again next start

    # ---------------------------------------------------------------- download
    def download(self):
        self.progress = 0.0
        threading.Thread(target=self._download, daemon=True).start()

    def _download(self):
        exe = sys.executable
        part = exe + ".download"
        try:
            with _get(self.url, 30) as r, open(part, "wb") as f:
                got = 0
                while True:
                    chunk = r.read(1 << 16)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    if self.size:
                        self.progress = min(1.0, got / self.size)
            with open(part, "rb") as f:
                ok = f.read(2) == b"MZ"
            if not ok or (self.size and os.path.getsize(part) != self.size):
                raise OSError("the download was incomplete")
            self.new_path = part
            self.done = True
        except Exception as e:  # noqa: BLE001  any failure just cancels the update
            self.error = str(e) or e.__class__.__name__
            try:
                os.remove(part)
            except OSError:
                pass
        finally:
            self.progress = None

    # ---------------------------------------------------------------- swap
    def apply(self):
        """Start the script that swaps in the new exe once this one has closed.
        The caller then quits the app."""
        exe = sys.executable
        script = os.path.join(tempfile.gettempdir(), "rcs_update.bat")
        with open(script, "w", encoding="utf-8") as f:
            f.write(
                "@echo off\r\n"
                "set tries=0\r\n"
                ":wait\r\n"
                "ping -n 2 127.0.0.1 >nul\r\n"
                f'move /y "{self.new_path}" "{exe}" >nul 2>&1\r\n'
                "if not errorlevel 1 goto start\r\n"
                "set /a tries+=1\r\n"
                "if %tries% lss 60 goto wait\r\n"
                "exit /b 1\r\n"
                ":start\r\n"
                f'start "" "{exe}"\r\n'
                'del "%~f0"\r\n'
            )
        flags = 0x08000000  # CREATE_NO_WINDOW
        subprocess.Popen(["cmd", "/c", script], creationflags=flags, close_fds=True, env=clean_env())
