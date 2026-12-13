"""The rest of ROOT's Matrix library: the base class, the views, the sparse matrices, the
eigen-solvers and the two decompositions that were not written yet.

``TMatrixTBase`` is what every dense matrix already is, with the names ROOT's base class
adds - ``Norm1``, ``Apply``, ``UnitMatrix`` and kin - answered on the same NumPy array.
``TMatrixTSparse`` keeps only the entries that are not zero, in the ``(row, column)`` map
ROOT's ``SetSparseIndex`` fills, and hands out rows and diagonals as views of it.
``TMatrixDEigen`` and ``TMatrixDSymEigen`` are LAPACK's ``eig`` and ``eigh``, whose order
and normalisation ROOT's are; ``TDecompBase`` and ``TDecompSparse`` are the two
decompositions ROOT's Matrix library declares beside the ones in ``decompositions``.

The template names - ``TMatrixTBase<double>``, ``TMatrixTRow<float>``, ``THaarMatrixT<double>`` -
are the same classes here: the scalar changes which numbers are stored, not which names are
answered, and the ``Float_t`` forms are the ``F`` classes.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..core.objects import TObject
from ..products import multiplied
from ..vectors import TVectorD
from .decompositions import _Decomp
from .matrices import (
    THaarMatrixD,
    THilbertMatrixD,
    THilbertMatrixDSym,
    TMatrixD,
    TMatrixT,
    TMatrixTLazy,  # fmt: skip
    TMatrixTSymLazy,
    hand_back,
    values_of,
)

__all__ = [
    "TMatrixTBase",
    "TMatrixTFlat",
    "TMatrixTFlat_const",
    "TMatrixTSub",
    "TMatrixTSub_const",
    "TMatrixTSparse",
    "TMatrixTSparseRow",
    "TMatrixTSparseRow_const",
    "TMatrixTSparseDiag",
    "TMatrixTSparseDiag_const",
    "TMatrixDEigen",
    "TMatrixDSymEigen",
    "TDecompBase",
    "TDecompSparse",
    "THaarMatrixT",
    "THilbertMatrixT",
    "THilbertMatrixTSym",
]


def _templated(*classes: Any) -> None:
    """Give each class the scalar subscript ROOT's template names it by."""

    def of(cls: Any, scalar: Any) -> Any:
        return cls

    for cls in classes:
        cls.__class_getitem__ = classmethod(of)


