"""ROOT's JSON of the objects a ``THttpServer`` hands out: what ``TBufferJSON`` writes.

A browser asks the server for an object and gets back the text ``TBufferJSON``
would have written for it - one member per line, in streamer order, with the
class's name in front. ``TBufferJSON`` here refuses a histogram, since a
histogram's members are not attributes of the object but the members its file
writer lays out (:mod:`xrdroot.writer`), so this module writes the classes the
server serves from those members, member for member and space for space, at each
of ROOT's four compact levels.

What comes out is checked against ROOT 6.40.04's own answers, character by
character: ``tests/test_pyroot_httpserver_json.py`` keeps the text ROOT wrote for
a four-bin ``TH1F`` at two levels, and the writer must reproduce it. The numbers
are :mod:`xrdroot.pyroot.core.jsonbuffer`'s, which is where the digits ROOT
writes a ``Float32`` and a ``Float64`` with were worked out, so both writers
agree; the layout and the escaping come from there for the same reason.

A class this cannot write is refused by name, in a full sentence: a browser
handed a plausible-looking JSON that describes something else is worse off than
one told what is missing.
"""

from __future__ import annotations

from typing import Any

from ...errors import UnsupportedFeatureError
from ..core.jsonbuffer import LAYOUTS, _digit, _quoted, _remainder, _scalar

__all__ = ["object_json"]

#: The ``$arr`` name of the numbers a class keeps its bins in, which is the width
#: ROOT streams them at: a ``TH1F`` holds ``Float_t``, a ``TH1L`` ``Long64_t``.
STORAGE = {
    "TH1C": "Int8", "TH1S": "Int16", "TH1I": "Int32", "TH1L": "Int64",
    "TH1F": "Float32", "TH1D": "Float64",
    "TH2C": "Int8", "TH2S": "Int16", "TH2I": "Int32", "TH2L": "Int64",
    "TH2F": "Float32", "TH2D": "Float64",
    "TProfile": "Float64",
}  # fmt: skip

#: What every histogram of ROOT's writes first: the object's identity, the line, fill
#: and marker attributes, the cell count and the three axes, and the bars' offset.
HISTOGRAM_HEAD = (
    ("fUniqueID", "uint"), ("fBits", "uint"), ("fName", "text"), ("fTitle", "text"),
    ("fLineColor", "short"), ("fLineStyle", "short"), ("fLineWidth", "short"),
    ("fFillColor", "short"), ("fFillStyle", "short"),
    ("fMarkerColor", "short"), ("fMarkerStyle", "short"), ("fMarkerSize", "float"),
    ("fNcells", "int"), ("fXaxis", "axis"), ("fYaxis", "axis"), ("fZaxis", "axis"),
    ("fBarOffset", "short"), ("fBarWidth", "short"),
)  # fmt: skip

#: The running sums one entry adds to.
SUMS = (
    ("fEntries", "double"), ("fTsumw", "double"), ("fTsumw2", "double"),
    ("fTsumwx", "double"), ("fTsumwx2", "double"),
)  # fmt: skip

#: What every histogram writes after its sums: the drawing limits, the contour and
#: weight arrays, the list of fitted functions, and the buffer of entries waiting to
#: be added to the bins.
HISTOGRAM_TAIL = (
    ("fMaximum", "double"), ("fMinimum", "double"), ("fNormFactor", "double"),
    ("fContour", "doubles"), ("fSumw2", "doubles"), ("fOption", "text"),
    ("fFunctions", "functions"), ("fBufferSize", "int"), ("fBuffer", "doubles"),
    ("fBinStatErrOpt", "int"), ("fStatOverflows", "int"),
)  # fmt: skip

#: The sums a second axis adds, which a ``TH2`` writes between its tail and its bins.
SUMS_2 = (
    ("fScalefactor", "double"), ("fTsumwy", "double"), ("fTsumwy2", "double"),
    ("fTsumwxy", "double"),
)  # fmt: skip

#: What a ``TProfile`` writes after its bins: how many entries each bin took, how their
#: errors are formed, the limits it keeps, and the weight sums of its y.
PROFILE_TAIL = (
    ("fBinEntries", "doubles"), ("fErrorMode", "int"), ("fYmin", "double"),
    ("fYmax", "double"), ("fTsumwy", "double"), ("fTsumwy2", "double"),
    ("fBinSumw2", "doubles"),
)  # fmt: skip

#: Each class this writes, its members in the order ROOT's streamer writes them. A
#: histogram's bins come last, except in a profile, whose own members follow them.
MEMBERS: dict[str, tuple[tuple[str, str], ...]] = {}
for _kind in ("C", "S", "I", "L", "F", "D"):
    MEMBERS[f"TH1{_kind}"] = (*HISTOGRAM_HEAD, *SUMS, *HISTOGRAM_TAIL, ("fArray", "bins"))
    MEMBERS[f"TH2{_kind}"] = (*HISTOGRAM_HEAD, *SUMS, *HISTOGRAM_TAIL, *SUMS_2,
                              ("fArray", "bins"))  # fmt: skip
