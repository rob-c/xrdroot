"""``TVectorD`` and ``TArrayD``: a vector of doubles with its own bounds, and a plain array.

A ``TVectorD`` counts from its lower bound - 0 unless it is made with
``TVectorD(lwb, upb)`` - so ``v[i]``, ``v(i)`` and ``GetUpb`` are all by
that count; its values are a NumPy array, and it is one wherever NumPy
wants one, so ``TGraph(x, y)`` takes two of them. A ``TArrayD`` is ROOT's
array of doubles, read with ``At`` and ``GetAt`` or by index.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import numpy as np

from ..errors import UnsupportedFeatureError
from ..stdio import unflushed_call
from .core.objects import TObject
from .core.wrapping import register_members
from .products import multiplied

__all__ = [
    "TArray",
    "TArrayD", "TArrayF", "TArrayI", "TArrayL", "TArrayL64", "TArrayS", "TArrayC",
    "TARRAYS", "TVectorD", "TVectorF", "TVectorT", "array_from",
]


def _drand(seed: float) -> tuple[float, float]:
    """``Drand(seed)``: ROOT's Park-Miller draw and the seed after it."""
    a = 16807.0
    b15 = 32768.0
    b16 = 65536.0
    p = 2147483647.0
    xhi = float(int(seed / b16))
    xalo = (seed - xhi * b16) * a
    leftlo = float(int(xalo / b16))
    fhi = xhi * a + leftlo
    k = float(int(fhi / b15))
    fresh = (((xalo - leftlo * b16) - p) + (fhi - k * b15) * b16) + k
    fresh += p * (fresh < 0.0)
    return fresh * 4.656612875e-10, fresh


def _drawn(count: int, dtype: Any, alpha: float, beta: float, seed: Any) -> np.ndarray[Any, Any]:
    """``Randomize``'s ``count`` elements in ROOT's storage order, and the new seed."""
    from .core.refs import load, store

    element = dtype.type
    alpha = element(alpha)
    beta = element(beta)
    with np.errstate(divide="ignore", invalid="ignore"):
        scale = element(beta - alpha)
        shift = element(alpha / scale)
    current = float(load(seed))
    values = []
    for _ in range(int(count)):
        value, current = _drand(current)
        values.append(element(float(scale) * (value + float(shift))))
    store(seed, current)
    return np.asarray(values, dtype=dtype)


def _values(args: tuple[Any, ...]) -> tuple[int, np.ndarray[Any, Any]]:
    """A vector's lower bound and values from ``TVectorD``'s constructors' arguments."""
    if not args:
        return 0, np.zeros(0)
    first = args[0]
    if isinstance(first, TVectorD):
        return first._lwb, first._v.copy()
    if np.ndim(first) > 0:
        return 0, np.array(first, dtype=np.float64)
    if len(args) == 1:
        return 0, np.zeros(int(first))
    if np.ndim(args[1]) > 0:  # TVectorD(n, values)
        return 0, np.array(np.asarray(args[1], dtype=np.float64)[:int(first)])
    lwb, upb = int(first), int(args[1])  # TVectorD(lwb, upb[, values])
    given = np.asarray(args[2], dtype=np.float64)[:upb - lwb + 1] if len(args) > 2 else None
    return lwb, np.zeros(upb - lwb + 1) if given is None else np.array(given)