class TMatrixTBase(TMatrixT):
    """``TMatrixTBase<T>``: the base every dense matrix shares, with its own names for the work."""

    CPP = "TMatrixTBase<double>"

    def Determinant(self, d1: Any = None, d2: Any = None) -> float:
        """``Determinant()``: the determinant of a square matrix."""
        return float(np.linalg.det(self.values))

    def Abs(self) -> Any:
        """``Abs()``: every element replaced by its magnitude."""
        self.values = np.abs(self.values)
        return self

    def Sqr(self) -> Any:
        """``Sqr()``: every element replaced by its square."""
        self.values = np.square(self.values)
        return self

    def Sqrt(self) -> Any:
        """``Sqrt()``: every element replaced by its square root."""
        self.values = np.sqrt(self.values)
        return self

    def Apply(self, function: Any) -> Any:
        """``Apply(f)``: every element replaced by ``f`` of it, as ``TElements``/``TElem`` do."""
        rows = [[function(float(value)) for value in row] for row in self.values]
        self.values = np.array(rows, dtype=float)
        return self

    def ColNorm(self) -> float:
        """``ColNorm()``: the largest absolute column sum, ROOT's ``Norm1``."""
        return float(np.abs(self.values).sum(axis=0).max()) if self.values.size else 0.0

    def RowNorm(self) -> float:
        """``RowNorm()``: the largest absolute row sum, ROOT's ``NormInf``."""
        return float(np.abs(self.values).sum(axis=1).max()) if self.values.size else 0.0

    def Norm1(self) -> float:
        return self.ColNorm()

    def NormInf(self) -> float:
        return self.RowNorm()

    def E2Norm(self) -> float:
        """``E2Norm()``: the sum of the squared elements."""
        return TMatrixT.E2Norm(self)

    def NonZeros(self) -> int:
        """``NonZeros()``: how many elements are not exactly zero."""
        return int(np.count_nonzero(self.values))

    def Sum(self) -> float:
        """``Sum()``: the sum of every element."""
        return float(self.values.sum())

    def Max(self) -> float:
        """``Max()``: the largest element."""
        return float(self.values.max()) if self.values.size else 0.0

    def Min(self) -> float:
        """``Min()``: the smallest element."""
        return float(self.values.min()) if self.values.size else 0.0

    def UnitMatrix(self) -> Any:
        """``UnitMatrix()``: the identity, in place."""
        self.values = np.eye(*self.values.shape)
        return self

    def Zero(self) -> Any:
        """``Zero()``: every element set to zero, in place."""
        self.values = np.zeros_like(self.values)
        return self

    def Randomize(self, density: Any = None, min: float = 0.0, max: float = 1.0) -> Any:
        """``Randomize()``: every element drawn from ``[min, max)`` with ROOT's generator."""
        from ...random import gRandom

        self.values = np.array([[gRandom.uniform(min, max) for _ in row] for row in self.values])
        return self

    def GetNoElements(self) -> int:
        """``GetNoElements()``: rows times columns."""
        return int(self.values.size)

    def GetRowUpb(self) -> int:
        return int(self.rowlwb + self.values.shape[0] - 1)

    def GetColUpb(self) -> int:
        return int(self.collwb + self.values.shape[1] - 1)

    def GetMatrixArray(self) -> Any:
        """``GetMatrixArray()``: the elements, row by row, as the array ROOT hands out."""
        return self.values.ravel()

    def GetMatrix2Array(self, dest: Any = None) -> Any:
        """``GetMatrix2Array(dest)``: the same numbers copied into ``dest``."""
        flat = self.values.ravel()
        if dest is not None:
            for index, value in enumerate(flat):
                dest[index] = value
        return flat

    def SetMatrixArray(self, values: Any) -> Any:
        """``SetMatrixArray(a)``: the elements read row by row from ``a``."""
        self.values = np.array(list(values), dtype=self.values.dtype).reshape(self.values.shape)
        return self

    def GetSub(self, row_lwb: int, row_upb: int, col_lwb: int, col_upb: int,
               sub: Any = None) -> Any:  # fmt: skip
        """``GetSub(...)``: the window of the matrix, as a matrix of its own."""
        window = self.values[row_lwb - self.rowlwb: row_upb - self.rowlwb + 1,
                             col_lwb - self.collwb: col_upb - self.collwb + 1]  # fmt: skip
        made = type(self)(window)
        if sub is not None:
            sub.values = window.copy()
        return made

    def SetSub(self, row: int, col: int, sub: Any) -> Any:
        """``SetSub(i, j, m)``: write ``m`` into the matrix at ``(i, j)``."""
        window = values_of(sub)
        rows, cols = window.shape
        self.values[row - self.rowlwb: row - self.rowlwb + rows,
                    col - self.collwb: col - self.collwb + cols] = window  # fmt: skip
        return self

    def ResizeTo(self, nrows: Any, ncols: Any = None) -> Any:
        """``ResizeTo(rows, cols)``: the shape changed, the numbers already there kept."""
        rows, cols = int(nrows), int(nrows if ncols is None else ncols)
        made = np.zeros((rows, cols), dtype=self.values.dtype)
        shared = (min(rows, self.values.shape[0]), min(cols, self.values.shape[1]))
        made[: shared[0], : shared[1]] = self.values[: shared[0], : shared[1]]
        self.values = made
        return self

    def IsSymmetric(self) -> bool:
        """``IsSymmetric()``: whether the matrix equals its transpose."""
        return bool(self.values.shape[0] == self.values.shape[1]
                    and np.array_equal(self.values, self.values.T))

    def MakeValid(self) -> Any:
        return self

    def IsValid(self) -> bool:
        return True

    def Invalidate(self) -> Any:
        return self

    def IsOwner(self) -> bool:
        return True

    def Shift(self, row: Any, col: Any) -> Any:
        """``Shift(i, j)``: the elements moved by whole rows and columns."""
        self.values = np.roll(np.roll(self.values, row, axis=0), col, axis=1)
        return self


