# Rhythm Chart Studio

Chart editor for the rhythm game in DELTARUNE. Still early: it plays a song and lets you chart
Susie, Kris and Ralsei (taps and holds) on a beat grid.

This is an unofficial fangame of DELTARUNE. DELTARUNE is made by Toby Fox, and this isn't made
or endorsed by Toby Fox or anyone on the DELTARUNE team. It's free, please don't sell it.

## Running

```
py -m pip install -r requirements.txt
py main.py song.ogg
```

or run `py main.py` and drop an .ogg on the window.

Charts are saved next to the song as `song.chart.json`.

## Keys

- Space: play / pause
- Up / Down: one beat (Shift: one bar), mouse wheel: one grid step, Home: start
- 1 / 2 / 3: Susie / Kris / Ralsei
- Left click: add a note, drag up to make it a hold (drag an existing note to change its hold)
- Right click: delete
- Alt: place without snapping, Left / Right: change the snap
- B: BPM, T: beats per bar, O: the first beat is where the playhead is
- M: metronome
- Ctrl+Z / Ctrl+Y: undo / redo
- `-` / `=`: zoom
- Ctrl+S: save (it also saves when you close the window)

Notes can only be changed while paused.

## Tests

```
py -m pip install pytest
py -m pytest
```
