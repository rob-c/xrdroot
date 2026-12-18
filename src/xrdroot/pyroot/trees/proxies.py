"""``TBranchProxyDirector`` and the branch proxies a ``TTree::MakeProxy`` class holds.

ROOT's proxy generator writes a selector whose members are named after the
tree's branches and typed ``TFloatProxy``, ``TArrayIntProxy`` and their kin, all
pointed at one director. ``Process(entry)`` tells the director which entry is
being read - ``fDirector.SetReadEntry(entry)`` - and the user's script, included
into the class, reads ``px`` as if it were the number: each proxy reads its
branch at the director's entry when it is used. The classes here are those, by
ROOT's names, so the header the generator writes is translated and run as it
stands.

A proxy of a single value converts to its number and takes part in arithmetic
and comparisons as one; a proxy of an array is indexed, ``At(i)``, and counted
with ``GetEntries()``. ``CreateHistogram`` books the ``htemp`` the generated
class fills: one hundred bins, no range, able to grow - the histogram whose
range ROOT works out from its first entries.
"""

from __future__ import annotations

import operator
import re
from collections.abc import Callable, Iterable, Iterator
from typing import Any

import numpy as np

__all__ = [
    "TBranchProxyDirector",
    "TArrayProxy",
    "TArrayType",
    "TMultiArrayType",
    "TArrayCharProxy",
    *(f"T{name}Proxy" for name in (
        "Double", "Double32", "Float", "Float16", "UInt", "ULong", "ULong64", "UShort", "UChar",
        "Int", "Long", "Long64", "Short", "Char", "Bool",
    )),
    *(f"TArray{name}Proxy" for name in (
        "Double", "Double32", "Float", "Float16", "UInt", "ULong", "ULong64", "UShort", "UChar",
        "Int", "Long", "Long64", "Short", "Bool",
    )),
]  # fmt: skip


#: One dimension of a leaf's title: ``[3]``, ``[n]``.
DIMENSION = re.compile(r"\[([^\]]*)\]")


def _held(pointer: Any) -> Any:
    """What a pointer the translation passes - ``&fDirector`` - points at."""
    deref = getattr(pointer, "__deref__", None)
    return deref() if callable(deref) else pointer


class TBranchProxyDirector:
    """The tree and the entry every proxy of a generated class reads.

    ``SetReadEntry`` is what the generated ``Process`` calls before the script
    runs; the tree's own entry is moved there too, as ``TTree::LoadTree`` moves
    it in ROOT, so what reads the tree directly reads the same entry.
    """

    def __init__(self, tree: Any = None, entry: int = -1) -> None:
        self.fTree = _held(tree)
        self.fEntry = int(entry)

    def SetTree(self, tree: Any) -> Any:
        """Point every proxy at ``tree`` from now on; the tree before, as ROOT returns it."""
        before, self.fTree = self.fTree, _held(tree)
        self.fEntry = -1
        return before

    def GetTree(self) -> Any:
        return self.fTree

    def SetReadEntry(self, entry: int) -> None:
        self.fEntry = int(entry)
        if self.fTree is not None:
            self.fTree._read_entry = self.fEntry

    def GetReadEntry(self) -> int:
        return self.fEntry

    def _leaf(self, branch: str) -> Any:
        info = self.fTree._branch_info(branch)
        return info.leaves[0] if info is not None and info.leaves else None

    def _value(self, branch: str) -> Any:
        """What ``branch`` holds in the entry being read."""
        leaf = self._leaf(branch)
        self.fTree._read_entry = self.fEntry
        return self.fTree._current(branch if leaf is None else leaf.column)

    def _rows(self, branch: str) -> tuple[int, ...]:
        """The sizes of a row of an array of arrays - ``(3,)`` for ``m[2][3]`` - read from its
        leaf's title, as ``TArrayType<T, 3>`` gives them to ROOT's proxy."""
        leaf = self._leaf(branch)
        sizes = DIMENSION.findall("" if leaf is None else leaf.title)[1:]
        return tuple(int(size) for size in sizes) if all(map(str.isdigit, sizes)) else ()

    def CreateHistogram(self, options: Any = "") -> Any:
        """``htemp``: the histogram the generated class fills, as ROOT books it.

        Its axis has no range, so its first entries set one and later ones may
        widen it; drawn ``same``, it takes the binning of the histogram already on
        the pad instead, and cannot grow. It has the tree's line, fill and marker
        attributes, and is in no directory.
        """
        from ..core.environ import gEnv
        from ..core.hists import TH1, TH1F
        from ..graphics.pads import current

        nbins = int(gEnv.GetValue("Hist.Binning.1D.x", 100))
        low = high = 0.0
        same = "same" in str(options)
        pad = current()
        if same and pad is not None:
            low, high, nbins = _pad_range(pad, nbins)
        made = TH1F("htemp", "htemp", nbins, low, high)
        _dressed(made, self.fTree)
        if not same:
            made.SetCanExtend(TH1.kAllAxes)
        made.GetXaxis().SetTitle("var")
        made.SetDirectory(None)
        if "e" in str(options):
            made.Sumw2()
        return made


