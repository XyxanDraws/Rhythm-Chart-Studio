import os

from rcs import config, events, gml

CODE = config.GAME_CODE


def test_scripts_are_there():
    for name in (gml.NOTECHART_FILE, gml.SONGLOAD_FILE, gml.TOOLS_FILE, gml.DRAW_FILE, events.EVENTS_FILE):
        assert os.path.exists(os.path.join(CODE, name)), name


def test_song_list_and_a_chart():
    infos = gml.parse_song_infos(
        os.path.join(CODE, gml.SONGLOAD_FILE),
        os.path.join(CODE, gml.DRAW_FILE),
        os.path.join(CODE, gml.TOOLS_FILE),
    )
    assert infos[0]["name"] == "Raise Up Your Bat"
    nc = gml.NoteChartFile(os.path.join(CODE, gml.NOTECHART_FILE))
    notes = nc.load_chart(0, 0)[0]
    assert len(notes) > 100