class TVectorD(TObject):
    """``TVectorD``: doubles counted from a lower bound."""

    #: ROOT keeps a ``TVectorD`` as a ``TVectorT<double>`` - the typedef is not a class.
    classname = "TVectorT<double>"

    def ClassName(self) -> str:
        """``ClassName``: the class ROOT actually writes a ``TVectorD`` as."""
        return self.classname

    @property
    def members(self) -> dict[str, Any]:
        """The members ROOT writes: the row count, its lower bound, and the elements."""
        return {
            "fNrows": len(self._v),
            "fRowLwb": self._lwb,
            "fElements": [float(value) for value in self._v],
        }

    def __init__(self, *args: Any) -> None:
        super().__init__()
        self._lwb, self._v = _values(args)

    def GetNoElements(self) -> int:
        return len(self._v)

    GetNrows = GetNoElements

    def GetLwb(self) -> int:
        return self._lwb

    def GetUpb(self) -> int:
        return self._lwb + len(self._v) - 1

    def GetMatrixArray(self) -> np.ndarray[Any, Any]:
        return self._v

    def __len__(self) -> int:
        return len(self._v)

    def _at(self, i: int) -> int:
        """Where element ``i`` is kept: an ``IndexError`` outside ``GetLwb()..GetUpb()``, as
        PyROOT checks - NumPy would read a negative index from the end."""
        at = int(i) - self._lwb
        if not 0 <= at < len(self._v):
            raise IndexError(f"{i} is outside this TVectorD of {self._lwb}..{self.GetUpb()}")
        return at

    def __getitem__(self, i: int) -> float:
        return float(self._v[self._at(i)])

    def __setitem__(self, i: int, value: float) -> None:
        self._v[self._at(i)] = float(value)

    __call__ = __getitem__

    def __setcall__(self, i: int, value: float) -> None:
        """``v(i) = value``."""
        self[i] = value

    def __iter__(self) -> Any:
        return iter(self._v.tolist())

    def __array__(self, dtype: Any = None, copy: Any = None) -> np.ndarray[Any, Any]:
        """The values, as NumPy asks for them: a copy when it asks for one."""
        made = np.asarray(self._v, dtype=dtype)
        return made.copy() if copy else made

    def Sum(self) -> float:
        return float(self._v.sum())

    def Use(self, *args: Any) -> TVectorD:
        """``Use(n, data)`` or ``Use(lwb, upb, data)``: the vector made of ``data`` itself, which
        it reads and writes, not a copy of it."""
        data = np.asarray(args[-1])
        lwb, size = (0, int(args[0])) if len(args) == 2 else (int(args[0]), int(args[1]) - int(
            args[0]) + 1)  # fmt: skip
        self._lwb, self._v = lwb, data[:size]
        return self

    def _assign(self, value: Any) -> None:
        """``v = other``: the other's elements copied in; ``v = 0.`` every element set."""
        if np.ndim(value):
            self._v = np.array(np.asarray(value), dtype=np.float64)
        else:
            self._v[:] = float(value)

    def ResizeTo(self, n: Any) -> TVectorD:
        grown = np.zeros(int(n))
        kept = min(int(n), len(self._v))
        grown[:kept] = self._v[:kept]
        self._v = grown
        return self

    def Randomize(self, alpha: float, beta: float, seed: Any) -> None:
        """``Randomize(alpha, beta, seed)``: ROOT's ``Drand`` draws in storage order."""
        self._v = _drawn(len(self._v), np.dtype(np.float64), alpha, beta, seed)

    def Zero(self) -> TVectorD:
        self._v[:] = 0.0
        return self

    def Abs(self) -> TVectorD:
        self._v = np.abs(self._v)
        return self

    def Sqr(self) -> TVectorD:
        """``Sqr``: every element replaced by its square."""
        self._v = np.square(self._v)
        return self

    def Sqrt(self) -> TVectorD:
        """``Sqrt``: every element replaced by its square root."""
        self._v = np.sqrt(self._v)
        return self

    def Max(self) -> float:
        return float(self._v.max())

    def Min(self) -> float:
        return float(self._v.min())

    def Norm1(self) -> float:
        return float(np.abs(self._v).sum())

    def Apply(self, action: Any) -> TVectorD:
        """``Apply(f)``: ``f.Operation`` run on every element, giving itself back."""
        from .linalg.actions import applied_to_vector

        applied_to_vector(self._v, action, self._lwb)
        return self

    def NormInf(self) -> float:
        return float(np.abs(self._v).max())

    def __imul__(self, other: Any) -> TVectorD:
        """``v *= a`` scales; ``v *= M`` is ``v = M v``, as ROOT's ``operator*=`` of a matrix."""
        self._v = self._v * float(other) if np.ndim(other) == 0 else multiplied(other, self._v)
        return self

    def __mul__(self, other: Any) -> Any:
        """``v * a`` scaled; ``v1 * v2`` their dot product, as ROOT's ``operator*``."""
        if np.ndim(other) == 0:
            return TVectorD(self._v * float(other))
        return float(multiplied(self._v, other))

    def __rmul__(self, other: Any) -> TVectorD:
        return TVectorD(float(other) * self._v)

    def __add__(self, other: Any) -> TVectorD:
        return TVectorD(self._v + np.asarray(other))

    def __sub__(self, other: Any) -> TVectorD:
        return TVectorD(self._v - np.asarray(other))

    def __neg__(self) -> TVectorD:
        return TVectorD(-self._v)

    def Norm2Sqr(self) -> float:
        return float(multiplied(self._v, self._v))

    @unflushed_call
    def Print(self, option: str = "") -> None:
        """``TVectorT::Print``: a one-column sheet, every value by ``%g``."""
        print(f"\nVector ({len(self._v)}) {option} is as follows\n\n     |        1  |")
        print("------------------")
        for i, value in enumerate(self._v.tolist()):
            print(f"{i + self._lwb:4d} |{value:g} ")
        print()