def _pad_range(pad: Any, nbins: int) -> tuple[float, float, int]:
    """The binning a ``same`` draw takes: the first histogram's on the pad, or the pad's."""
    from ..core.hists import TH1

    for drawn in pad.GetListOfPrimitives():
        if isinstance(drawn, TH1):
            axis = drawn.GetXaxis()
            return float(axis.GetXmin()), float(axis.GetXmax()), int(axis.GetNbins())
    return float(pad.GetUxmin()), float(pad.GetUxmax()), nbins


def _dressed(histogram: Any, tree: Any) -> None:
    """Give ``histogram`` the tree's line, fill and marker attributes."""
    for attribute in ("LineColor", "LineWidth", "LineStyle", "FillColor", "FillStyle",
                      "MarkerStyle", "MarkerColor", "MarkerSize"):  # fmt: skip
        getattr(histogram, f"Set{attribute}")(getattr(tree, f"Get{attribute}")())


class _BranchProxy:
    """One branch, read at its director's entry each time it is used."""

    def __init__(self, director: Any = None, name: Any = "") -> None:
        self.fDirector = _held(director)
        self.fBranchName = str(name)

    def _value(self) -> Any:
        return self.fDirector._value(self.fBranchName)

    def GetBranchName(self) -> str:
        return self.fBranchName

    def Print(self) -> None:
        print(f"fBranchName {self.fBranchName}")

    def __repr__(self) -> str:
        return f"<{type(self).__name__} of {self.fBranchName!r}>"


class _ImpProxy(_BranchProxy):
    """A branch of one number: ``TImpProxy<T>``, which converts to its ``T``."""

    #: What the number is converted to when it is read: a float, an int or a bool.
    _convert: Callable[[Any], Any] = float

    def _value(self) -> Any:
        return type(self)._convert(super()._value())

    def __float__(self) -> float:
        return float(self._value())

    def __int__(self) -> int:
        return int(self._value())

    def __index__(self) -> int:
        return int(self._value())

    def __bool__(self) -> bool:
        return bool(self._value())

    def __round__(self, digits: int | None = None) -> Any:
        return round(self._value(), digits)

    __hash__ = None  # type: ignore[assignment]  # it compares equal to numbers, as a number


def _forward(function: Callable[..., Any]) -> Callable[..., Any]:
    return lambda self, *others: function(self._value(), *(_plain(other) for other in others))


def _backward(function: Callable[..., Any]) -> Callable[[Any, Any], Any]:
    return lambda self, other: function(_plain(other), self._value())


def _plain(value: Any) -> Any:
    """A proxy as its number, so that two proxies combine as two numbers."""
    return value._value() if isinstance(value, _ImpProxy) else value


#: The binary operators a number takes part in from either side.
_BINARY: dict[str, Callable[..., Any]] = {
    "add": operator.add, "sub": operator.sub, "mul": operator.mul,
    "truediv": operator.truediv, "floordiv": operator.floordiv, "mod": operator.mod,
    "pow": operator.pow, "and": operator.and_, "or": operator.or_, "xor": operator.xor,
    "lshift": operator.lshift, "rshift": operator.rshift,
}  # fmt: skip
#: The comparisons and the operators of one operand.
_ONE_SIDED: dict[str, Callable[..., Any]] = {
    "lt": operator.lt, "le": operator.le, "gt": operator.gt, "ge": operator.ge,
    "eq": operator.eq, "ne": operator.ne, "neg": operator.neg, "pos": operator.pos,
    "abs": operator.abs, "invert": operator.invert,
}  # fmt: skip
for _name, _function in _BINARY.items():
    setattr(_ImpProxy, f"__{_name}__", _forward(_function))
    setattr(_ImpProxy, f"__r{_name}__", _backward(_function))
for _name, _function in _ONE_SIDED.items():
    setattr(_ImpProxy, f"__{_name}__", _forward(_function))


