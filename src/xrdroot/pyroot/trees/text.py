"""``TTree::ReadFile`` and ``ReadStream``: columns of text, read into a tree a line at a time.

The branches are the tree's own - a ``TNtuple``'s - or, where it has none, the
descriptor's, a leaf list ``x/F:y:z``, or the file's first line's. Lines that are
empty or start with ``#`` are passed over.

Each value is read as C++ reads one from a stream: as much of the text as makes a
number of the leaf's type. What is left of it, and what is left of a line, is said
and let go; a line short of columns, or with something that is no number where one
should be, is said and not filled.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

import numpy as np

from ..core.messages import message
from .leaflist import CODE_LETTERS, parse

__all__ = ["read_file", "read_stream"]

#: The most a stream takes for a number: one with a point or an exponent, or a whole one.
REAL = re.compile(r"\s*([+-]?(?:0[xX][0-9a-fA-F]+|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d*)?))")
WHOLE = re.compile(r"\s*([+-]?\d+)")
#: A truth value is read as a character, and any character is true.
CHARACTER = re.compile(r"\s*(\S)")
#: The types a byte is read through, a number and not a character.
THROUGH = {"b": "h", "B": "H"}
#: Where a token that ran to the end of its line leaves the next one.
NOWHERE = -1
#: What the messages are from.
STREAM = "TTree::ReadStream"


def _real(text: str) -> float:
    """A number with a point: hexadecimal too, and nothing where its exponent has no digits."""
    if "x" in text.lower():
        return float.fromhex(text)
    return float(text) if text[-1] not in "eE+-" else 0.0


def _integer(text: str, code: str) -> int:
    """A whole number as a stream puts it into a C++ type: the type's own least or greatest
    for one beyond it, and a negative one wrapped where there is no sign."""
    limits = np.iinfo(THROUGH.get(code, code))
    number = int(text)
    if number < 0 and not limits.min:
        number = number + int(limits.max) + 1 if -number <= limits.max else int(limits.max)
    number = min(max(number, int(limits.min)), int(limits.max))
    return int(np.array(number).astype(code)) if code in THROUGH else number


class _Column:
    """One branch being read into: how many tokens make an entry of it, and what they are."""

    def __init__(self, name: str, slot: Any) -> None:
        self.name, self.address, self.code = name, slot.address, slot.code
        self.text = bool(slot.address.text)
        self.needs = 1 if self.text else slot.size

    def take(self, token: str) -> str | None:
        """The token's values put into the branch, and the text left over; ``None`` where a
        number was wanted and there is none."""
        if self.text:
            self.address.put(token)
            return ""
        found = []
        for _ in range(self.needs):
            if not token.strip():  # nothing to read leaves what was there
                return ""
            value, token = self._number(token)
            if value is None:
                return None
            found.append(value)
        self.address.put(found[0] if self.needs == 1 else found)
        return token

    def _number(self, token: str) -> tuple[Any, str]:
        """The number ``token`` starts with, or none, and what follows it."""
        shape = CHARACTER if self.code == "?" else REAL if self.code in "fd" else WHOLE
        match = shape.match(token)
        if match is None:
            return None, token
        text = match.group(1)
        rest = token[match.end() :]
        if self.code == "?":
            return True, rest
        return (_real(text) if self.code in "fd" else _integer(text, self.code)), rest


def _columns(tree: Any, descriptor: str) -> list[_Column]:
    """The branches a line's values go into: the tree's own, or new ones for the descriptor."""
    slots = tree._writable("ReadFile").slots
    if not slots:
        for leaf in parse(descriptor):
            holder: Any = (
                bytearray(256) if leaf.code == "C" else np.zeros(leaf.size, dtype=leaf.code)
            )
            tree.Branch(leaf.name, holder, f"{leaf.title}/{CODE_LETTERS[leaf.code]}")
    return [_Column(name, slot) for name, slot in slots.items()]


def _tokens(line: str, delimiter: str) -> Iterator[tuple[str, int]]:
    """Each token of a line, and where the next one starts. A run of a delimiter is one, but
    a line that starts with it has an empty first token; a blank is any white space."""
    at = 0
    separators = re.compile("[ \t]+" if delimiter == " " else re.escape(delimiter) + "+")
    while 0 <= at < len(line):
        found = separators.search(line, at)
        token = line[at : found.start()] if found else line[at:]
        at = found.end() if found else NOWHERE
        if token or delimiter != " ":
            yield token.lstrip(" "), at


class _Reader:
    """The lines of one file on their way into a tree."""

    def __init__(self, tree: Any, columns: list[_Column], delimiter: str) -> None:
        self.tree, self.columns, self.delimiter = tree, columns, delimiter
        self.filled = 0

    def line(self, number: int, line: str) -> None:
        """One line's values, filled if it has one for every branch."""
        line = line.lstrip(" ")
        if not line or line.startswith("#"):
            return
        read, after, good = self._values(number, line)
        if read < len(self.columns):
            message("Warning", STREAM, f"Read too few columns ({read} < {len(self.columns)}) in "
                    f"line {number}; ignoring line")  # fmt: skip
            return
        rest = line.rstrip(" ")
        if 0 <= after < len(rest):
            left = rest[after - 1 :]  # with the delimiter before it
            message("Warning", STREAM, f'Ignoring trailing "{left}" while reading line {number}')
        if good:
            self.tree.Fill()
            self.filled += 1

    def _values(self, number: int, line: str) -> tuple[int, int, bool]:
        """How many branches were read, where the line went on, and whether all was well."""
        read, after = 0, 0
        held: list[str] = []
        for token, after in _tokens(line, self.delimiter):
            held.append(token)
            column = self.columns[read]
            if len(held) < column.needs:
                continue
            read += 1
            if not self._taken(column, held, number):
                return read, after, False
            held = []
            if read == len(self.columns):
                break
        return read, after, True

    def _taken(self, column: _Column, held: list[str], number: int) -> bool:
        """The tokens put into their branch, and what was wrong with them said."""
        rest = column.take(" ".join(held))
        if rest is None:
            message("Warning", STREAM, f'Couldn\'t read formatted data in "{held[-1]}" for branch '
                    f"{column.name} on line {number}; ignoring line")  # fmt: skip
            return False
        if rest:
            message("Warning", STREAM, f'Ignoring trailing "{rest}" while reading data for branch '
                    f"{column.name} on line {number}")  # fmt: skip
        return True


