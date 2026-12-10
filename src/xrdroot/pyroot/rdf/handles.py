"""``ROOT::RDF::RResultHandle``: a booked result held without saying what type it is.

A ``std::vector<RResultHandle>`` holds results of any type - a histogram beside a count -
which is what ``RunGraphs`` is given. The handle asks nothing of its result until it is
asked for the value, and then asks as ROOT's does: by the type the program names, which
has to be the result's own.
"""

from __future__ import annotations

from typing import Any

from ...rdf.variations import NOMINAL
from .frame import OfResults, RResultPtr
from .vary import RResultMap

__all__ = ["RResultHandle"]

#: ROOT's ``std::runtime_error`` for the contents of a handle made of nothing.
NULL = "Trying to access the contents of a null RResultHandle."

#: ROOT's ``std::runtime_error`` for a value asked for as a type the result is not of.
OTHER_TYPE = "Got the type {} but the RResultHandle refers to a result of type {}."

#: How ROOT 6.40.04 names a C++ type in that message, where it is not as the program
#: spelt it: ``TypeID2TypeName`` gives the 64-bit integers ROOT's typedefs, and a typedef
#: is the type it names. ``long`` is not ``long long`` to C++, and so not here either.
NAMED_AS = {
    "long long": "Long64_t",
    "unsigned long long": "ULong64_t",
    "size_t": "unsigned long",
    "unsigned": "unsigned int",
    "Float_t": "float",
    "Double_t": "double",
    "Int_t": "int",
    "UInt_t": "unsigned int",
}

#: The C++ type of an action's result where ROOT fixes it, whatever the column's is.
FIXED = {"Count": "ULong64_t", "Mean": "double", "StdDev": "double", "Histo1D": "TH1D"}

#: The actions whose result is of the type their template names - ``Sum<float>`` is a
#: ``float`` - and a ``double`` when they name none and ROOT reads the column's type itself.
NAMED = frozenset({"Sum", "Min", "Max"})


def _spelt(name: str) -> str:
    """A C++ type's name as ROOT's message gives it."""
    plain = " ".join(name.split()).removeprefix("::")
    return NAMED_AS.get(plain, plain)


class _Typed:
    """``handle.GetValue<T>`` or ``GetPtr<T>``: the method, and the ``T`` a macro names."""

    def __init__(self, handle: RResultHandle, asked: str | None = None) -> None:
        self.handle, self.asked = handle, asked

    def __getitem__(self, kind: Any) -> _Typed:
        """``GetValue['double']``. A type given as anything but its C++ name - PyROOT takes
        Python's ``float`` too - is not checked: what C++ type it stands for is cppyy's to say."""
        return _Typed(self.handle, kind if isinstance(kind, str) else None)

    def __call__(self) -> Any:
        return self.handle._contents(self.asked)


class RResultHandle(OfResults):
    """``RResultHandle``: a result, whatever its type, and nothing of a frame's own.

    It is made of an ``RResultPtr`` or of an ``RResultMap`` - whose nominal result it then
    is - or of nothing, which is ROOT's null handle, and making one runs no loop.
    ``GetValue<T>()`` and ``GetPtr<T>()`` run it, once for everything booked with the
    result, and refuse a ``T`` that is not the result's type where the booking says what
    that is. Two handles are equal when they are of one result; a pointer or a result map
    compared with a handle is first made a handle, as C++'s converting constructor makes
    it, so neither comparison runs a loop.
    """

    def __init__(self, result: Any = None) -> None:
        #: The variations the handle was made with, which a handle of the nominal result
        #: alone has none of: ROOT compares them too.
        self._varied: Any = None
        if isinstance(result, RResultHandle):
            result, self._varied = result._pointer, result._varied
        elif isinstance(result, RResultMap):
            result, self._varied = result._pointers[NOMINAL], result._inner
        self._pointer: RResultPtr | None = result if result else None

    def __deepcopy__(self, memo: dict[int, Any]) -> RResultHandle:
        """A copy is of the same result: a ``std::vector<RResultHandle>`` holds its elements
        by value, and each is still the handle of what was booked."""
        return self

    @property
    def _xrd(self) -> Any:
        """The frame's own result, which is what ``RunGraphs`` runs the loop of."""
        return self._held()._inner

    def _held(self) -> RResultPtr:
        if self._pointer is None:
            raise RuntimeError(NULL)
        return self._pointer

    def _type(self) -> str | None:
        """The C++ type of the result, where the booking fixes or names it."""
        pointer = self._held()
        kind = str(getattr(getattr(pointer._inner, "_action", None), "kind", ""))
        if kind in NAMED:
            return pointer._kinds[0] if pointer._kinds else "double"
        return FIXED.get(kind)

    def _contents(self, asked: str | None) -> Any:
        known = self._type()
        if asked is not None and known is not None and _spelt(asked) != _spelt(known):
            raise RuntimeError(OTHER_TYPE.format(_spelt(asked), _spelt(known)))
        return self._held().GetValue()

    @property
    def GetValue(self) -> _Typed:
        return _Typed(self)

    @property
    def GetPtr(self) -> _Typed:
        return _Typed(self)

    def IsReady(self) -> bool:
        """Has the loop run? A null handle's never has, and ROOT says so without an error."""
        return self._pointer is not None and self._pointer.IsReady()

    def __bool__(self) -> bool:
        return self._pointer is not None

    def __eq__(self, other: object) -> bool:
        if isinstance(other, (RResultPtr, RResultMap)):
            other = RResultHandle(other)
        if not isinstance(other, RResultHandle):
            return NotImplemented
        return self._pointer == other._pointer and self._varied is other._varied

    def __hash__(self) -> int:
        return hash((id(getattr(self._pointer, "_inner", None)), id(self._varied)))

    def __repr__(self) -> str:
        if self._pointer is None:
            return "<RResultHandle null>"
        return f"<RResultHandle of {self._pointer!r}>"
