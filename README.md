# Rhythm Chart Studio

Chart editor for the rhythm game in DELTARUNE. Very early, right now it can play a song and
place notes in Kris's two lanes.

This is an unofficial fangame of DELTARUNE. DELTARUNE is made by Toby Fox, and this isn't made
or endorsed by Toby Fox or anyone on the DELTARUNE team. It's free, please don't sell it.

## Running

```
pip install -r requirements.txt
python main.py song.ogg
```

or run `python main.py` and drop an .ogg on the window.

Charts are saved next to the song as `song.chart.json`.

## Keys

- Space: play / pause
- Up / Down or mouse wheel: seek (Shift for 1 second steps)
- Home: back to the start
- Left click: add a note, right click: delete (while paused)
- `-` / `=`: zoom
- Ctrl+S: save (it also saves when you close the window)