class TArray(TObject):
    """``TArray``: a fixed number of values of one type, read and written by index."""

    #: The values' type, as NumPy names it.
    DTYPE = np.dtype(np.float64)

    #: The C++ name of the array a subclass is, which ROOT asks of every object it writes.
    #: Spelled on the class because ``TObject.ClassName`` reaches for a dictionary some of
    #: these do not have.
    def ClassName(self) -> str:
        """This array's ROOT class name: ``TArrayD`` for an array of doubles."""
        return type(self).__name__

    def __init__(self, n: Any = None, values: Any = None) -> None:
        """``TArrayD(n)``, ``TArrayD(sequence)`` - ROOT's ``TArrayD(Int_t n)`` takes a size and
        PyROOT also takes the run of values - or ``TArrayD(values=...)``, where the count is
        the number of values given."""
        super().__init__()
        if n is None:
            size, source = (0, None) if values is None else (len(np.atleast_1d(values)), values)
        else:
            size = len(n) if np.ndim(n) > 0 else int(n)
            source = n if np.ndim(n) > 0 else values
        self._v = (np.zeros(size, dtype=self.DTYPE) if source is None else
                   np.array(np.asarray(source)[:size], dtype=self.DTYPE))  # fmt: skip

    def At(self, i: Any) -> Any:
        return self._v[int(i)].item()

    GetAt = At

    def _at(self, i: Any) -> int:
        """Where element ``i`` is: an ``IndexError`` past either end, as PyROOT checks -
        NumPy would read a negative index from the end."""
        if not 0 <= int(i) < len(self._v):
            raise IndexError(f"{i} is outside this {type(self).__name__} of {len(self._v)}")
        return int(i)

    def __getitem__(self, i: Any) -> Any:
        return self._v[self._at(i)].item()

    def __setitem__(self, i: Any, value: Any) -> None:
        self._v[self._at(i)] = value

    def SetAt(self, value: Any, i: Any) -> None:
        self._v[int(i)] = value

    AddAt = SetAt

    def Set(self, n: Any, values: Any = None) -> None:
        """``Set(n[, values])``: ``n`` values - those given, or the old ones kept and zeros."""
        if values is not None:
            self._v = np.array(np.asarray(values)[:int(n)], dtype=self.DTYPE)
            return
        grown = np.zeros(int(n), dtype=self.DTYPE)
        kept = min(int(n), len(self._v))
        grown[:kept] = self._v[:kept]
        self._v = grown

    def Adopt(self, n: Any, values: Any = None) -> None:
        """``Adopt(n, values)``: take over ``n`` values of the caller's, which here is the same
        as ``Set`` - the numbers are copied into this array rather than pointed at, since a
        NumPy array owns its own memory and the caller's cannot be taken away from it."""
        self.Set(n, values)

    def Reset(self, value: Any = 0) -> None:
        self._v[:] = value

    def GetSum(self) -> float:
        return float(self._v.sum())

    def GetSize(self) -> int:
        return len(self._v)

    def size(self) -> int:
        """``size()``: how many it holds, as ``GetSize`` says."""
        return self.GetSize()

    def __len__(self) -> int:
        return len(self._v)

    def __iter__(self) -> Iterator[Any]:
        values: list[Any] = self._v.tolist()
        return iter(values)

    def GetArray(self) -> np.ndarray[Any, Any] | None:
        """``GetArray()``: the values, or ``None`` for an array holding none.

        ROOT's ``fArray`` is a pointer it allocates only when there is something to point at,
        so an array of no values answers NULL - and a macro testing ``a->GetArray() == NULL``
        for an empty one reads that as ``None``, where an empty NumPy array would answer a
        comparison of no elements rather than a plain yes.
        """
        return self._v if len(self._v) else None

    @property
    def fArray(self) -> np.ndarray[Any, Any]:
        """``fArray``: ROOT's public pointer to the first value, which is the values here.

        It is ROOT's own data member, so code that writes ``arr->fArray[i]`` - the
        ``bigevent`` tests do - reaches the same numbers as ``GetArray()`` does.
        """
        return self._v

    def __array__(self, dtype: Any = None, copy: Any = None) -> np.ndarray[Any, Any]:
        """The values, as NumPy asks for them: a copy when it asks for one."""
        made = np.asarray(self._v, dtype=dtype)
        return made.copy() if copy else made