def _described(lines: list[str]) -> tuple[str, list[str]]:
    """The first line that says anything, which names the branches, and the lines after it."""
    for at, line in enumerate(lines):
        if line.strip() and not line.lstrip().startswith("#"):
            return line.strip(), lines[at + 1 :]
    return "", []


def _leaves(descriptor: str, delimiter: str) -> str:
    """The descriptor as a leaf list: its branches may stand apart as the columns do."""
    return descriptor.replace(delimiter, ":") if delimiter != " " else descriptor


def read_file(tree: Any, filename: str, descriptor: str, delimiter: str) -> int:
    """Fill ``tree`` from the lines of ``filename``; how many were filled comes back."""
    if not filename:
        message("Error", "TTree::ReadFile", "File name not specified")
        return 0
    try:
        with open(filename, newline="") as text:
            held = text.read()
    except OSError:
        message("Error", "TTree::ReadFile", f"Cannot open file: {filename}")
        return 0
    if delimiter == " " and filename.endswith((".csv", ".CSV")):
        delimiter = ","
    return _read(tree, held, descriptor, delimiter)


def read_stream(tree: Any, stream: Any, descriptor: str, delimiter: str) -> int:
    """Fill ``tree`` from the lines a C++ stream has left; how many were filled comes back.

    The stream is left as ROOT's loop leaves it, at its end and no longer good."""
    if not stream.good():
        message("Error", STREAM, "Error reading stream")
        return 0
    text = stream.rest()
    stream.extract("std::string")
    return _read(tree, text, descriptor, delimiter)


def _lines(text: str) -> list[str]:
    """The lines of a text, ended as the first of them is: ``GetNewlineValue`` looks for
    either ending, takes a carriage return for Windows's two characters, and reads nothing at
    all of a text that has neither. Where every ending is a carriage return alone ROOT fills
    the last line a second time, its ``peek`` having ended the stream; here it is read once."""
    ending = re.search("[\r\n]", text)
    if ending is None:
        message("Error", STREAM, "Error reading stream: no newline found.")
        return []
    return [line.removeprefix("\n") for line in text.split(ending.group())]


def _read(tree: Any, text: str, descriptor: str, delimiter: str) -> int:
    """Fill ``tree`` from a text, whose first line describes the branches if nothing else does."""
    lines, before = _lines(text), 1
    if not descriptor and not tree._writable("ReadFile").slots:
        descriptor, lines = _described(lines)
        if not descriptor:
            message("Error", STREAM, "Error reading stream")
            return 0
        before = 2
    reader = _Reader(tree, _columns(tree, _leaves(descriptor, delimiter)), delimiter)
    for number, line in enumerate(lines, start=before):
        reader.line(number, line)
    return reader.filled
