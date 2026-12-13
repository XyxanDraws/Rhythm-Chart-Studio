import pygame

from rcs.ui import edit_key, insert_text


def key(k, mod=0):
    return pygame.event.Event(pygame.KEYDOWN, key=k, mod=mod)


def test_cursor_moves_and_edits_in_the_middle():
    v, p = "120", None
    v, p = edit_key(v, p, key(pygame.K_LEFT))
    v, p = edit_key(v, p, key(pygame.K_LEFT))
    assert (v, p) == ("120", 1)
    v, p = insert_text(v, p, "5")
    assert (v, p) == ("1520", 2)
    v, p = edit_key(v, p, key(pygame.K_BACKSPACE))
    assert (v, p) == ("120", 1)
    v, p = edit_key(v, p, key(pygame.K_DELETE))
    assert (v, p) == ("10", 1)
    v, p = edit_key(v, p, key(pygame.K_HOME))
    assert p == 0 and edit_key(v, p, key(pygame.K_BACKSPACE)) == ("10", 0)
    v, p = edit_key(v, p, key(pygame.K_END))
    assert p == 2 and edit_key(v, p, key(pygame.K_RIGHT)) == ("10", 2)


def test_word_jumps():
    v = "raise up your bat"
    assert edit_key(v, None, key(pygame.K_LEFT, pygame.KMOD_LCTRL)) == (v, 14)
    assert edit_key(v, 0, key(pygame.K_RIGHT, pygame.KMOD_LCTRL)) == (v, 6)


def test_other_keys_are_left_alone():
    assert edit_key("abc", None, key(pygame.K_a)) is None
