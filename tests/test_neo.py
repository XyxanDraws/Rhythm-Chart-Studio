from rcs import neo

V3 = """Version:3
Author: "someone"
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

V4 = """Version:4
BPM: "100"
Music file: "x.ogg"

1|0|0
2|1|3|1


"""


def test_load_v3(tmp_path):
    (tmp_path / "Song.neo").write_text(V3)
    (tmp_path / "song.ogg").write_bytes(b"OggS")
    p = neo.load(str(tmp_path / "Song.neo"))
    assert p.name == "Song" and p.tempo.bpm == 132
    assert p.charts["kris"].notes == [[0.0, 0, 0.0, 0], [0.8, 1, 1.5, 0]]
    assert p.charts["susie"].notes == [[1.0, 2, 1.0, 0]]
    assert p.charts["ralsei"].notes == [[2.0, 0, 2.0, 0]]
    assert p.ranks == [1, 2, 3, 4, 5]
    assert p.audio.endswith("song.ogg")
    assert p.neo["tail"] == "1.5|Hel-lo|\n3|"


def test_round_trip_v3(tmp_path):
    (tmp_path / "Song.neo").write_text(V3)
    (tmp_path / "song.ogg").write_bytes(b"OggS")
    p = neo.load(str(tmp_path / "Song.neo"))
    path = neo.export(p, str(tmp_path / "out"), 200)
    assert path.endswith("Song.neo")
    assert (tmp_path / "out" / "LightnersLiveNEO" / "mus" / "song.ogg").exists()
    text = open(path).read()
    assert text == V3


def test_v4_and_flags(tmp_path):
    (tmp_path / "x.neo").write_text(V4)
    p = neo.load(str(tmp_path / "x.neo"))
    assert p.charts["kris"].notes == [[1.0, 0, 1.0, 0], [2.0, 1, 3.0, 1]]
    p.ranks = [10, 20, 30, 40, 50]
    text = open(neo.export(p, str(tmp_path / "out"), 60)).read()
    assert "1|0|0\n2|1|3|1" in text
    assert 'T: "50"' in text and 'BPM: "100"' in text


def test_new_song_header(tmp_path):
    from rcs.chart import Project

    p = Project()
    p.name = "New: Song?"
    p.charts["kris"].add(1, 0)
    text = open(neo.export(p, str(tmp_path), 30)).read()
    assert text.startswith("Version:4\n")
    assert (tmp_path / "LightnersLiveNEO" / "New Song" / "New Song.neo").exists()
