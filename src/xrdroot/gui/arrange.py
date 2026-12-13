"""Where the frames of a window go: the arithmetic of ROOT's layout managers, and no widgets.

A frame that holds others gives each a place by a rule: in a line, in a grid, in tiles that
wrap. The rule needs two answers of every frame in it - how big it would like to be, and how it
wants to sit in the room there is - and these classes turn those into positions. They are told
of frames through :class:`Frame`, so a recorded window, a test's plain object or a toolkit's
widget can all be arranged by them.

The numbers are ROOT's to the pixel, which means its C++ integers' too: a size is 32 bits and
unsigned there, so a frame squeezed below nothing comes out enormous rather than negative, and
:func:`unsigned` and :func:`signed` say where that happens.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Protocol

__all__ = ["SANE", "Details", "Frame", "Grid", "Hints", "Host", "Line", "Row", "Rubber",
           "Scaled", "Slot", "Tiles", "signed", "unsigned"]  # fmt: skip

#: How a frame sits across the room it has: ``kLHintsLeft`` is nothing more than neither of these.
CENTRE, FAR = 1 << 1, 1 << 2
#: How far up the same two are for the other direction, ``kLHintsCenterY`` and ``kLHintsBottom``.
DOWN = 3
#: ``kLHintsExpandX`` and ``kLHintsExpandY``: the frame takes the room there is.
EXPAND = (1 << 6, 1 << 7)
#: ``kFixedWidth`` and ``kFixedHeight``: a holder that keeps the size it has whatever is in it.
FIXED = (1 << 7, 1 << 9)
#: The most ROOT takes a computed length for; past it a subtraction went below nothing.
SANE = 32768

#: A width and a height, or an x and a y.
Pair = tuple[int, int]


def unsigned(number: int) -> int:
    """``number`` as a C++ ``UInt_t`` keeps it."""
    return number & 0xFFFFFFFF


def signed(number: int) -> int:
    """``number`` as a C++ ``Int_t`` keeps it."""
    return ((number + 0x80000000) & 0xFFFFFFFF) - 0x80000000


def halves(number: int, by: int) -> int:
    """``number / by`` as C++ divides whole numbers, which is towards nought."""
    return number // by if number >= 0 else -(-number // by)


class Frame(Protocol):
    """What is arranged: something that has a size it would like, and goes where it is put."""

    def measure(self) -> Pair:
        """The width and height it would like."""

    def move(self, x: int, y: int) -> None:
        """Go there, and stay the size it is."""

    def place(self, x: int, y: int, width: int, height: int) -> None:
        """Go there, be that size, and arrange what is inside."""

    def settle(self) -> None:
        """Arrange what is inside, where it is."""

    def widen(self, width: int) -> None:
        """Be that wide and as high as it would like."""


@dataclass
class Hints:
    """How one frame would sit in the room there is for it, and the space to leave around it."""

    flags: int = (1 << 0) | (1 << 3)
    left: int = 0
    right: int = 0
    top: int = 0
    bottom: int = 0

    def before(self, axis: int) -> int:
        """The space to leave before it: 0 for across, 1 for down."""
        return self.top if axis else self.left

    def around(self, axis: int) -> int:
        """The space to leave on both sides of it."""
        return self.top + self.bottom if axis else self.left + self.right

    def sits(self, axis: int) -> int:
        """:data:`CENTRE`, :data:`FAR`, both or neither."""
        return (self.flags >> (DOWN * axis)) & (CENTRE | FAR)

    def expands(self, axis: int) -> bool:
        """Does it take all the room there is that way?"""
        return bool(self.flags & EXPAND[axis])


@dataclass
class Slot:
    """A frame where it was added: how it sits there, and whether it is shown."""

    frame: Frame
    hints: Hints = field(default_factory=Hints)
    shown: bool = True


class Host(Protocol):
    """What the frames are in: its size, its border, its options and its slots."""

    def extent(self) -> Pair:
        """Its width and height now."""

    def edge(self) -> int:
        """The width of its border."""

    def options(self) -> int:
        """ROOT's frame options, for the sizes that are fixed."""

    def slots(self) -> Iterable[Slot]:
        """The frames in it, in the order they were added."""


