# Rhythm Chart Studio

Chart editor for the rhythm game in DELTARUNE. Chart Kris, Susie and Ralsei on the real stage,
add lyrics and events, playtest, and export.

Works with **Enhanced Rhythm Songs (ERS)** and **Lightner's Live NEO** charts. It can open
either one and export both, so it also works for porting a chart from one mod to the other.

This is an unofficial fangame of DELTARUNE. DELTARUNE is made by Toby Fox, and this isn't made
or endorsed by Toby Fox or anyone on the DELTARUNE team. It's free, please don't sell it (or
charts made with it).

## Download

Get `RhythmChartStudio.zip` from [Releases](../../releases), unzip it and run the exe.

On first launch it asks for your `chapter5_windows` folder (the one with `data.win`). The
DELTARUNE folder works too. F2 on the song menu changes it later.

If Windows says it protected your PC: More info > Run anyway.

## Charting

- New song: "+ NEW CHART from a song file" on the menu. Use an .ogg, both mods need one.
- 1 / 2 / 3 or click a lane to switch between Susie, Kris and Ralsei.
- Notes only change while paused. Left click adds, right click deletes, drag moves,
  Shift+drag makes a hold, Ctrl+click is Kris's high note.
- Space plays. F4 playtests Kris (Z / X).
- Ctrl+S saves, Ctrl+E exports.

F1 in the editor and the Keys tabs on the right list the rest.

**Lyrics** (L): A adds a line, Enter edits it, C edits Ralsei's censored version. Split
syllables with `-` and each one lights up on one of Ralsei's notes. `[3:SMIL]` squeezes a word
into 3 letters like the game does.

**Events** (K): sprite changes (`sprite_index`, Ralsei's `mid` / `idle`), `shakeamt` and
animation speed. Ralsei only claps when an event tells him to.

**Hard mode** (F3): a separate chart per song. Exports as `*_hard.txt` / `*_hard.neo`.

**Ranks** (R, or the Ranks tab): the C / B / A / S / T scores. SCORE counts Kris like the game,
MAX COMBO counts whoever you're looking at.

## Exporting

Everything goes in your output folder, nothing is written into the game:

```
output/
  EnhancedRhythmSongs/
    customsong1/          the .txt files
    mus/CUSTOM_SONGS/     song.ogg
  LightnersLiveNEO/
    Song Name/            Song Name.neo (+ Song Name_hard.neo)
    mus/                  song.ogg
```

Put the chart folder where the mod wants it and copy the `mus` stuff into the game's `mus`.
Files with nothing in them (no lyrics, no drums...) just aren't written.

To edit an existing mod chart use "+ Open a mod chart folder". ERS only needs the `_info` file
and the .ogg.

ERS events use sprite numbers. If you want them previewed, add a `sprite_ids.json` next to the
exe: `{"1814": "spr_ralsei_sing_clap"}`.

## Keys

| Key | |
| --- | --- |
| LMB / RMB | add / delete note (drag RMB to delete a bunch) |
| Shift+drag | hold length |
| Ctrl+click | high note (Kris) |
| Shift (drums) | kick bar |
| Alt | snap to thirds |
| Space, P | play / pause |
| Up / Down, wheel | scroll, Ctrl+wheel zooms |
| - = 0 | zoom |
| [ ] | speed |
| , . | offset (5 ms) |
| W / E | guitar stem off / on |
| V B N | playback start marker |
| Ctrl+Z / Y | undo / redo |
| Ctrl+C X V | copy / cut / paste a bar |
| Ctrl+arrows, Del | select, clear |
| Shift / Ctrl+click far left | time signature / BPM change |
| H, Shift+H | auto high notes, clear them |
| G | stage on / off |
| L, K | lyrics, events |
| Tab | next panel tab |
| F3 | Normal / Hard |
| F4 | playtest |
| F8, F9, Ctrl+E | export ERS, NEO, both |
| U / I | save / load |
| F11 | fullscreen |
| Esc | song menu |

## Building

Python 3.10+.

```
py -m pip install -r requirements.txt
py main.py
```

It uses pygame-ce, so uninstall regular pygame first if you have it. `build.bat` makes the exe
in `dist\`.

`bundle/` has the game files the exe needs (rhythm game scripts, the sprites it draws, two menu
sounds). To remake it, export the game with UndertaleModTool (all code, all sprites, and the
sounds or just point it at `chapter5_windows`) and run `build_bundled.bat`.

Pushing a `v*` tag makes GitHub Actions build the exe and put the zip on a release.

Tests: `py -m pytest` for the file formats, plus `py tests/e2e.py CODE_DIR SPRITES_DIR song.ogg
WORK_DIR [MUS_DIR]` (clicks through a whole song) and `py tests/dialogs.py`.

## Bugs

Crashes get written to `error_log.txt` next to the exe, attach it to the issue.

Not 100% sure about lines 3-8 of the ERS `_info` file (figured out from example files), so if a
mod reads something wrong that's probably why.

## License

Code is MIT. DELTARUNE and the game files in `bundle/` belong to Toby Fox and aren't covered by
the MIT license.
