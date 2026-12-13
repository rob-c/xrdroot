"""How much room words take where no font is there to say: every character the same five pixels.

In batch mode ROOT asks a window system that does nothing how wide its text is. One answer serves
for every question - five pixels, with five above the line and five below - so a word measured
letter by letter is five pixels a letter, and one measured whole is five pixels however long it
is. Both happen in ROOT, by which of its two ways a widget measures itself: :func:`block` is the
first and :data:`WIDTH` the second.
"""

from __future__ import annotations

__all__ = ["HEIGHT", "WIDTH", "block"]

#: The width of any text measured whole, and of one character.
WIDTH = 5
#: The height of a line: what is above the base line and what is below it.
HEIGHT = 10
#: How far apart the stops are that a tab goes to.
TAB = 8 * WIDTH

#: The characters words are parted by.
SPACES = " \t\n\v\f\r"
#: The characters shown as two, a backslash and a letter: ``\\a`` to ``\\r``.
TWO = range(7, 14)
#: Those above the control characters that have no picture of their own either.
BLANKS = (160, 173, 177)


def _wide(byte: int) -> int:
    """The width of one character, where one with no picture is written as an escape."""
    if byte in TWO:
        return 2 * WIDTH
    return 4 * WIDTH if byte < 32 or byte in BLANKS else WIDTH


def _length(text: str) -> int:
    """The width of ``text`` measured a character at a time."""
    return sum(_wide(ord(one)) for one in text)


def _measured(text: str, room: int, some: bool) -> int:
    """How many characters of ``text`` go in ``room`` pixels, to the end of a word that fits; or
    ``some`` at least, of a word that does not. No room left at all is taken for no limit, as
    ROOT takes it."""
    if room <= 0 or _length(text) <= room:
        return len(text)
    fits = next(at for at in range(len(text)) if _length(text[: at + 1]) > room)
    return _ended(text, fits) or (max(fits, 1) if some else 0)


def _ended(text: str, fits: int) -> int:
    """Where the last word ends that is all in the first ``fits`` characters, 0 for none."""
    ends = (at for at in range(fits, 0, -1) if text[at] in SPACES and text[at - 1] not in SPACES)
    return next(ends, 0)


class _Writer:
    """Words written a line at a time, each line's width kept as it is finished."""

    def __init__(self, text: str, wrap: int) -> None:
        self._text, self._wrap, self._at = text, wrap, 0
        self._x, self._fresh = 0, True
        self.widths: list[int] = []

    def _ended(self) -> None:
        self.widths.append(self._x)
        self._x, self._fresh = 0, True

    def _tabbed(self) -> bool:
        """On to the next stop: not where that is past the end of the line, or of the text."""
        stop = self._x + TAB - self._x % TAB
        if self._at == len(self._text) or 0 < self._wrap < stop:
            return False
        self._x, self._fresh = stop, False
        return True

    def _words(self) -> str:
        """What goes on the line as it is, up to the next character that does not."""
        rest = self._text[self._at :]
        return rest[: next((at for at, one in enumerate(rest) if one in "\t\n\r"), len(rest))]

    def _piece(self) -> None:
        """The next words, and what is after them if that is all of them."""
        words = self._words()
        taken = _measured(words, self._wrap - self._x if self._wrap > 0 else 0, self._fresh)
        self._x += _length(words[:taken])
        self._fresh = self._fresh and not words
        self._at += taken
        after = self._text[self._at : self._at + 1]
        if taken == len(words) and after:
            self._at += 1
            if after != "\t":
                self._ended()
                return
            if self._tabbed():
                return
        while self._text[self._at : self._at + 1] in (" ", "\v", "\f"):
            self._at += 1
        self._ended()

    def write(self) -> list[int]:
        """The width of every line."""
        while self._at < len(self._text):
            self._piece()
        return self.widths


def block(text: str, wrap: int = -1) -> tuple[int, int]:
    """The width and height of ``text``, with its tabs and its new lines, ``wrap`` pixels wide
    at most where that is more than nothing. ROOT counts its characters in bytes."""
    counted = text.encode("utf-8", "surrogateescape").decode("latin-1")
    widths = _Writer(counted, wrap).write()
    lines = len(widths) + text.endswith("\n")
    return max(widths, default=0), max(lines, 1) * HEIGHT