def _widest(slots: Iterable[Slot]) -> Pair:
    """The width of the widest of them and the height of the highest."""
    sizes = [slot.frame.measure() for slot in slots]
    return max((one[0] for one in sizes), default=0), max((one[1] for one in sizes), default=0)


def _kept(host: Host, size: Pair) -> Pair:
    """``size``, but for what the host was told to keep."""
    now, options = host.extent(), host.options()
    width, height = (now[one] if options & FIXED[one] else size[one] for one in (0, 1))
    return unsigned(width), unsigned(height)


def _turned(axis: int, along: int, across: int) -> Pair:
    """A pair said as along a line and across it, as a width and a height."""
    return (across, along) if axis else (along, across)


@dataclass
class _Room:
    """The room a line has for its frames, as it is given out from both ends."""

    near: int
    far: int
    #: How many share what the others leave, and what each of them gets of it.
    sharers: int = 0
    each: int = 0
    #: The largest of those that would be centred, and what there is for one when that is more.
    largest: int = 0
    short: int = 0
    #: What was left over of the sharing, pixel by pixel, and what is owed of it so far.
    odd: int = 0
    owed: int = 0

    def stretch(self, size: int, padding: int) -> int:
        """How long a frame that takes its share is, the odd pixels going to one now and then."""
        ample = self.each >= self.largest
        length = self.each - padding if ample else size + self.short
        self.owed += self.odd
        if self.owed >= self.sharers:
            self.owed -= self.sharers
            length += 1
        return unsigned(length)

    def slack(self, size: int, padding: int) -> int:
        """The space on either side of a frame in the middle of its share."""
        if self.each >= self.largest:
            return unsigned(self.each - padding - size) >> 1
        return self.short >> 1

    def take(self, length: int, before: int, around: int, far: int) -> int:
        """Where a frame of that length starts, at the end it belongs to."""
        if far:
            start = signed(self.far - length - (around - before))
            self.far = signed(self.far - length - around)
            return start
        start = signed(self.near + before)
        self.near = signed(self.near + length + around)
        return start


class Line:
    """Frames one after another, across or down: ``TGHorizontalLayout``, ``TGVerticalLayout``."""

    def __init__(self, host: Host, axis: int) -> None:
        self._host, self._axis = host, axis

    def _shown(self) -> list[Slot]:
        return [slot for slot in self._host.slots() if slot.shown]

    def size(self) -> Pair:
        """As long as all of them and as thick as the thickest, with the space around each."""
        axis, edge = self._axis, 2 * self._host.edge()
        along, across = 0, 0
        for slot in self._shown():
            size = slot.frame.measure()
            along += size[axis] + slot.hints.around(axis)
            across = max(across, size[1 - axis] + slot.hints.around(1 - axis))
        return _kept(self._host, _turned(axis, along + edge, across + edge))

    def _room(self, slots: list[Slot]) -> _Room:
        """What is left to share once the frames that keep their own length have it."""
        axis, edge = self._axis, self._host.edge()
        whole = self._host.extent()[axis]
        room = _Room(edge, whole - edge)
        left, wanted = whole - 2 * edge, 0
        for slot in slots:
            length = slot.frame.measure()[axis] + slot.hints.around(axis)
            expands = slot.hints.expands(axis)
            if expands or slot.hints.sits(axis) & CENTRE:
                room.sharers += 1
                wanted += length
                room.largest = 0 if expands else max(room.largest, length)
            else:
                left = max(left - length, 0)
        if room.sharers:
            room.each, room.odd = halves(left, room.sharers), left % room.sharers
            if room.each < room.largest:
                room.short = halves(left - wanted, room.sharers)
        return room

    def _across(self, hints: Hints, size: int) -> Pair:
        """Where a frame starts across the line, and how thick it is."""
        axis, edge = 1 - self._axis, self._host.edge()
        whole, before = self._host.extent()[axis], hints.before(axis)
        if hints.expands(axis):
            return before + edge, unsigned(whole - 2 * edge - hints.around(axis))
        if hints.sits(axis) & FAR:
            after = hints.around(axis) - before
            return signed(whole - edge - size - after), size
        if hints.sits(axis) & CENTRE:
            return signed(unsigned(whole - 2 * edge - size) >> 1), size
        return before + edge, size

    def _along(self, hints: Hints, size: int, room: _Room) -> Pair:
        """Where a frame starts along the line, and how long it is."""
        axis = self._axis
        around, slack = hints.around(axis), 0
        if hints.expands(axis):
            size = room.stretch(size, around)
        elif hints.sits(axis) & CENTRE:
            slack = room.slack(size, around)
        room.near = signed(room.near + slack)
        start = room.take(size, hints.before(axis), around, hints.sits(axis) & FAR)
        room.near = signed(room.near + slack)
        return start, size

    def _bounded(self, at: int, width: int, height: int) -> tuple[int, int, int]:
        """What a line going down makes of a length that went below nothing."""
        if self._axis == 0:
            return at, width, height
        at = self._host.edge() + 1 if at > SANE else at
        return at, 1 if width > SANE else width, 1 if height > SANE else height

    def lay(self) -> None:
        """Put each frame that is shown in its place."""
        slots = self._shown()
        room = self._room(slots)
        for slot in slots:
            size = slot.frame.measure()
            start, length = self._along(slot.hints, size[self._axis], room)
            side, depth = self._across(slot.hints, size[1 - self._axis])
            x, y = _turned(self._axis, start, side)
            width, height = _turned(self._axis, length, depth)
            x, width, height = self._bounded(x, width, height)
            slot.frame.place(x, y, width, height)


