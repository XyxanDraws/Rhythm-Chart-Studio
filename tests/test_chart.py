import json

from rcs.chart import Chart, Project
from rcs.tempo import Tempo


def test_snap_and_bars():
    t = Tempo(bpm=120, offset=0.25, beats_per_bar=4)
    assert t.beat == 0.5
    assert abs(t.snap(0.62, 4) - 0.625) < 1e-9
    assert t.bar_beat(0.25) == (1, 1)
    assert t.bar_beat(2.25) == (2, 1)
    kinds = [k for _, k in t.lines(0.25, 2.25, 2)]
    assert kinds[:3] == [2, 0, 1]


def test_add_and_find():
    c = Chart()
    c.add(1.0, 0)
    assert c.add(1.001, 0) is None  # same spot
    c.add(2.0, 1, end=3.0)
    assert c.at(2.5, 1) is None
    assert c.at(2.5, 1, tails=True) == 1


def test_old_charts_still_load(tmp_path):
    path = tmp_path / "old.chart.json"
    path.write_text(json.dumps({"version": 1, "notes": [[1.5, 1], [0.5, 0]]}))
    p = Project.load(str(path))
    assert p.charts["kris"].notes == [[0.5, 0, 0.5], [1.5, 1, 1.5]]
    assert p.charts["susie"].notes == []


def test_save_load(tmp_path):
    p = Project()
    p.tempo.bpm = 150
    p.charts["ralsei"].add(1.0, 1, end=2.0)
    p.save(str(tmp_path / "x.json"))
    q = Project.load(str(tmp_path / "x.json"))
    assert q.tempo.bpm == 150
    assert q.charts["ralsei"].notes == [[1.0, 1, 2.0]]
