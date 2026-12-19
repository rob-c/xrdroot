"""Which branch a name in an expression means.

ROOT is generous about names, and so is this. A split object's member is
``P3.Px`` and also ``evt.P3.Px``, the object's name in front of it; a friend's
column is ``alias.x``; a fixed-size array whose branch is called
``ArrayI16[10]`` is written ``ArrayI16``. When a dotted name could be read
more than one way the longest branch it spells wins, so ``evt.P3.Px`` is the
member and never the object ``P3`` with something left over. An object the tree
holds whole names its members beside these - ``fNtrack``, and ``GetNtrack()``
for it as a class's getter spells it - which is what :class:`~.objects.Whole`
learned from the objects themselves. And a leaf of a branch of several is
``point.x``, or ``x`` alone when no other name ends that way.
"""

from __future__ import annotations

import difflib
from collections import Counter
from collections.abc import Collection, Iterator, Mapping, Sequence

from .objects import Whole

__all__ = ["Names"]


class Names:
    """The branches an expression may name, and how to find one from what was written."""

    __slots__ = ("names", "exact", "bare", "whole", "leaves", "spellings")

    def __init__(
        self,
        names: Collection[str],
        whole: Whole | None = None,
        spellings: Mapping[str, str] | None = None,
    ) -> None:
        self.names = list(names)
        #: The members of the tree's whole objects, which a name may call by its getter.
        self.whole = whole
        #: The leaf spellings of a branch - ``one.x`` of the column ``one`` - against the
        #: column each is read as: ROOT names a leaf after the leaf list, and its formulas
        #: write either.
        self.spellings = {} if spellings is None else dict(spellings)
        self.exact = set(self.names)
        #: A name with its array size taken off, against the branch it is.
        self.bare: dict[str, str] = {}
        for name in self.names:
            if "[" in name:
                self.bare.setdefault(name.partition("[")[0], name)
        #: A leaf of a branch of several by its own name - ``x`` for ``point.x`` - where no
        #: other name ends the same way: ``TTree::FindLeaf`` finds a leaf by its name alone.
        self.leaves: dict[str, str] = {}
        ends = Counter(name.rpartition(".")[2] for name in self.names)
        for name in self.names:
            end = name.rpartition(".")[2]
            if "." in name and ends[end] == 1 and end not in self.exact:
                self.leaves[end] = name

    def find(self, written: str) -> str | None:
        """The branch spelled exactly ``written``, or with its array size left off."""
        if written in self.exact:
            return written
        return self.bare.get(written)

    def resolve(self, written: str) -> tuple[str, str] | None:
        """The branch a dotted name starts with, and what of the name is left after it.

        ``None`` means no branch at all. Something left over is a member of an
        object the tree holds whole, which the caller refuses by name.

        A leaf's own spelling - ``one.x`` of the column ``one``, or ``x`` where no other
        leaf is called that - is the column it is read as, and is asked for before any
        branch is, since the branch's name alone reads the same values.
        """
        if written in self.spellings:
            return self.spellings[written], ""
        parts = written.split(".")
        for stop in range(len(parts), 0, -1):
            for start in self._starts(parts, stop):
                found = self.find(".".join(parts[start:stop]))
                if found is not None:
                    return found, ".".join(parts[stop:])
        leaf = self.leaves.get(written)
        return None if leaf is None else (leaf, "")

    def _starts(self, parts: list[str], stop: int) -> Iterator[int]:
        """Where a name may start: the front, or past a leading object's name."""
        yield 0
        for start in range(1, stop):
            if self.find(".".join(parts[:start])) is None:
                return
            yield start

    def member(self, parts: Sequence[str]) -> str | None:
        """The member of an object the tree holds whole that ``parts`` spells, if one is.

        ``GetNtrack()`` names ``fNtrack`` and ``fH.GetXaxis().GetXmax()`` names
        ``fH.fXaxis.fXmax``: ROOT's formulas ask the class for the method's
        member, and with no class to ask here the getter is the member's other
        spelling.
        """
        return None if self.whole is None else self.whole.member(parts)

    def holds(self, parts: Sequence[str]) -> str | None:
        """The object here that ``parts`` leads into, whether or not it has the last name.

        A method of an object read from a file is refused for what it is - the
        object is here and answers no such name - and never as a name nothing
        has at all.
        """
        return self.whole.owner(parts) if self.whole is not None else None

    def tested(self, parts: Sequence[str]) -> str | None:
        """The column a ``TestBitNumber(i)`` of an object the tree holds whole is read from.

        ``TBits::TestBitNumber`` asks after one bit, which is a value per bit
        position that the call's own argument indexes - so the name is a
        dimension deeper than the object, and :meth:`dimensions` says how much
        deeper, for the caller to index the bit it asks about.
        """
        return self.whole.tested(parts) if self.whole is not None else None

    def dimensions(self, name: str) -> int:
        """How many dimensions a member of an object the tree holds whole has."""
        return 0 if self.whole is None else self.whole.dims.get(name, 0)

    def nearest(self, written: str, others: Collection[str] = ()) -> str:
        """A clause naming the branches that look most like ``written``, for a refusal."""
        close = difflib.get_close_matches(written, [*self.names, *others], n=3, cutoff=0.6)
        if close:
            return "the nearest are " + ", ".join(repr(name) for name in close)
        if not self.names:
            return "there are no branches to read"
        shown = ", ".join(repr(name) for name in self.names[:8])
        more = f" and {len(self.names) - 8} more" if len(self.names) > 8 else ""
        return f"there is {shown}{more}"
