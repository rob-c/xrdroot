"""The arithmetic of ROOT's ``TGTableLayout``: frames that take one cell of a table or several.

A table is told how many rows and columns it has, and each frame which lines it lies between. The
columns come out as wide as what is in them, then give way or take up the slack as their frames
allow; the rows are treated the same, one direction at a time, by :class:`_Tracks`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import cast

from .arrange import CENTRE, EXPAND, FAR, FIXED, Hints, Host, Pair, Slot, unsigned

__all__ = ["CellHints", "Table", "complaints"]

#: ``kLHintsShrinkX`` and ``kLHintsShrinkY``: the frame may be given less room than it would like.
SHRINK = (1 << 8, 1 << 9)
#: ``kLHintsFillX`` and ``kLHintsFillY``: the frame is made as big as the cells it is in.
FILL = (1 << 10, 1 << 11)


@dataclass
class CellHints(Hints):
    """A frame's hints in a table: the lines it lies between, columns first and then rows."""

    spans: tuple[Pair, Pair] = field(default=((0, 1), (0, 1)))


def complaints(hints: CellHints, columns: int, rows: int) -> list[str]:
    """What ROOT's ``CheckSanity`` says of a frame that lies outside the table."""
    said: list[str] = []
    for (first, last), (near, far), lines in zip(
        hints.spans, (("Left", "Right"), ("Top", "Bottom")), (columns, rows), strict=True
    ):
        wrong = (
            (first == last, f"Attach{near} == Attach{far}"),
            (first > last, f"Attach{near} > Attach{far}"),
            (first > lines - 1, f"Attach{near} illegal value: {first}"),
            (not 1 <= last <= lines, f"Attach{far} illegal value: {last}"),
        )
        said += [words for is_so, words in wrong if is_so]
    return said


@dataclass(eq=False)
class _Track:
    """One column, or one row: the size it would like, the one it has and whether it may change."""

    wanted: int = 0
    size: int = 0
    expands: bool = False
    shrinks: bool = True
    empty: bool = True