def _imp(name: str, convert: Callable[[Any], Any]) -> type:
    """``TImpProxy<T>`` under ROOT's name for it: ``TFloatProxy`` is ``TImpProxy<Float_t>``."""
    return type(name, (_ImpProxy,), {"_convert": staticmethod(convert), "__module__": __name__})


TDoubleProxy = _imp("TDoubleProxy", float)
TDouble32Proxy = _imp("TDouble32Proxy", float)
TFloatProxy = _imp("TFloatProxy", float)
TFloat16Proxy = _imp("TFloat16Proxy", float)
TUIntProxy = _imp("TUIntProxy", int)
TULongProxy = _imp("TULongProxy", int)
TULong64Proxy = _imp("TULong64Proxy", int)
TUShortProxy = _imp("TUShortProxy", int)
TUCharProxy = _imp("TUCharProxy", int)
TIntProxy = _imp("TIntProxy", int)
TLongProxy = _imp("TLongProxy", int)
TLong64Proxy = _imp("TLong64Proxy", int)
TShortProxy = _imp("TShortProxy", int)
TCharProxy = _imp("TCharProxy", int)
TBoolProxy = _imp("TBoolProxy", bool)


class TArrayType:
    """``TArrayType<T, d>``: the element of an array proxy - only ever a template argument."""

    def __class_getitem__(cls, arguments: Any) -> Any:
        return cls


class TMultiArrayType(TArrayType):
    """``TMultiArrayType<T, d>``: an array of arrays, as a template argument."""


class TArrayProxy(_BranchProxy):
    """A branch of an array of numbers: ``TArrayProxy<TArrayType<T> >`` and its kin.

    ``px[i]`` and ``At(i)`` are the ``i``-th element of the entry being read - a
    row, for an array of more than one dimension - and ``GetEntries()`` how many
    the entry holds.
    """

    def __class_getitem__(cls, arguments: Any) -> Any:
        return cls

    def _array(self) -> np.ndarray[Any, Any]:
        held = np.asarray(self._value())
        rows = self.fDirector._rows(self.fBranchName)
        return held.reshape(-1, *rows) if rows else held

    def At(self, index: int) -> Any:
        return self._array()[int(index)]

    def __getitem__(self, index: int) -> Any:
        return self.At(index)

    def GetEntries(self) -> int:
        return len(self._array())

    def __len__(self) -> int:
        return self.GetEntries()

    def __iter__(self) -> Iterator[Any]:
        values: Iterable[Any] = self._array()
        return iter(values)


TArrayDoubleProxy = type("TArrayDoubleProxy", (TArrayProxy,), {"__module__": __name__})
TArrayDouble32Proxy = type("TArrayDouble32Proxy", (TArrayProxy,), {"__module__": __name__})
TArrayFloatProxy = type("TArrayFloatProxy", (TArrayProxy,), {"__module__": __name__})
TArrayFloat16Proxy = type("TArrayFloat16Proxy", (TArrayProxy,), {"__module__": __name__})
TArrayUIntProxy = type("TArrayUIntProxy", (TArrayProxy,), {"__module__": __name__})
TArrayULongProxy = type("TArrayULongProxy", (TArrayProxy,), {"__module__": __name__})
TArrayULong64Proxy = type("TArrayULong64Proxy", (TArrayProxy,), {"__module__": __name__})
TArrayUShortProxy = type("TArrayUShortProxy", (TArrayProxy,), {"__module__": __name__})
TArrayUCharProxy = type("TArrayUCharProxy", (TArrayProxy,), {"__module__": __name__})
TArrayIntProxy = type("TArrayIntProxy", (TArrayProxy,), {"__module__": __name__})
TArrayLongProxy = type("TArrayLongProxy", (TArrayProxy,), {"__module__": __name__})
TArrayLong64Proxy = type("TArrayLong64Proxy", (TArrayProxy,), {"__module__": __name__})
TArrayShortProxy = type("TArrayShortProxy", (TArrayProxy,), {"__module__": __name__})
TArrayBoolProxy = type("TArrayBoolProxy", (TArrayProxy,), {"__module__": __name__})


class TArrayCharProxy(_BranchProxy):
    """A branch of text - a ``char[]`` leaf: the string, or ``At(i)`` its ``i``-th byte."""

    def _text(self) -> str:
        value = self._value()
        return value.decode("latin-1") if isinstance(value, bytes) else str(value)

    def At(self, index: int) -> int:
        text = self._text()
        return ord(text[int(index)]) if int(index) < len(text) else 0

    def __getitem__(self, index: int) -> int:
        return self.At(index)

    def __str__(self) -> str:
        return self._text()

    def c_str(self) -> str:
        return self._text()