class TMatrixTFlat(TObject):
    """``TMatrixTFlat``: a matrix's elements as one run, read and written in the matrix."""

    def __init__(self, matrix: TMatrixT) -> None:
        super().__init__()
        self._matrix = matrix

    def GetMatrix(self) -> TMatrixT:
        return self._matrix

    def GetPtr(self) -> Any:
        return self._matrix.values.ravel()

    def __len__(self) -> int:
        return int(self._matrix.values.size)

    def __call__(self, index: int) -> float:
        return float(self._matrix.values.ravel()[index])

    __getitem__ = __call__

    def __setitem__(self, index: int, value: Any) -> None:
        self._matrix.values.ravel()[index] = value

    def _assign(self, value: Any) -> Any:
        self._matrix.values = np.array(list(value), dtype=self._matrix.values.dtype).reshape(
            self._matrix.values.shape)
        return self

    def __imul__(self, factor: Any) -> Any:
        self._matrix.values *= values_of(factor) if np.ndim(factor) else factor
        return self

    def __iadd__(self, other: Any) -> Any:
        self._matrix.values += values_of(other) if np.ndim(other) else other
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class TMatrixTFlat_const(TMatrixTFlat):
    """``TMatrixTFlat_const``: the same run, to read."""

    def __setitem__(self, index: int, value: Any) -> None:
        """A constant view cannot be written."""


class TMatrixTSub(TObject):
    """``TMatrixTSub``: a rectangular window of a matrix, read and written in it."""

    def __init__(self, matrix: TMatrixT, row_lwb: int, row_upb: int, col_lwb: int,
                 col_upb: int, row_off: int = 0, col_off: int = 0) -> None:  # fmt: skip
        super().__init__()
        self._matrix, self._row_off, self._col_off = matrix, int(row_off), int(col_off)
        self._rows = int(row_upb) - int(row_lwb) + 1
        self._cols = int(col_upb) - int(col_lwb) + 1

    def GetMatrix(self) -> TMatrixT:
        return self._matrix

    def GetNrows(self) -> int:
        return self._rows

    def GetNcols(self) -> int:
        return self._cols

    def GetRowOff(self) -> int:
        return self._row_off

    def GetColOff(self) -> int:
        return self._col_off

    def _window(self) -> Any:
        return self._matrix.values[self._row_off: self._row_off + self._rows,
                                   self._col_off: self._col_off + self._cols]  # fmt: skip

    def __call__(self, row: int, col: int) -> float:
        return float(self._window()[int(row), int(col)])

    def __getitem__(self, row: int) -> Any:
        """``m[i]``: one row of the window, handed over as a dense matrix's row is."""
        return self._window()[int(row)].tolist()

    def __setitem__(self, cell: tuple[int, int], value: Any) -> None:
        self._window()[int(cell[0]), int(cell[1])] = value

    def _assign(self, other: Any) -> Any:
        self._window()[:] = values_of(other)
        return self

    def __imul__(self, factor: Any) -> Any:
        self._window()[:] = self._window() * (values_of(factor) if np.ndim(factor) else factor)
        return self

    def __iadd__(self, other: Any) -> Any:
        self._window()[:] = self._window() + (values_of(other) if np.ndim(other) else other)
        return self

    def Rank1Update(self, vector: Any, alpha: float = 1.0) -> Any:
        """``Rank1Update(v, alpha)``: ``alpha v v^T`` added to the window, as ROOT's does."""
        column = np.array(list(vector), dtype=float).reshape(-1, 1)
        self._window()[:] = self._window() + float(alpha) * (column @ column.T)
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class TMatrixTSub_const(TMatrixTSub):
    """``TMatrixTSub_const``: the same window, to read."""

    def __setitem__(self, cell: tuple[int, int], value: Any) -> None:
        """A constant window cannot be written."""


def _sparse_entries_from_dense(
    arr: np.ndarray[Any, Any], rowlwb: int = 0, collwb: int = 0
) -> dict[tuple[int, int], float]:
    """Build a ``(row, col) -> value`` dict from non-zero entries of ``arr``."""
    return {
        (int(r) + rowlwb, int(c) + collwb): float(arr[r, c])
        for r, c in zip(*np.nonzero(arr), strict=False)
    }


def _sparse_dense(obj: Any) -> np.ndarray[Any, Any]:
    """Dense 2-D view of either a ``TMatrixTSparse`` or a dense ``TMatrixT``."""
    return obj._dense() if isinstance(obj, TMatrixTSparse) else values_of(obj)


