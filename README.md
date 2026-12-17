# Rhythm Chart Studio

![Rhythm Chart Studio editing Raise Up Your Bat](docs/screenshot.png)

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

From v1.4.1 on, it updates itself: when a new release is out, the song menu asks to download it
and restarts into the new version. U on the song menu turns the check off.

### WARNING!

If you download ***`v1.4.1`*** - which does have the automatic updater - it will say that a **TEMPORARY**
file cannot be found, it's a minor bug that has been patched and it will still update to the
newest Github release!

## Charting

- New song: "+ NEW CHART from a song file" on the menu. Use an .ogg, both mods need one.
- 1 / 2 / 3 or click a lane to switch between Susie, Kris and Ralsei.
- Notes only change while paused. Left click adds, right click deletes, drag moves,
  Shift+drag makes a hold, Ctrl+click is Kris's high note.
- Space plays. F4 playtests Kris (Z / X) like the game: a 3 2 1 countdown, the song from the
  start, then the results screen. Hold C (or Esc) to quit early.
- Ctrl+S saves, Ctrl+E exports.

F1 in the editor and the Keys tabs on the right list the rest.

**Lyrics** (L): A adds a line, Enter edits it, C edits Ralsei's censored version. Split
syllables with `-` and each one lights up on one of Ralsei's notes. `[3:SMIL]` squeezes a word
into 3 letters like the game does.

**Events** (K): sprite changes (`sprite_index`, Ralsei's `mid` / `idle`), `shakeamt` and
animation speed. Ralsei only claps when an event tells him to.

The timeline under the stage shows lyrics, Ralsei's censored lines and each performer's events:
double-click to add or edit, drag to move (lyrics stick to Ralsei's notes), right-click to delete.

**Hard mode** (F3): a separate chart per song. Exports as `*_hard.txt` / `*_hard.neo`.

**Note speed** (J, or click it in the info): how fast notes scroll in the game for this song.
It's saved in both ERS and NEO and is separate from the BPM. The lanes in the editor and in F4
playtest scroll at this speed too; `-` and `=` zoom for editing and `0` goes back to it.

**Ranks** (R, or the Ranks tab): the C / B / A / S / T scores, the rank so far and the best
possible score. SCORE counts Kris like the game,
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
and the .ogg. If that chart (or song file) is already in your list, it asks before importing a
second copy.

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
| - = | zoom (0: back to the song's note speed) |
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
| J | note speed in the game |
| L, K | lyrics, events |
| Tab | next panel tab |
| F3 | Normal / Hard |
| F4 | playtest |
| F8, F9, Ctrl+E | export ERS, NEO, both |
| U / I | save / load |
| F11 | fullscreen |
| Esc | song menu (on the menu: quit) |
| M (on the menu) | file select music on / off |
| Del (on the menu) | delete a chart (asks first, can't be undone) |

## Bugs

Crashes get written to `error_log.txt` next to the exe, attach it to the issue.

## License

Code is MIT. The font (8bitoperator JVE by nipcen) is CC BY-NC-SA 3.0, see
`fonts/FONT_LICENSE.txt`. The results screen uses Press Start 2P (SIL OFL 1.1, see `fonts/PRESSSTART2P_OFL.txt`). DELTARUNE and the game files in `rcs/gamecode` and `bundle/` belong to Toby Fox and aren't covered by
the MIT license.