class Row:
    """Frames at the size they would like, so far apart: ``TGRowLayout``, ``TGColumnLayout``."""

    def __init__(self, host: Host, axis: int, gap: int = 0) -> None:
        self._host, self._axis, self._gap = host, axis, gap

    def _sizes(self) -> list[tuple[Slot, Pair]]:
        return [(slot, slot.frame.measure()) for slot in self._host.slots() if slot.shown]

    def size(self) -> Pair:
        axis, edge = self._axis, 2 * self._host.edge()
        sizes = [size for _, size in self._sizes()]
        along = sum(size[axis] + self._gap for size in sizes) + edge - self._gap
        across = max((size[1 - axis] for size in sizes), default=0) + edge
        return _kept(self._host, _turned(axis, along, across))

    def lay(self) -> None:
        edge = self._host.edge()
        at = edge
        for slot, size in self._sizes():
            slot.frame.move(*_turned(self._axis, at, edge))
            slot.frame.settle()
            at += size[self._axis] + self._gap


class Grid:
    """Frames in cells all as big as the biggest of them: ``TGMatrixLayout``."""

    def __init__(self, host: Host, rows: int, columns: int, gap: int = 0) -> None:
        if not rows and not columns:
            raise ValueError("a grid is laid out by its rows or by its columns: give one of them")
        self._host, self._rows, self._columns, self._gap = host, rows, columns, gap

    def _shape(self, count: int) -> Pair:
        """How many columns and rows hold ``count`` frames."""
        rows = self._rows or -(-count // self._columns)
        return self._columns or -(-count // self._rows), rows

    def size(self) -> Pair:
        slots = list(self._host.slots())
        (width, height), gap = _widest(slots), self._gap
        columns, rows = self._shape(len(slots))
        return columns * (width + gap) + gap, rows * (height + gap) + gap + self._host.edge()

    def _cell(self, at: int) -> Pair:
        """The column and the row of the frame that is number ``at``."""
        if self._columns:
            return at % self._columns, at // self._columns
        return at // self._rows, at % self._rows

    def lay(self) -> None:
        """Each in its cell; a grid of so many of both has no place for the rest."""
        slots = list(self._host.slots())
        (width, height), gap = _widest(slots), self._gap
        held = self._rows * self._columns or len(slots)
        for at, slot in enumerate(slots[:held]):
            column, row = self._cell(at)
            slot.frame.move(
                gap + column * (width + gap), gap + self._host.edge() + row * (height + gap)
            )
            slot.frame.settle()


class Tiles:
    """Frames in rows, or in columns, that go on to the next when one is full:
    ``TGTileLayout`` and ``TGListLayout``."""

    def __init__(self, host: Host, axis: int, gap: int = 0) -> None:
        self._host, self._axis, self._gap = host, axis, gap
        #: Where the first goes, which is twice as far down as it is across.
        self._first = (gap, gap << 1)

    def _places(self, slots: list[Slot], biggest: Pair) -> tuple[list[Pair], list[int]]:
        """The corner of each tile's cell, and the one after the last."""
        axis, gap, at = self._axis, self._gap, list(self._first)
        step = (biggest[0] + gap, biggest[1] + gap + (gap >> 1))
        most = max(self._host.extent()[axis], biggest[axis] + (gap << 1))
        corners = []
        for _ in slots:
            corners.append((at[0], at[1]))
            at[axis] += step[axis]
            if at[axis] + biggest[axis] > most:
                at[axis] = self._first[axis]
                at[1 - axis] += step[1 - axis]
        return corners, at

    def size(self) -> Pair:
        """As long as it is now, or as one tile needs, and as thick as the rows of them come to."""
        axis, gap, now = self._axis, self._gap, self._host.extent()
        slots = list(self._host.slots())
        biggest = _widest(slots)
        _, after = self._places(slots, biggest)
        thick = after[1 - axis]
        if after[axis] != self._first[axis]:
            thick += biggest[1 - axis] + gap
        along = max(now[axis], biggest[axis] + (gap << 1))
        return _turned(axis, along, max(thick, now[1 - axis]))

    def lay(self) -> None:
        slots = list(self._host.slots())
        biggest = _widest(slots)
        for slot, corner in zip(slots, self._places(slots, biggest)[0], strict=True):
            size = slot.frame.measure()
            x, y = (
                corner[way] + self._within(slot.hints.sits(way), biggest[way], size[way])
                for way in (0, 1)
            )
            slot.frame.move(x, y)
            if slot.hints.expands(0):
                slot.frame.widen(biggest[0])

    @staticmethod
    def _within(sits: int, room: int, size: int) -> int:
        """How far into its cell a tile starts: the middle, the far side, or the near one."""
        if sits & CENTRE:
            return (room - size) >> 1
        return room - size if sits & FAR else 0


class Details:
    """Frames under one another, each as wide as what they are in: ``TGListDetailsLayout``."""

    def __init__(self, host: Host, gap: int = 0, width: int = 0) -> None:
        self._host, self._gap, self.width = host, gap, width

    def _step(self, height: int) -> int:
        return height + self._gap + (self._gap >> 1)

    def size(self) -> Pair:
        slots = list(self._host.slots())
        width, height = _widest(slots)
        shown = sum(slot.shown for slot in slots)
        return self.width or width, (self._gap << 1) + shown * self._step(height)

    def lay(self) -> None:
        slots = list(self._host.slots())
        height, at = _widest(slots)[1], self._gap << 1
        for slot in slots:
            if slot.shown:
                own = slot.frame.measure()[1]
                slot.frame.place(self._gap, at, self._host.extent()[0], own)
                slot.frame.settle()
                at += self._step(height)


@dataclass
class Scaled(Hints):
    """A frame's hints in a :class:`Rubber` sheet: its place and size there, in characters."""

    #: Its x, y, width and height.
    box: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    #: Which of those grow with the sheet: a bit for each, in that order.
    grows: int = 0


class Rubber:
    """Frames where they were put, in characters, that move and grow as what they are in is
    stretched from the size it had at first: ``TGXYLayout``."""

    def __init__(self, host: Host, character: Pair) -> None:
        self._host, self._character = host, character
        self._first: Pair | None = None

    def size(self) -> Pair:
        """The size it had when it first laid them out, and nothing until then."""
        return self._first or (0, 0)

    def lay(self) -> None:
        now = self._host.extent()
        self._first = first = self._first or now
        stretch = [max(now[way] / first[way], 1.0) if first[way] else 1.0 for way in (0, 1)]
        for slot in self._host.slots():
            if slot.shown and isinstance(slot.hints, Scaled):
                x, y, width, height = (
                    int(one * self._character[at % 2] * self._by(slot.hints, at, stretch) + 0.5)
                    for at, one in enumerate(slot.hints.box)
                )
                slot.frame.place(x, y, width, height)
                slot.frame.settle()

    @staticmethod
    def _by(hints: Scaled, at: int, stretch: list[float]) -> float:
        """How much longer one of the four is than it was at first."""
        return stretch[at % 2] if hints.grows >> at & 1 else 1.0