#: Binary sparse-matrix operations: ``op -> (fn(a, b), row_lwb_fn, col_lwb_fn)``.
_SPARSE_OPS: dict[Any, Any] = {
    TMatrixT.kMult: lambda a, b, f, s: (a @ b, f.GetRowLwb(), s.GetColLwb()),
    TMatrixT.kMultTranspose: lambda a, b, f, s: (a @ b.T, f.GetRowLwb(), s.GetRowLwb()),
    TMatrixT.kTransposeMult: lambda a, b, f, s: (a.T @ b, f.GetColLwb(), s.GetColLwb()),
    TMatrixT.kPlus: lambda a, b, f, _s: (a + b, f.GetRowLwb(), f.GetColLwb()),
    TMatrixT.kMinus: lambda a, b, f, _s: (a - b, f.GetRowLwb(), f.GetColLwb()),
}


def _sparse_binary(first: Any, op: Any, second: Any) -> tuple[np.ndarray[Any, Any], int, int]:
    """Compute a binary sparse matrix operation ``(A, op, B)``."""
    handler = _SPARSE_OPS.get(op, _SPARSE_OPS[TMatrixT.kMinus])
    arr, rlwb, clwb = handler(_sparse_dense(first), _sparse_dense(second), first, second)
    return arr, int(rlwb), int(clwb)