MEMBERS["TProfile"] = (*HISTOGRAM_HEAD, *SUMS, *HISTOGRAM_TAIL, ("fArray", "bins"),
                       *PROFILE_TAIL)  # fmt: skip
MEMBERS["TNamed"] = (("fUniqueID", "uint"), ("fBits", "uint"), ("fName", "text"),
                     ("fTitle", "text"))  # fmt: skip
MEMBERS["TObjString"] = (("fUniqueID", "uint"), ("fBits", "uint"), ("fString", "text"))
MEMBERS["TObject"] = (("fUniqueID", "uint"), ("fBits", "uint"))

#: A ``TAxis`` as ROOT writes one, in its streamer's order: the name and title it is a
#: ``TNamed`` for, the ten attribute members, and the binning it describes.
AXIS = (
    ("fUniqueID", "uint"), ("fBits", "uint"), ("fName", "text"), ("fTitle", "text"),
    ("fNdivisions", "int"), ("fAxisColor", "short"), ("fLabelColor", "short"),
    ("fLabelFont", "short"), ("fLabelOffset", "float"), ("fLabelSize", "float"),
    ("fTickLength", "float"), ("fTitleOffset", "float"), ("fTitleSize", "float"),
    ("fTitleColor", "short"), ("fTitleFont", "short"), ("fNbins", "int"),
    ("fXmin", "double"), ("fXmax", "double"), ("fXbins", "doubles"),
    ("fFirst", "int"), ("fLast", "int"), ("fBits2", "int"),
    ("fTimeDisplay", "bool"), ("fTimeFormat", "text"), ("fLabels", "null"),
    ("fModLabs", "null"),
)  # fmt: skip

#: The two members a ``TAxis`` has from ``TObject``, which the object keeps nowhere: an
#: axis ROOT makes carries neither an identifier nor a status bit.
AXIS_IDENTITY: dict[str, Any] = {"fUniqueID": 0, "fBits": 0}

#: The list ROOT keeps a histogram's fitted functions in: a ``TList`` named after its
#: class, holding one object per function.
FUNCTIONS_LIST = "TList"


def _refused(classname: str) -> UnsupportedFeatureError:
    """The refusal for a class this writer has no members for."""
    return UnsupportedFeatureError(
        f"THttpServer cannot write the JSON of a {classname}, which is not one of the "
        f"classes it serves: it writes {', '.join(sorted(MEMBERS))}. Register an object "
        "of one of those, or read it with the library's own API"
    )


def _missing(classname: str, name: str) -> UnsupportedFeatureError:
    """The refusal for a class that should hold ``name`` and does not."""
    return UnsupportedFeatureError(
        f"THttpServer cannot write the JSON of this {classname}: its members hold no "
        f"{name}, which every {classname} ROOT writes has. An object this kit makes "
        "carries it, so this one came from a form the server does not serve whole"
    )


def _classname(obj: Any) -> str:
    """The ROOT class of ``obj``, by the name ROOT's JSON gives it."""
    named = getattr(obj, "ClassName", None)
    return str(named()) if callable(named) else type(obj).__name__


def _groups(obj: Any) -> dict[str, Any]:
    """The members ``obj`` keeps for its file writer, in the groups ROOT's streamer
    describes: a histogram keeps them on its ``_xrd`` object, and a plain object keeps
    none, being written from what its own accessors say."""
    held = getattr(getattr(obj, "_xrd", None), "members", None)
    return held if isinstance(held, dict) else {}


def _lookup(groups: Any, name: str) -> Any:
    """The value of member ``name``, in whichever base class keeps it.

    A class's members are the nested dictionaries its bases' members sit in, in the
    order ROOT streams them, so the first match found depth-first is the class's own -
    which is what ``fName`` is at the top, rather than an axis's.
    """
    if not isinstance(groups, dict):
        raise KeyError(name)
    if name in groups:
        return groups[name]
    for value in groups.values():
        try:
            return _lookup(value, name)
        except KeyError:
            continue
    raise KeyError(name)


def _bins(groups: Any) -> Any:
    """The array a histogram's bins are kept in, under the name of the ``TArray`` class
    its storage kind makes: ``TArrayF`` for a ``TH1F``, and a profile's inside the base
    class it nests."""
    if isinstance(groups, dict):
        for key, value in groups.items():
            if key.startswith("TArray"):
                return value
            try:
                return _bins(value)
            except KeyError:
                continue
    raise KeyError("fArray")