class TArrayD(TArray):
    """``TArrayD``: an array of doubles."""


class TArrayF(TArray):
    """``TArrayF``: an array of floats."""

    DTYPE = np.dtype(np.float32)


class TArrayI(TArray):
    """``TArrayI``: an array of ints."""

    DTYPE = np.dtype(np.int32)


class TArrayL(TArray):
    """``TArrayL``: an array of longs."""

    DTYPE = np.dtype(np.int64)


class TArrayL64(TArray):
    """``TArrayL64``: an array of 64-bit longs, the same width as ``TArrayL`` here and a class
    of its own in ROOT because on a 32-bit build a ``long`` is 32 bits and a ``Long64_t`` is
    not."""

    DTYPE = np.dtype(np.int64)


class TArrayS(TArray):
    """``TArrayS``: an array of shorts."""

    DTYPE = np.dtype(np.int16)


class TArrayC(TArray):
    """``TArrayC``: an array of chars, as small numbers."""

    DTYPE = np.dtype(np.int8)


#: ROOT's array classes by the name a branch's class says, which is what a branch of a
#: ``TArray`` holds and what a reader declared for one is made into.
TARRAYS: dict[str, type[TArray]] = {
    "TArrayC": TArrayC,
    "TArrayS": TArrayS,
    "TArrayI": TArrayI,
    "TArrayL": TArrayL,
    "TArrayL64": TArrayL64,
    "TArrayF": TArrayF,
    "TArrayD": TArrayD,
}


def array_from(classname: str, values: Any) -> TArray | None:
    """The array a record of ``classname`` read is, or ``None`` for anything else.

    ``TArray``'s ``Streamer`` writes its ``fN`` and then its ``fArray`` and nothing else, so a
    record of one reads as the run of numbers it holds rather than as members - which leaves
    the class name the file gives as the only thing that says which array it is, and with it
    the width of the numbers, a ``TArrayF``'s floats being narrower than a ``TArrayD``'s.
    """
    array = TARRAYS.get(classname)
    if array is None or isinstance(values, (dict, str, bytes)) or values is None:
        return None
    return array(np.asarray(values).ravel())


class _TVectorT:
    """``TVectorT``: the template, whose ``double`` - Python's ``float`` to cppyy - is
    ``TVectorD``, by ``[...]`` or by ``(...)``."""

    def __getitem__(self, kind: Any) -> type[TVectorD]:
        if kind is float or str(kind) in ("double", "Double_t"):
            return TVectorD
        raise UnsupportedFeatureError(
            f"TVectorT<{kind}> is not here; TVectorT of double, TVectorD, is - Python's "
            f"float is a double to PyROOT, so TVectorT[float] is TVectorD too"
        )

    __call__ = __getitem__

    def __repr__(self) -> str:
        return "<template TVectorT>"


#: ``TVectorT``.
#: ``TVectorF``: single-precision ROOT vector, backed by :class:`TVectorD`.
TVectorF = TVectorD

TVectorT = _TVectorT()


def _vector_from(members: Any) -> TVectorD:
    """A ``TVectorD`` from the members a record of one has, counted from its lower bound."""
    low, values = int(members["fRowLwb"]), np.asarray(members["fElements"])
    return TVectorD(low, low + len(values) - 1, values)


register_members(TVectorD.classname, _vector_from)