class TMatrixTSparse(TObject):
    """``TMatrixTSparse``: only the non-zero entries, in a ``(row, column)`` map."""

    CPP = "TMatrixTSparse<double>"
    kZero, kUnit, kTransposed, kInverted, kAtA = (
        TMatrixT.kZero,
        TMatrixT.kUnit,
        TMatrixT.kTransposed,
        TMatrixT.kInverted,
        TMatrixT.kAtA,
    )
    kMult, kTransposeMult, kMultTranspose, kPlus, kMinus = (
        TMatrixT.kMult,
        TMatrixT.kTransposeMult,
        TMatrixT.kMultTranspose,
        TMatrixT.kPlus,
        TMatrixT.kMinus,
    )

    #: The shape the entries live in, and the entries themselves: ``(row, column) -> value``.
    _rows: int = 0
    _cols: int = 0
    _rowlwb: int = 0
    _collwb: int = 0
    _entries: dict[tuple[int, int], float]

    def __init__(self, rows: Any = 0, cols: Any = None, *rest: Any) -> None:
        super().__init__()
        self._entries = {}
        self._rowlwb = 0
        self._collwb = 0
        if len(rest) == 1 and isinstance(rows, (TMatrixTSparse, TMatrixT)):
            self._init_from_dense(*_sparse_binary(rows, cols, rest[0]))
        elif isinstance(cols, (TMatrixTSparse, TMatrixT)) and not rest:
            self._init_unary(rows, cols)
        elif isinstance(rows, (TMatrixTSparse, TMatrixT)):
            self._init_copy(rows)
        elif len(rest) in (2, 6):
            self._init_bounds(rows, cols, rest)
        else:
            self._rows = int(rows)
            self._cols = int(rows if cols is None else cols)

    def _init_from_dense(self, arr: np.ndarray[Any, Any], rowlwb: int, collwb: int) -> None:
        """Populate shape, bounds, and sparse entries from dense array ``arr``."""
        self._rows, self._cols = int(arr.shape[0]), int(arr.shape[1])
        self._rowlwb, self._collwb = rowlwb, collwb
        self._entries = _sparse_entries_from_dense(arr, rowlwb, collwb)

    def _init_copy(self, source: Any) -> None:
        """Copy shape, bounds, and non-zero entries from a sparse or dense matrix."""
        if isinstance(source, TMatrixTSparse):
            self._rows, self._cols = source._rows, source._cols
            self._rowlwb, self._collwb = source._rowlwb, source._collwb
            self._entries = dict(source._entries)
            return
        self._init_from_dense(values_of(source), source.GetRowLwb(), source.GetColLwb())

    def _init_bounds(self, rowlwb: Any, rowupb: Any, rest: tuple[Any, ...]) -> None:
        """Initialise from ``(rowlwb, rowupb, collwb, colupb[, nnz, rows, cols, data])``."""
        self._rowlwb, self._collwb = int(rowlwb), int(rest[0])
        self._rows = int(rowupb) - self._rowlwb + 1
        self._cols = int(rest[1]) - self._collwb + 1
        if len(rest) == 6:
            self.SetMatrixArray(rest[2], rest[3], rest[4], rest[5])

    def _init_unary(self, op: Any, source: Any) -> None:
        """Initialise from a unary matrix operation ``(op, A)`` (``kTransposed``, ``kAtA``)."""
        arr = _sparse_dense(source)
        if op == TMatrixT.kAtA:
            prod = arr.T @ arr
            lwb = int(source.GetColLwb())
            self._rows, self._cols = int(prod.shape[0]), int(prod.shape[1])
            self._rowlwb, self._collwb = lwb, lwb
            self._entries = _sparse_entries_from_dense(prod, lwb, lwb)
            return
        trans = arr.T
        self._rows, self._cols = int(trans.shape[0]), int(trans.shape[1])
        self._rowlwb, self._collwb = int(source.GetColLwb()), int(source.GetRowLwb())
        self._entries = _sparse_entries_from_dense(trans, self._rowlwb, self._collwb)

    def GetNrows(self) -> int:
        return self._rows

    def GetNcols(self) -> int:
        return self._cols

    def GetRowLwb(self) -> int:
        return self._rowlwb

    def GetColLwb(self) -> int:
        return self._collwb

    def GetRowUpb(self) -> int:
        return self._rowlwb + self._rows - 1

    def GetColUpb(self) -> int:
        return self._collwb + self._cols - 1

    def SetMatrixArray(self, nnz: int, rows: Any, cols: Any, data: Any) -> Any:
        """``SetMatrixArray(nnz, rows, cols, data)``: load ``nnz`` sparse entries."""
        self._entries.clear()
        for i in range(int(nnz)):
            val = float(data[i])
            if val:
                self._entries[(int(rows[i]), int(cols[i]))] = val
        return self

    def __call__(self, row: int, col: int) -> float:
        return float(self._entries.get((int(row), int(col)), 0.0))

    def __setitem__(self, cell: tuple[int, int], value: Any) -> None:
        row, col = (int(part) for part in cell)
        if float(value):
            self._entries[(row, col)] = float(value)
        else:
            self._entries.pop((row, col), None)

    def NonZeros(self) -> int:
        """``NonZeros()``: how many entries are stored."""
        return len(self._entries)

    def GetNoElements(self) -> int:
        return self._rows * self._cols

    def Clear(self) -> Any:
        """``Clear()``: every stored entry dropped."""
        self._entries.clear()
        return self

    Zero = Clear

    def SetSparseIndex(self, *bounds: Any) -> Any:
        """``SetSparseIndex(...)``: the shape the entries live in."""
        if bounds:
            self._rows, self._cols = int(bounds[0]), int(bounds[-1])
        return self

    def SetSparseIndexAB(self, first: Any, second: Any) -> Any:
        """``SetSparseIndexAB(a, b)``: the shape taken from two matrices, as ROOT takes it."""
        self._rows, self._cols = int(first.GetNrows()), int(second.GetNcols())
        return self

    def GetRowIndexArray(self) -> list[int]:
        """``GetRowIndexArray()``: the row of every stored entry, in order."""
        return [row for row, _ in sorted(self._entries)]

    def GetColIndexArray(self) -> list[int]:
        """``GetColIndexArray()``: the column of every stored entry, in the same order."""
        return [col for _, col in sorted(self._entries)]

    def SetRowIndexArray(self, values: Any) -> Any:
        """``SetRowIndexArray``: the rows of the stored entries, in the order they are given."""
        self._order = [int(value) for value in values]
        return self

    def SetColIndexArray(self, values: Any) -> Any:
        self._order_cols = [int(value) for value in values]
        return self

    def _dense(self) -> Any:
        made = np.zeros((self._rows, self._cols))
        for (row, col), value in self._entries.items():
            made[row - self._rowlwb, col - self._collwb] = value
        return made

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, (TMatrixTSparse, TMatrixT)):
            return False
        return bool(np.allclose(self._dense(), _sparse_dense(other)))

    __hash__ = None  # type: ignore[assignment]

    def Abs(self) -> Any:
        """``Abs()``: every stored entry replaced by its magnitude."""
        self._entries = {cell: abs(value) for cell, value in self._entries.items()}
        return self

    def Sqr(self) -> Any:
        self._entries = {cell: value * value for cell, value in self._entries.items()}
        return self

    def Sqrt(self) -> Any:
        self._entries = {cell: float(np.sqrt(value)) for cell, value in self._entries.items()}
        return self

    def Apply(self, function: Any) -> Any:
        """``Apply(f)``: every stored entry replaced by ``f`` of it."""
        self._entries = {cell: float(function(value)) for cell, value in self._entries.items()}
        return self

    def Sum(self) -> float:
        """``Sum()``: the sum of the stored entries - zero entries contribute nothing."""
        return float(sum(self._entries.values()))

    def Mult(self, other: Any) -> Any:
        """``Mult(m)``: the sparse product with another matrix, as ROOT's ``Mult``."""
        product = multiplied(self._dense(), values_of(other))
        made = TMatrixTSparse(product.shape[0], product.shape[1])
        made._entries = {(int(row), int(col)): float(product[row, col])
                         for row, col in zip(*np.nonzero(product), strict=False)}  # fmt: skip
        return made

    def T(self) -> Any:
        """``T()``: transpose this sparse matrix in place, as ROOT's ``TMatrixTSparse::T`` does."""
        self._rows, self._cols = self._cols, self._rows
        self._rowlwb, self._collwb = self._collwb, self._rowlwb
        self._entries = {(col, row): value for (row, col), value in self._entries.items()}
        return self

    def Transpose(self, source: Any = None) -> Any:
        """``Transpose([source])``: transpose from ``source`` in place, or return a copy."""
        if source is None:
            return TMatrixTSparse(self).T()
        self._init_unary(TMatrixT.kTransposed, source)
        return self

    def Use(self, rows: int, cols: int, row_lwb: int = 0, col_lwb: int = 0) -> Any:
        """``Use(rows, cols)``: the shape set, the entries kept."""
        self._rows, self._cols = int(rows), int(cols)
        return self

    def Print(self, option: str = "") -> None:
        """``Print()``: the entries as ROOT's ``Print`` writes them."""
        print("\n".join(f"({row}, {col}) = {value:g}"
                         for (row, col), value in sorted(self._entries.items())))

    def _assign(self, other: Any) -> Any:
        self._rows, self._cols = other._rows, other._cols
        self._entries = dict(other._entries)
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class TMatrixTSparseRow(TObject):
    """``TMatrixTSparseRow``: one row of a sparse matrix, read and written in it."""

    def __init__(self, matrix: TMatrixTSparse, row: int) -> None:
        super().__init__()
        self._matrix, self._row = matrix, int(row)

    def GetMatrix(self) -> TMatrixTSparse:
        return self._matrix

    def GetRowIndex(self) -> int:
        return self._row

    def GetNindex(self) -> int:
        return self._matrix.GetNcols()

    def GetDataPtr(self) -> Any:
        return [self._matrix(self._row, col) for col in range(self._matrix.GetNcols())]

    def GetColPtr(self) -> list[int]:
        return list(range(self._matrix.GetNcols()))

    def __call__(self, col: int) -> float:
        return self._matrix(self._row, int(col))

    __getitem__ = __call__

    def __setitem__(self, col: int, value: Any) -> None:
        self._matrix[self._row, int(col)] = value

    def _assign(self, value: Any) -> Any:
        for col, each in enumerate(values_of(value).ravel()):
            self._matrix[self._row, col] = each
        return self

    def __imul__(self, factor: Any) -> Any:
        for col in range(self._matrix.GetNcols()):
            self._matrix[self._row, col] = self._matrix(self._row, col) * factor
        return self

    def __iadd__(self, other: Any) -> Any:
        for col in range(self._matrix.GetNcols()):
            self._matrix[self._row, col] = self._matrix(self._row, col) + other
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class TMatrixTSparseRow_const(TMatrixTSparseRow):
    """``TMatrixTSparseRow_const``: the same row, to read."""

    def __setitem__(self, col: int, value: Any) -> None:
        """A constant row cannot be written."""