class _Tracks:
    """The columns of a table, or its rows."""

    def __init__(self, axis: int, count: int, even: bool) -> None:
        self._axis, self._even = axis, even
        self.tracks = [_Track() for _ in range(count)]

    def _within(self, slot: Slot) -> list[_Track]:
        """The tracks a frame lies in."""
        first, last = cast(CellHints, slot.hints).spans[self._axis]
        return self.tracks[first:last]

    def _length(self, slot: Slot) -> int:
        return slot.frame.measure()[self._axis] + slot.hints.around(self._axis)

    def want(self, slots: list[Slot]) -> None:
        """What each would like: enough for the frames in it alone, then for those across it."""
        shown = [(self._within(slot), self._length(slot)) for slot in slots if slot.shown]
        for track in self.tracks:
            alone = [length for within, length in shown if within == [track]]
            track.wanted = max(alone, default=0)
        self._level()
        for within, length in shown:
            if len(within) > 1:
                _spread(within, length - sum(track.wanted for track in within))
        self._level()

    def _level(self) -> None:
        """All of them what the biggest would like, in a table that was asked to be even."""
        if self._even:
            most = max(track.wanted for track in self.tracks)
            for track in self.tracks:
                track.wanted = most

    def fit(self, slots: list[Slot], room: int) -> None:
        """The size of each in the room there is for them all."""
        for track in self.tracks:
            track.size, track.empty = track.wanted, True
            track.expands, track.shrinks = False, True
        for slot in slots:
            within = self._within(slot)
            for track in within:
                track.empty = False
            if len(within) == 1:
                self._ruled(within[0], slot.hints.flags)
        self._ruled_across(slots)
        for track in self.tracks:
            if track.empty:
                track.shrinks = False
        (self._evenly if self._even else self._each)(unsigned(room))

    def _ruled(self, track: _Track, flags: int) -> None:
        """A frame alone in a track says whether it may grow, and whether it may not shrink."""
        track.expands = track.expands or bool(flags & EXPAND[self._axis])
        track.shrinks = track.shrinks and bool(flags & SHRINK[self._axis])

    def _ruled_across(self, slots: list[Slot]) -> None:
        """What a frame across several asks of all of them, where no one of them does already;
        none is changed until each has been asked."""
        across = [(slot.hints.flags, self._within(slot)) for slot in slots]
        asked = [self._asks(flags, within) for flags, within in across if len(within) > 1]
        for grown, kept in asked:
            for track in grown:
                track.expands = True
            for track in kept:
                track.shrinks = False

    def _asks(self, flags: int, within: list[_Track]) -> tuple[list[_Track], list[_Track]]:
        """The tracks a frame across them would have grow, and those it would have keep."""
        grows = flags & EXPAND[self._axis] and not any(track.expands for track in within)
        keeps = not flags & SHRINK[self._axis] and all(track.shrinks for track in within)
        return within if grows else [], within if keeps else []

    def _evenly(self, room: int) -> None:
        """All the same size, if any of them may change."""
        have = unsigned(sum(track.wanted for track in self.tracks))
        may = any(one.expands for one in self.tracks) if have < room else (
            have > room and any(one.shrinks for one in self.tracks)
        )  # fmt: skip
        if may:
            left = room
            for at, track in enumerate(self.tracks):
                share = left // (len(self.tracks) - at)
                track.size = max(1, share)
                left -= share

    def _each(self, room: int) -> None:
        """Those that may grow share what is over, or those that may shrink what is wanting."""
        have = unsigned(sum(track.wanted for track in self.tracks))
        growing = [track for track in self.tracks if track.expands]
        if have < room and growing:
            _grown(growing, room - have)
        elif have > room:
            _squeezed([track for track in self.tracks if track.shrinks], have - room)

    def span(self, slot: Slot, gap: int, edge: int) -> Pair:
        """Where a frame's cells start, and how long they are together."""
        first, last = cast(CellHints, slot.hints).spans[self._axis]
        start = edge + first * gap + sum(track.size for track in self.tracks[:first])
        size = (last - first - 1) * gap + sum(track.size for track in self.tracks[first:last])
        return unsigned(start), unsigned(size)

    def put(self, slot: Slot, size: int, gap: int, edge: int) -> Pair:
        """Where a frame starts in its cells and how long it is, filling them if it is to."""
        (start, room), hints, axis = self.span(slot, gap, edge), slot.hints, self._axis
        before, around, sits = hints.before(axis), hints.around(axis), hints.sits(axis)
        if hints.flags & FILL[axis]:
            return unsigned(start + before), unsigned(room - around)
        if sits & FAR:
            return unsigned(start + room - (around - before) - size), size
        if sits & CENTRE:
            return unsigned(start + room // 2 - size // 2), size
        return unsigned(start + before), size


def _spread(tracks: list[_Track], lacking: int) -> None:
    """What a frame lacks in the tracks it lies across, shared among them."""
    lacking = max(lacking, 0)
    for at, track in enumerate(tracks):
        share = lacking // (len(tracks) - at)
        track.wanted += share
        lacking -= share


def _grown(growing: list[_Track], over: int) -> None:
    """``over`` pixels shared among the tracks that may grow."""
    for at, track in enumerate(growing):
        share = over // (len(growing) - at)
        track.size += share
        over -= share


def _squeezed(shrinking: list[_Track], over: int) -> None:
    """``over`` pixels taken off the tracks that may shrink, none of them to less than one."""
    while shrinking and over > 0:
        for at, track in enumerate(shrinking):
            less = unsigned(track.size - over // (len(shrinking) - at))
            over, track.size = unsigned(over - (track.size - max(1, less))), max(1, less)
        shrinking = [track for track in shrinking if track.size >= 2]


class Table:
    """``TGTableLayout``: so many rows and columns, and frames that lie between their lines."""

    def __init__(self, host: Host, rows: int, columns: int, even: bool, gap: int) -> None:
        self._host, self._gap, self.rows, self.columns = host, gap, rows, columns
        self._tracks = (_Tracks(0, columns, even), _Tracks(1, rows, even))

    def size(self) -> Pair:
        """What its columns and rows come to, as they were when it last put frames in them."""
        now, options, edge = self._host.extent(), self._host.options(), self._host.edge()
        sizes = []
        for axis, held in enumerate(self._tracks):
            tracks = held.tracks
            whole = 2 * edge + (len(tracks) - 1) * self._gap + sum(one.wanted for one in tracks)
            sizes.append(now[axis] if options & FIXED[axis] else unsigned(whole))
        return sizes[0], sizes[1]

    def lay(self) -> None:
        slots, edge = list(self._host.slots()), self._host.edge()
        for axis, held in enumerate(self._tracks):
            held.want(slots)
            gaps = (len(held.tracks) - 1) * self._gap
            held.fit(slots, self._host.extent()[axis] - gaps - 2 * edge)
        for slot in slots:
            size = slot.frame.measure()
            (x, width), (y, height) = (
                held.put(slot, size[axis], self._gap, edge)
                for axis, held in enumerate(self._tracks)
            )
            slot.frame.place(x, y, width, height)
            slot.frame.settle()
