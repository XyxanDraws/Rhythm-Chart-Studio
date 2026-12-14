"""Layout, colours and other fixed values shared by the editor."""

import pygame

# Window layout. Everything is drawn on a 1280x720 canvas and scaled 1.5x to a 1080p window.
GAME_W, PANEL_W = 640, 640
GAME_H, TL_H = 480, 240
W, H = GAME_W + PANEL_W, GAME_H + TL_H
WINDOW_SIZE = (1920, 1080)

# Timeline (under the stage)
TL_Y = GAME_H
TL_X0 = 84
TL_ROWS = {
    "lyric": (TL_Y + 24, 36),
    "cens": (TL_Y + 62, 30),
    "kris": (TL_Y + 96, 34),
    "susie": (TL_Y + 134, 34),
    "ralsei": (TL_Y + 172, 34),
}

# Stage. These match obj_rhythmgame.
BOTTOM_Y = 240  # hit line
LANE_X = {1: 170, 0: 320, 2: 470}  # Susie, Kris, Ralsei
PERF_POS = {0: (280, 316), 1: (56, 281), 2: (486, 304)}
LYRIC_Y = 405
HEADER = {
    0: ("spr_headkris", "spr_bnamekris", 21),
    1: ("spr_headsusie", "spr_bnamesusie", 24),
    2: ("spr_headralsei", "spr_bnameralsei", 30),
}
WALK_SPRITE = {0: "spr_board_kris_walk_down", 1: "spr_board_susie_walk_down", 2: "spr_board_ralsei_walk_down"}
READY = {0: "spr_kris_guitar_ready", 1: "spr_susie_drum_ready", 2: "spr_ralsei_sing_polite_closed"}

# Instruments: 0 = Kris/lead, 1 = Susie/drums, 2 = Ralsei/vocals
WHO = {0: "Kris", 1: "Susie", 2: "Ralsei"}
INST_LABEL = {1: "DRUMS", 0: "GUITAR", 2: "VOCALS"}
INST_ORDER = [1, 0, 2]

# Two notes in the same lane closer than this are the same note (times are saved with 2 decimals)
DUP = 0.006

# Playtest: seconds from the note -> label, points
PT_WINDOWS = ((0.05, "PERFECT", 100), (0.10, "GOOD", 50), (0.15, "OK", 10))
PT_KEYS = {pygame.K_z: 0, pygame.K_x: 1, pygame.K_LEFT: 0, pygame.K_RIGHT: 1}

# GameMaker's colour constants, plus a few of the game's own
C = {
    "white": (255, 255, 255),
    "black": (0, 0, 0),
    "gray": (128, 128, 128),
    "red": (255, 0, 0),
    "yellow": (255, 255, 0),
    "orange": (255, 160, 64),
    "teal": (0, 128, 128),
    "green": (0, 128, 0),
    "lime": (0, 255, 0),
    "fuchsia": (255, 0, 255),
    "blue": (0, 0, 255),
    "aqua": (0, 255, 255),
    "gold": (255, 237, 114),
    "dark": (51, 51, 51),
}
NOTE_COLORS = {
    0: [(1, 234, 158), (23, 238, 255), C["orange"]],
    1: [(209, 23, 106), (234, 121, 200), C["orange"]],
    2: [C["green"], (181, 230, 29), C["lime"]],
}
MENU_COLOR = {1: (234, 121, 200), 0: (0, 162, 232), 2: (181, 230, 29)}

# Side panel
PANEL_TABS = ((5, "Ranks"), (0, "Lyrics"), (4, "Events"), (1, "Keys"), (2, "More keys"), (3, "Lyric keys"))
LIST_EDIT_KEYS = (
    pygame.K_a,
    pygame.K_c,
    pygame.K_t,
    pygame.K_m,
    pygame.K_DELETE,
    pygame.K_RETURN,
    pygame.K_KP_ENTER,
    pygame.K_LEFT,
    pygame.K_RIGHT,
)

TOOLTIPS_GAME = (
    "LMB: Write  RMB: Erase",
    "Drag note: Move",
    "Shift+drag: Hold length",
    "Ctrl+click: High note flag",
    "Alt: Snap to thirds",
    "Space/P: Play/Pause",
    "Up/Down, Wheel: Scroll",
    "-/=: Zoom  0: Song note speed",
    "1/2/3 or click lane: Susie/Kris/Ralsei",
    "W/E: Guitar stem off/on",
    "V/B/N: Playback start marker",
    "F3: Normal / Hard chart",
    "F4: Playtest Kris (hold C to stop)",
    "Ctrl+S: Save  U: Save  I: Load",
    "Ctrl+E: Export ERS + NEO",
)
TOOLTIPS_EXTRA = (
    "Notes only change while paused",
    "Shift (drums): Kick bar",
    "Ctrl+Z/Y: Undo/Redo",
    "Ctrl+C/X/V: Bar copy/cut/paste",
    "Ctrl+Arrows: Select",
    "Del: Clear selection",
    "Shift/Ctrl+click far left: Time sig / BPM",
    "[ ]: Speed  , .: Offset",
    "G: Stage",
    "R: Ranks (C B A S T)",
    "J: Note speed in the game",
    "H: Auto high notes (Kris)",
    "Shift+H: Clear high notes",
    "F11: Fullscreen",
    "F8: Enhanced Rhythm Songs",
    "F9: Lightner's Live NEO",
    "K: Events",
    "Esc: Song menu",
    "Tab: Next tab",
)
TOOLTIPS_LYRICS = (
    "L: Lyrics edit mode on/off",
    "In lyrics mode:",
    "A: Add lyric here",
    "Shift+A: Add blank (clear)",
    "Enter: Edit text",
    "C: Edit Ralsei's censored text",
    "  [3:SMIL] = squeeze into 3 letters",
    "T: Move to current time",
    "Left/Right: Nudge 0.01s",
    "Shift: 0.1s",
    "M: Snap line to Ralsei's note",
    "Shift+M: Snap all lines",
    "Up/Down: Select",
    "Del: Delete",
    "Use - between syllables:",
    "one syllable per Ralsei note",
    "Click a line to jump",
)

# Test and leftover songs in the game's code that aren't worth charting
HIDDEN_SONGS = (
    "funky",
    "practice",
    "board 4",
    "tutorial",
    "tenna_battle_old",
    "tenna_old",
    "battle_vapor",
    "battle vapor",
)

# Window/exe icon: Dess's guitar leaning on the wall, minus its floor and wall shadow
ICON_SPRITE = "spr_noellehouse_dess_guitar"
ICON_SHADOW = ((163, 144, 163), (76, 72, 120))