class TMatrixTSparseDiag(TObject):
    """``TMatrixTSparseDiag``: the diagonal of a sparse matrix, read and written in it."""

    def __init__(self, matrix: TMatrixTSparse, ndiags: int = 0) -> None:
        super().__init__()
        self._matrix, self._ndiags = matrix, int(ndiags)

    def GetMatrix(self) -> TMatrixTSparse:
        return self._matrix

    def GetNdiags(self) -> int:
        return self._ndiags or min(self._matrix.GetNrows(), self._matrix.GetNcols())

    def GetDataPtr(self) -> Any:
        return [self._matrix(index, index) for index in range(self.GetNdiags())]

    def __call__(self, index: int) -> float:
        return self._matrix(int(index), int(index))

    __getitem__ = __call__

    def __setitem__(self, index: int, value: Any) -> None:
        self._matrix[int(index), int(index)] = value

    def _assign(self, value: Any) -> Any:
        for index, each in enumerate(values_of(value).ravel()):
            self._matrix[index, index] = each
        return self

    def __imul__(self, factor: Any) -> Any:
        for index in range(self.GetNdiags()):
            self._matrix[index, index] = self._matrix(index, index) * factor
        return self

    def __iadd__(self, other: Any) -> Any:
        for index in range(self.GetNdiags()):
            self._matrix[index, index] = self._matrix(index, index) + other
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class TMatrixTSparseDiag_const(TMatrixTSparseDiag):
    """``TMatrixTSparseDiag_const``: the same diagonal, to read."""

    def __setitem__(self, index: int, value: Any) -> None:
        """A constant diagonal cannot be written."""