def _source(obj: Any) -> dict[str, Any]:
    """What ``obj`` is written from: the members its writer keeps, behind the identity
    members only the object itself knows - the identifier, the status word without the
    heap's two bits, the name and the title. An object registered with a server carries
    ``kMustCleanup``, which ROOT sets on the objects in a folder and writes."""
    named = getattr(obj, "GetName", None)
    title = getattr(obj, "GetTitle", None)
    unique = int(obj.GetUniqueID())
    bits = int(getattr(obj, "_bitword", lambda: 0)()) & 0x00FFFFFF
    return {
        "fUniqueID": unique, "fBits": bits,
        "fName": named() if callable(named) else "",
        "fTitle": title() if callable(title) else "",
        "fString": named() if callable(named) else "",
        **_groups(obj),
    }  # fmt: skip


class _Writer:
    """One export: an object's members, laid out as the compact level asks."""

    def __init__(self, compact: int, bins: str = "") -> None:
        level = _digit(compact, 1)
        self._layout = LAYOUTS[max(0, min(_remainder(level, 5), 3))]
        self._skip = _digit(compact, 100) == 1
        #: The ``$arr`` type a histogram's bins are written as.
        self._bins = bins

    def pair(self, name: str, text: str) -> str:
        """One ``"name" : value`` member."""
        return _quoted(name) + self._layout.colon + text

    def braced(self, members: list[str], depth: int) -> str:
        """A JSON object of ``members``, closed at the depth it opens at."""
        if not self._layout.newline:
            return "{" + self._layout.member_comma.join(members) + "}"
        pad = " " * (self._layout.indent * (depth + 1))
        inner = (self._layout.member_comma + pad).join(members)
        return "{\n" + pad + inner + "\n" + " " * (self._layout.indent * depth) + "}"

    def array(self, items: list[str]) -> str:
        """A JSON array of ``items``, which an empty one writes as ``[]``."""
        return "[" + self._layout.item_comma.join(items) + "]"

    def typed(self, members: list[str], classname: str) -> list[str]:
        """``members`` behind the ``_typename`` ROOT puts in front of them."""
        if self._skip:
            return members
        return [_quoted("_typename") + self._layout.colon + _quoted(classname), *members]

    def whole(self, groups: Any, classname: str, table: Any, depth: int) -> str:
        """One object of ``classname``: its members, in the table's order, braced."""
        written = [self.pair(name, self.member(groups, name, style, depth))
                   for name, style in table]
        return self.braced(self.typed(written, classname), depth)

    def member(self, groups: Any, name: str, style: str, depth: int) -> str:
        """One member of an object, by the style its declaration gives it."""
        if style == "axis":
            held = _lookup(groups, name)
            return self.whole(AXIS_IDENTITY | held, "TAxis", AXIS, depth + 1)
        if style == "null":  # a label list, which only a SetBinLabel fills
            return "null"
        if style == "bins":  # kept in the TArray the storage kind names, not by member
            return self.array([_scalar(each, self._bins, False) for each in _bins(groups)])
        return self.leaf(_lookup(groups, name), style)

    def leaf(self, value: Any, style: str) -> str:
        """A member that is not a class: a number, text, or an array of numbers."""
        if style == "text":
            return _quoted(value)
        if style == "functions":
            return self.functions(value)
        if style == "doubles":
            return self.array([_scalar(each, "Float64", False) for each in value])
        if style == "bool":
            return "true" if value else "false"
        if style == "float":
            return _scalar(float(value), "Float32", False)
        if style == "double":
            return _scalar(float(value), "Float64", False)
        return str(int(value))

    def functions(self, held: Any) -> str:
        """The ``TList`` of a histogram's fitted functions, which must hold none: a
        function's own JSON is not one this writer has members for, and ROOT writes a
        fitted function as the object it is."""
        if held:
            kind = getattr(held[0], "classname", None) or type(held[0]).__name__
            raise UnsupportedFeatureError(
                "THttpServer cannot write the JSON of a histogram that holds a fitted "
                f"{kind}: ROOT writes a function as the object it is, and this writer "
                "has no members for one. Clear the histogram's functions - "
                "TH1::GetListOfFunctions()->Clear() - to serve it"
            )
        members = [self.pair("name", _quoted(FUNCTIONS_LIST)), self.pair("arr", "[]"),
                   self.pair("opt", "[]")]  # fmt: skip
        return self.braced(self.typed(members, FUNCTIONS_LIST), 1)


def object_json(obj: Any, compact: int = 0) -> str:
    """``obj`` as ROOT's ``TBufferJSON`` writes it, at compact level ``compact``."""
    classname = _classname(obj)
    table = MEMBERS.get(classname)
    if table is None:
        raise _refused(classname)
    writer = _Writer(compact, STORAGE.get(classname, ""))
    groups = _source(obj)
    try:
        return writer.whole(groups, classname, table, 0)
    except KeyError as absent:
        raise _missing(classname, str(absent.args[0])) from None
