"""An object told member by member, in the order its streamer tells them.

``TBufferJSON`` writes an object as its class's members in streamer order. The writer of ROOT
files keeps that order for every class it writes, so an object whose members that writer is
given - a solid, a pad - needs no table of its own here: its bases' members come first, then its
own, each as the type the description declares.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...winfo import INFOS
from ...writer import CANVAS_FLAGS, CANVAS_SIZES, CANVAS_WINDOW, Record, layout_of

__all__ = ["Packed", "Told", "told"]

#: The NumPy type of each basic streamer type; 20 more is an array of it, 40 more one that
#: another member counts.
BASIC: dict[int, Any] = {
    1: np.int8, 2: np.int16, 3: np.int32, 4: np.int64, 5: np.float32, 6: np.int32,
    8: np.float64, 9: np.float64, 11: np.uint8, 12: np.uint16, 13: np.uint32, 14: np.uint64,
    15: np.uint32, 16: np.int64, 17: np.uint64, 18: np.bool_, 19: np.float32,
}  # fmt: skip
#: How far apart a basic type's numbers for one value, an array and a counted array are.
STEP = 20
#: The streamer types of a base class, and of a ``TString``.
BASES, TEXT = frozenset({0, 66, 67}), 65
#: ROOT's lists, and those of them that keep an option beside each object.
LISTS, OPTIONED = ("TList", "THashList", "TObjArray"), ("TList", "THashList")
#: The NumPy type of what each of ROOT's arrays of numbers holds.
ARRAYS: dict[str, Any] = {
    "TArrayC": np.int8, "TArrayS": np.int16, "TArrayI": np.int32, "TArrayL": np.int64,
    "TArrayL64": np.int64, "TArrayF": np.float32, "TArrayD": np.float64,
}  # fmt: skip
#: ``TObject::kMustCleanup``, which a histogram is made with and a pad gives all it draws.
CLEANED = 1 << 3
#: The bits some classes are made with, which the writer of files has no need of:
#: ``TGraph::kIsSortedX`` beside a histogram's.
MADE_WITH = {"TH1": CLEANED, "TGraph": 1 << 10}
#: The members a class has in ROOT 6.40 after those of the version files are written in.
SINCE: dict[str, dict[str, Any]] = {
    "TGraph": {"fOption": ""},
    "TGraph2D": {"fZout": 0.0, "fFunctions": Record("TList", []), "fUserHisto": False},
}
#: What a member an old file had no value for is in ROOT, where that is not zero:
#: ``TH1::kNeutral``.
ABSENT = {"fStatOverflows": 2}
#: A base that has no members, and that nothing describes.
EMPTY = "TQObject"
#: The bits a canvas keeps its flags in too, beside the members of the same names.
CANVAS_BITS = {"kShowEventStatus": 1 << 15, "kAutoExec": 1 << 16, "kMenuBar": 1 << 17,
               "kMoveOpaque": 1 << 20, "kResizeOpaque": 1 << 21}  # fmt: skip
#: ROOT 6.40's description of a ``THStack``, which no file of a stack alone has needed.
INFOS.setdefault("THStack", (1918797077, 2, (
    ("TStreamerBase", "TNamed", "The basis for a named object (name, title)", 67, 0, 0, 0,
     (0, -541636036, 0, 0, 0), "BASE", (1,)),
    ("TStreamerObjectPointer", "fHists", "Pointer to array of TH1", 64, 8, 0, 0, (0,) * 5,
     "TList*", ()),
    ("TStreamerObjectPointer", "fHistogram", "Pointer to histogram used for drawing axis", 64,
     8, 0, 0, (0,) * 5, "TH1*", ()),
    ("TStreamerBasicType", "fMaximum", "Maximum value for plotting along y", 8, 8, 0, 0,
     (0,) * 5, "double", ()),
    ("TStreamerBasicType", "fMinimum", "Minimum value for plotting along y", 8, 8, 0, 0,
     (0,) * 5, "double", ()),
)))  # fmt: skip
#: What of a ``TObject``'s bits is written: not the two that say where it was made.
BITS = 0x00FFFFFF


class Packed:
    """Numbers of one byte each, which are sent packed as text at every compact level."""

    def __init__(self, data: bytes) -> None:
        self.values = np.frombuffer(data, np.uint8)


class Told:
    """A class's name and its members, each a number, text, an array, another object told, or
    a list of any of these."""

    def __init__(self, classname: str, members: Mapping[str, Any]) -> None:
        self.classname = classname
        self.members = members

    def __repr__(self) -> str:
        return f"<{self.classname} told: {', '.join(self.members)}>"


def _marked(members: Iterable[tuple[str, Any]], bits: int) -> Iterator[tuple[str, Any]]:
    """``members``, with ``bits`` set besides those there are."""
    for name, value in members:
        yield name, np.uint32(int(value) | bits) if name == "fBits" else value


def _drawn(primitives: Told) -> Told:
    """The list of what a pad draws, each marked as what the pad is to be told the end of."""
    for one in primitives.members["arr"]:
        one.members.update(_marked([("fBits", one.members["fBits"])], CLEANED))
    return primitives


class told:
    """What the writer of files is handed, as :class:`Told`: its records, and the histograms,
    graphs and functions that have members of their own. Each is told once, so that an object
    held twice is written once and pointed to after."""

    def __init__(self) -> None:
        self.made: dict[int, tuple[Any, Told]] = {}

    def __call__(self, record: Any) -> Any:
        """``record`` and all it holds; a number or text is itself."""
        if isinstance(record, (list, tuple)):
            return [self(one) for one in record]
        classname, held = getattr(record, "classname", None), getattr(record, "members", None)
        if classname is None or held is None:
            return record
        if id(record) not in self.made:
            members: dict[str, Any] = {}
            self.made[id(record)] = (record, Told(classname, members))
            members.update(self.listed(classname, held, getattr(record, "name", ""))
                           if classname in LISTS else self.flat(classname, held))  # fmt: skip
        return self.made[id(record)][1]

    def listed(self, classname: str, held: Any, name: str = "") -> Iterator[tuple[str, Any]]:
        """A list as ROOT tells one: its name, what it holds, and the option of each."""
        yield "name", name or classname
        yield "arr", [self(one) for one in held]
        if classname in OPTIONED:
            options = list(getattr(held, "options", None) or [""] * len(held))
            yield "opt", [str(option) for option in options]

    def flat(self, classname: str, row: Mapping[str, Any]) -> Iterator[tuple[str, Any]]:
        """The members of a class as ROOT's streamer comes to them, its bases' first."""
        if classname == "TCanvas":
            yield from self.canvas(row)
        elif classname == "TObject":
            yield "fUniqueID", np.uint32(row.get("fUniqueID", 0))
            yield "fBits", np.uint32(int(row.get("fBits", 0)) & BITS)
        elif classname == "TPad":
            yield from ((name, _drawn(value) if name == "fPrimitives" else value)
                        for name, value in self.described(classname, row))  # fmt: skip
        elif classname != EMPTY:
            yield from _marked(self.described(classname, row), MADE_WITH.get(classname, 0))
            for name, value in SINCE.get(classname, {}).items():
                yield name, self(value)

    def described(self, classname: str, row: Mapping[str, Any]) -> Iterator[tuple[str, Any]]:
        """The members the description of a class names, in its order."""
        layout = layout_of(classname)
        if layout is None:
            raise UnsupportedFeatureError(
                f"the JSON of a {classname} is not supported: xrdroot has no description of "
                "the class to tell its members by")
        for element in layout[2]:
            yield from self.member(element, row)

    def canvas(self, row: Mapping[str, Any]) -> Iterator[tuple[str, Any]]:
        """A canvas, which ROOT streams by hand: its pad, and then its window."""
        bits = CLEANED + sum(bit for name, bit in CANVAS_BITS.items() if row[name])
        yield from _marked(self.flat("TPad", row["TPad"]), bits)
        yield "fDISPLAY", row["fDISPLAY"]
        yield "fDoubleBuffer", np.int32(row["fDoubleBuffer"])
        yield "fRetained", bool(row["fRetained"])
        yield from ((name, np.float32(row[name])) for name in CANVAS_SIZES)
        yield from ((name, int(row[name])) for name, _ in CANVAS_WINDOW)
        yield "fCatt", self.object(row["fCatt"], "TAttCanvas")
        yield from ((name, bool(row[name])) for name in ("kMoveOpaque", "kResizeOpaque"))
        yield "fHighLightColor", np.int16(row["fHighLightColor"])
        yield from ((name, bool(row[name])) for name in CANVAS_FLAGS)

    def member(self, element: Any, row: Mapping[str, Any]) -> Iterator[tuple[str, Any]]:
        """One member a description has, or all those of a base."""
        name, stype = str(element[1]), int(element[3])
        value = row.get(name, ABSENT.get(name))
        if stype not in BASES:
            yield name, self.typed(value, stype, str(element[8]).rstrip("*"))
        elif name in ARRAYS:
            yield "fArray", np.asarray(() if value is None else value, dtype=ARRAYS[name])
        else:
            yield from self.flat(name, row if value is None else value)

    def typed(self, value: Any, stype: int, typename: str = "") -> Any:
        """A member's value as the type its description declares."""
        if stype == TEXT:
            return str(value or "")
        kind = BASIC.get(stype % STEP) if stype < 3 * STEP else ARRAYS.get(typename)
        if kind is None:
            return self.object(value, typename)
        if stype >= STEP:
            return np.asarray(() if value is None else value, dtype=kind)
        return kind(0 if value is None else value)

    def object(self, value: Any, typename: str) -> Any:
        """An object a member is or points to. One whose class the description fixes may be
        there as no more than its members."""
        if typename in LISTS and isinstance(value, list):
            return Told(typename, dict(self.listed(typename, value)))
        if isinstance(value, Mapping):
            return Told(typename, dict(self.flat(typename, value)))
        return self(value)