class TMatrixDEigen(TObject):
    """``TMatrixDEigen``: a real matrix's eigenvalues and eigenvectors, as LAPACK gives them."""

    def __init__(self, matrix: Any = None) -> None:
        super().__init__()
        self._a = np.zeros((0, 0)) if matrix is None else values_of(matrix).copy()
        self._values: Any = None
        self._vectors: Any = None

    def _solved(self) -> None:
        if self._values is None:
            values, vectors = np.linalg.eig(self._a)
            order = np.argsort(-np.abs(values), kind="stable")  # ROOT's: the largest first
            self._values, self._vectors = values[order], vectors[:, order]

    def GetEigenValues(self) -> Any:
        """``GetEigenValues()``: the eigenvalues, as a complex vector when they are complex."""
        self._solved()
        return np.array(self._values)

    def GetEigenValuesRe(self) -> Any:
        """``GetEigenValuesRe()``: their real parts."""
        return TVectorD(np.real(self.GetEigenValues()))

    def GetEigenValuesIm(self) -> Any:
        """``GetEigenValuesIm()``: their imaginary parts."""
        return TVectorD(np.imag(self.GetEigenValues()))

    def GetEigenVectors(self) -> Any:
        """``GetEigenVectors()``: the right eigenvectors, one per column."""
        self._solved()
        return TMatrixD(self._vectors)

    def _assign(self, other: Any) -> Any:
        self._a = other._a.copy()
        self._values = self._vectors = None
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class TMatrixDSymEigen(TMatrixDEigen):
    """``TMatrixDSymEigen``: the same for a symmetric matrix, whose eigenvalues are real."""

    def _solved(self) -> None:
        if self._values is None:
            self._values, self._vectors = np.linalg.eigh(self._a)


def _under_one(mantissa: float, exponent: float, steps: int) -> tuple[float, float, int]:
    """ROOT's first capped loop: divide by sixteen until the product is under one.

    ``steps`` is the counter its own loop keeps over the whole diagonal, and the check is
    after the step, as ROOT's is - so once the hundred is passed the next element still
    takes one step and moves the exponent by four before the loop gives up."""
    while abs(mantissa) >= 1.0:
        mantissa *= 0.0625
        exponent += 4.0
        steps += 1
        if steps > 100:
            break
    return mantissa, exponent, steps


def _over_a_sixteenth(mantissa: float, exponent: float, steps: int) -> tuple[float, float, int]:
    """ROOT's second capped loop: multiply by sixteen until the product reaches a sixteenth."""
    while abs(mantissa) < 0.0625:
        mantissa *= 16.0
        exponent -= 4.0
        steps += 1
        if steps > 100:
            break
    return mantissa, exponent, steps


