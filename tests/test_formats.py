import os

from rcs import formats

INFO = """CUSTOM_SONGS\\test.ogg
CUSTOM_SONGS\\test.ogg
30
150
220
1, 2, 3, 4, 5
CUSTOM_SONGS\\test.ogg
CUSTOM_SONGS\\test.ogg

Test Song

someone
"""

NEO = """Version:3
Author: ""
BPM: "132"
Track length: "200"
Note speed: "180"
Music file: "song.ogg"
Music file no guitar: "song.ogg"
C: "1"
B: "2"
A: "3"
S: "4"
T: "5"

(/!\\ Chart saved below /!\\)
0,0,0
0.80,1,1.50

1,2,0

2,0,0

1.5|Hel-lo|
3|"""


def make_slot(folder, n=3):
    files = {
        f"music_timing_customsong_info{n}.txt": INFO,
        f"music_timing_customsong{n}.txt": "0.5,0,0\n1,1,2.25\n3.10,1,0,1\n",
        f"music_timing_customsong{n}_vocals.txt": "2,2,0\n",
        f"music_timing_customsong_lyrics{n}.txt": "0.30,Hel-lo,\n",
    }
    for name, text in files.items():
        (folder / name).write_text(text)


def test_slot_names():
    assert formats.ers_slot_from_path("music_timing_customsong12_drums_hard.txt") == 12
    assert formats.ers_slot_from_path("x/music_timing_customsong_info4.txt") == 4
    assert formats.ers_slot_from_path("song.ogg") is None


def test_read_ers(tmp_path):
    make_slot(tmp_path)
    d = formats.read_ers(str(tmp_path / "music_timing_customsong3.txt"))
    assert d["song"]["name"] == "Test Song"
    assert d["song"]["bpm"] == 150
    assert d["song"]["ranks"] == [1, 2, 3, 4, 5]
    assert d["charts"][0] == [[0.5, 0, 0.0, 0], [1.0, 1, 2.25, 0], [3.1, 1, 0.0, 1]]
    assert d["charts"][1] == []
    assert d["song"]["lyrics"] == [[0.3, "Hel-lo", ""]]


def test_ers_round_trip(tmp_path):
    make_slot(tmp_path)
    d = formats.read_ers(str(tmp_path / "music_timing_customsong_info3.txt"))
    out = tmp_path / "out"
    formats.write_ers(str(out), 3, d["song"], d["charts"])
    files = sorted(os.listdir(out))
    assert "music_timing_customsong3_drums.txt" not in files  # nothing for Susie
    assert (out / "music_timing_customsong3.txt").read_text() == "0.50,0,0\n1,1,2.25\n3.10,1,0,1\n"
    e = formats.read_ers(str(out / "music_timing_customsong3.txt"))
    assert e["charts"] == d["charts"]
    assert e["song"]["ranks"] == [1, 2, 3, 4, 5]


def test_hard_files(tmp_path):
    make_slot(tmp_path)
    d = formats.read_ers(str(tmp_path / "music_timing_customsong_info3.txt"))
    hard = {0: [[1.0, 0, 0.0, 0]], 1: [], 2: []}
    formats.write_ers(str(tmp_path / "out"), 3, d["song"], d["charts"], hard)
    assert (tmp_path / "out" / "music_timing_customsong3_hard.txt").exists()
    assert not (tmp_path / "out" / "music_timing_customsong3_drums_hard.txt").exists()
    e = formats.read_ers(str(tmp_path / "out" / "music_timing_customsong3.txt"))
    assert e["hard"][0] == [[1.0, 0, 0.0, 0]]


def test_neo_round_trip(tmp_path):
    (tmp_path / "Song.neo").write_text(NEO)
    d = formats.read_neo(str(tmp_path / "Song.neo"))
    assert d["song"]["name"] == "Song" and d["song"]["bpm"] == 132
    assert d["song"]["ranks"] == [1, 2, 3, 4, 5]
    assert d["charts"][0] == [[0.0, 0, 0.0, 0], [0.8, 1, 1.5, 0]]
    assert d["song"]["lyrics"][0] == [1.5, "Hel-lo", ""]
    formats.write_neo(str(tmp_path / "out.neo"), d["song"], d["charts"])
    e = formats.read_neo(str(tmp_path / "out.neo"))
    assert e["charts"] == d["charts"]
    assert e["song"]["lyrics"] == d["song"]["lyrics"]


def test_new_song_info_lines(tmp_path):
    song = {"name": "New", "bpm": 128, "track_length": 61.2, "track1": "a.ogg", "track2": "a.ogg"}
    formats.write_ers(str(tmp_path), 1, song, {0: [[1.0, 0, 0.0, 0]]})
    info = (tmp_path / "music_timing_customsong_info1.txt").read_text().splitlines()
    assert info[0] == info[1] == "CUSTOM_SONGS\\a.ogg"
    assert info[2] == "61" and info[3] == "128" and info[9] == "New"
    assert info[10] == "false"  # one file: don't play it twice
    song["track1"] = "a_noguitar.ogg"
    formats.write_ers(str(tmp_path), 2, song, {0: []})
    info = (tmp_path / "music_timing_customsong_info2.txt").read_text().splitlines()
    assert info[10] == "true"


def test_info_lines_kept(tmp_path):
    make_slot(tmp_path)
    d = formats.read_ers(str(tmp_path / "music_timing_customsong_info3.txt"))
    formats.write_ers(str(tmp_path / "out"), 3, d["song"], d["charts"])
    info = (tmp_path / "out" / "music_timing_customsong_info3.txt").read_text().splitlines()
    assert info[11] == "someone"  # cover image line untouched


def test_note_speed_is_saved(tmp_path):
    make_slot(tmp_path)
    d = formats.read_ers(str(tmp_path / "music_timing_customsong_info3.txt"))
    assert d["song"]["notespeed"] == 220
    d["song"]["notespeed"] = 95
    formats.write_ers(str(tmp_path / "out"), 3, d["song"], d["charts"])
    assert formats.read_ers(str(tmp_path / "out" / "music_timing_customsong3.txt"))["song"]["notespeed"] == 95
    (tmp_path / "Song.neo").write_text(NEO)
    n = formats.read_neo(str(tmp_path / "Song.neo"))
    assert n["song"]["notespeed"] == 180
    n["song"]["notespeed"] = 95
    formats.write_neo(str(tmp_path / "out.neo"), n["song"], n["charts"])
    assert formats.read_neo(str(tmp_path / "out.neo"))["song"]["notespeed"] == 95


def test_guitar_only_track_plays_layered():
    from rcs.project import is_layered

    assert is_layered({"track2": "ch3_tvtime_guitar.ogg"}, "x")
    assert not is_layered({"track2": "rhythm_knockdown_combined.ogg"}, "x")
    assert is_layered({"track2": "song.ogg", "layered": True}, "x")
