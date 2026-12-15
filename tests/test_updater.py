import pathlib
import sys
import time

from rcs import updater
from rcs.updater import Updater, can_update, is_newer, parse_version


def test_versions():
    assert parse_version("v1.4.0") == (1, 4, 0)
    assert parse_version("dev") is None
    assert is_newer("v1.10.0", "1.9.2")
    assert not is_newer("v1.4.0", "1.4.0")
    assert not is_newer("v1.5.0", "dev")  # a source build never updates


def test_source_never_updates():
    assert not can_update()


def test_download_checks_the_file(tmp_path, monkeypatch):
    exe = tmp_path / "RhythmChartStudio.exe"
    exe.write_bytes(b"MZold")
    new = tmp_path / "new.exe"
    new.write_bytes(b"MZ" + b"x" * 5000)
    monkeypatch.setattr(sys, "executable", str(exe))
    up = Updater()
    up.url, up.size = pathlib.Path(new).as_uri(), 5002
    up.download()
    for _ in range(100):
        if up.done or up.error:
            break
        time.sleep(0.02)
    assert up.done and up.new_path.endswith(".download")
    assert pathlib.Path(up.new_path).read_bytes() == new.read_bytes()

    bad = Updater()
    bad.url, bad.size = pathlib.Path(new).as_uri(), 9999  # wrong size: rejected
    bad.download()
    for _ in range(100):
        if bad.done or bad.error:
            break
        time.sleep(0.02)
    assert bad.error and not bad.done


def test_repo():
    assert updater.REPO.endswith("/Rhythm-Chart-Studio")


def test_restart_gets_a_clean_environment(monkeypatch):
    monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", r"C:\Temp\_MEI123")
    monkeypatch.setenv("_MEIPASS2", r"C:\Temp\_MEI123")
    env = updater.clean_env()
    assert "_PYI_APPLICATION_HOME_DIR" not in env and "_MEIPASS2" not in env
    assert env["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