class TDecompBase(_Decomp):
    """``TDecompBase``: what every decomposition has, before it says which factorisation."""

    @staticmethod
    def DiagProd(diag: Any, tol: float, d1: Any = None, d2: Any = None) -> None:
        """``DiagProd(diag, tol, d1, d2)``: the product of a diagonal, as ``d1 * 2**d2``.

        ROOT's own loop, kept whole rather than restated: an element at or under ``tol``
        zeroes the answer and ends the walk, and the running product is held in
        ``[1/16, 1)`` by sixteen at a time - after at most a hundred steps each way, and
        the counts are kept over the whole walk, which is what leaves the product of two
        denormals a zero instead of overflowing it back up. Measured against ROOT 6.40's
        ``TDecompBase::DiagProd`` for ``{1024}`` (``0.25``, ``12``), ``{2, 3, 4}``
        (``0.09375``, ``8``) and ``{1e-200, 1e-200}`` (``6.6105596879024855e-278``, ``-408``).
        """
        mantissa, exponent = 1.0, 0.0
        shrunk = grown = 0
        for index in range(int(diag.GetNrows())):
            if mantissa == 0.0:
                break
            value = float(diag[index])
            if abs(value) <= tol:
                mantissa, exponent = 0.0, 0.0
                continue
            mantissa, exponent, shrunk = _under_one(mantissa * value, exponent, shrunk)
            mantissa, exponent, grown = _over_a_sixteenth(mantissa, exponent, grown)
        hand_back(d1, mantissa)
        hand_back(d2, exponent)

    def GetCondition(self) -> float:
        """``GetCondition()``: the condition number, as LAPACK's 2-norm ratio."""
        return float(np.linalg.cond(self._a)) if self._a.size else 0.0

    Condition = GetCondition

    def GetDet1(self) -> float:
        """``GetDet1()``: the mantissa of the determinant, its other half being ``GetDet2``."""
        return float(np.linalg.det(self._a))

    def GetDet2(self) -> int:
        """``GetDet2()``: the power of two the determinant is scaled by - 0 for the whole one."""
        return 0

    def GetTol(self) -> float:
        """``GetTol()``: the tolerance a singular value is compared with."""
        return self._tol

    def SetTol(self, tolerance: Any) -> None:
        self._tol = float(tolerance)


class TDecompSparse(TDecompBase):
    """``TDecompSparse``: a sparse matrix decomposed as ROOT's does, by a dense solve underneath.

    The storage is ``TMatrixTSparse``'s - only the entries that are not zero - and the
    factorisation is LAPACK's, which is the arithmetic ROOT's sparse solver gives.
    """

    def __init__(self, matrix: Any = None, tol: Any = None) -> None:
        super().__init__(None, tol)
        self._sparse: TMatrixTSparse | None = None
        self._verbose = False
        if matrix is not None:
            self.SetMatrix(matrix)

    def SetMatrix(self, matrix: Any) -> None:
        if isinstance(matrix, TMatrixTSparse):
            self._sparse = matrix
            self._a = matrix._dense()
        else:
            self._sparse = None
            self._a = values_of(matrix).copy()
        self._done = False

    def SetVerbose(self, verbose: Any = True) -> None:
        self._verbose = bool(verbose)

    def GetVerbose(self) -> bool:
        return self._verbose

    def NonZeros(self) -> int:
        """``NonZeros()``: how many entries the sparse matrix stores, or the dense count."""
        if self._sparse is not None:
            return self._sparse.NonZeros()
        return int(np.count_nonzero(self._a))


_templated(TMatrixTBase, TMatrixTFlat, TMatrixTFlat_const, TMatrixTSub, TMatrixTSub_const,
           TMatrixTSparse, TMatrixTSparseRow, TMatrixTSparseRow_const, TMatrixTSparseDiag,
           TMatrixTSparseDiag_const, TMatrixDEigen, TMatrixDSymEigen, TDecompBase,
           TDecompSparse, TMatrixTLazy, TMatrixTSymLazy)

#: ``THaarMatrixT<T>`` and the two Hilbert templates are the classes that build those matrices:
#: the scalar only chooses which width the elements are stored in, and the ``F`` variants beside
#: them already name the 32-bit one.
THaarMatrixT = THaarMatrixD
THilbertMatrixT = THilbertMatrixD
THilbertMatrixTSym = THilbertMatrixDSym
_templated(THaarMatrixT, THilbertMatrixT, THilbertMatrixTSym)
