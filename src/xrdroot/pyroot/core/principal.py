"""``TPrincipal``: principal component analysis, as ROOT's class does it.

The rows go into a running mean and covariance, ``MakePrincipals`` diagonalises what they left,
and from then on a row can be changed into its components and back, by this object or by the
C++ it writes. The arithmetic is :class:`~xrdroot.numerics.linalg.PrincipalComponents`, whose
eigenvectors point the way ROOT's do: a file of them says which, so it has to be the same one.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from typing import Any

import numpy as np

from ...cppstd.contraction import fmuladd
from ...numerics.linalg import PrincipalComponents
from .collections import TList
from .messages import message
from .objects import TNamed
from .principalcode import write_code

__all__ = ["TPrincipal"]

#: ``Print``'s columns by the option's letter: the heading, and what a variable's line shows.
_COLUMNS: dict[str, tuple[str, Callable[[Any], Any]]] = {
    "M": ("| Mean Value ", lambda found: found.means),
    "S": ("|   Sigma    ", lambda found: found.sigmas),
    "E": ("| Eigenvalue", lambda found: found.values),
}
#: How many rows the stored data has room for at first; it grows by half when it is full.
_ROOM = 1000


class TPrincipal(TNamed):
    """``TPrincipal(n, "ND")``: ``N`` takes each variable by its spread, ``D`` keeps the rows."""

    def __init__(self, nVariables: Any = 0, opt: Any = "ND") -> None:
        wanted = int(nVariables)
        super().__init__("principal" if wanted > 1 else "")
        self._stored = "D" in str(opt).upper()
        self._found = PrincipalComponents(max(wanted, 0), "N" in str(opt).upper())
        self._data: list[Any] = []
        self._histograms: TList | None = None
        if wanted <= 1 and wanted != 0:
            message(
                "Error", "TPrincipal::TPrincipal", "You can't be serious - nVariables <= 1!!!"
            )

    def __repr__(self) -> str:
        return f"<TPrincipal {self._found.variables} variables, {self._found.rows} rows>"

    def IsFolder(self) -> bool:
        return True

    # -- filling ----------------------------------------------------------------------------

    def AddRow(self, x: Any) -> None:
        """``AddRow``: one row, taken into the means and the covariance, and kept with ``D``."""
        size = self._found.variables
        row = np.array(x, dtype=np.float64).reshape(-1)[:size]
        if len(row) != size:
            raise ValueError(
                f"TPrincipal has {size} variables, and AddRow was given {len(row)} values"
            )
        self._found.add(row)
        if self._stored:
            self._data.append(row)

    def Clear(self, option: Any = "") -> None:
        """``Clear``: no rows, no components and no histograms."""
        self._destruct()
        self._found.clear()
        self._data.clear()

    def _destruct(self) -> None:
        """``~TPrincipal``: its histograms go with it, out of the directory they were booked in."""
        if self._histograms is not None:
            self._histograms.SetOwner()
            self._histograms.Delete()
            self._histograms.SetOwner(False)

    def MakePrincipals(self) -> None:
        """``MakePrincipals``: the eigenvalues and eigenvectors of what the rows added up to."""
        self._found.settle()

    # -- what was found ---------------------------------------------------------------------

    def GetCovarianceMatrix(self) -> Any:
        return _matrix(self._found.covariance)

    def GetEigenVectors(self) -> Any:
        return _matrix(self._found.vectors)

    def GetEigenValues(self) -> Any:
        return _vector(self._found.values)

    def GetMeanValues(self) -> Any:
        return _vector(self._found.means)

    def GetSigmas(self) -> Any:
        return _vector(self._found.sigmas)

    def GetHistograms(self) -> TList | None:
        return self._histograms

    def GetRow(self, row: int) -> Any:
        """``GetRow``: a row as it was added; null past the last, or if none were kept."""
        return self._data[int(row)] if int(row) < len(self._data) else None

    def GetUserData(self) -> Any:
        """``GetUserData``: the rows kept, end to end, in a vector with room for more."""
        size, width = self._found.variables * _ROOM * self._stored, self._found.variables
        while size < len(self._data) * width:
            size += size // 2
        kept = np.zeros(size)
        if self._data:
            kept[: len(self._data) * width] = np.concatenate(self._data)
        return _vector(kept)

    # -- from rows to components and back ---------------------------------------------------

    def X2P(self, x: Any, p: Any) -> None:
        """``X2P``: ``p`` becomes the components of the row ``x``."""
        row = np.asarray(x, dtype=np.float64)[: self._found.variables]
        p[: len(row)] = self._found.components(row)

    def P2X(self, p: Any, x: Any, nTest: int) -> None:
        """``P2X``: ``x`` becomes the row that the first ``nTest`` of the components stand for."""
        row = self._found.restored(np.asarray(p, dtype=np.float64), int(nTest))
        x[: len(row)] = row

    def SumOfSquareResiduals(self, x: Any, s: Any) -> None:
        """``SumOfSquareResiduals``: to each ``s[i]``, what ``i`` components miss of ``x``."""
        row = np.asarray(x, dtype=np.float64)[: self._found.variables]
        components = self._found.components(row)
        for i in range(len(row) - 1, -1, -1):
            for missed in (row - self._found.restored(components, i)).tolist():
                s[i] = fmuladd(missed, missed, float(s[i]))

    # -- what ROOT writes -------------------------------------------------------------------

    def Print(self, opt: Any = "MSE") -> None:
        """``Print``: the means, sigmas and eigenvalues in a table, and with ``V`` the vectors."""
        letters = str(opt).upper()
        for letter in str(opt):
            if letter.upper() not in "MSEV":
                message("Warning", "TPrincipal::Print", "Unknown option '%c'", letter)
        shown = [column for letter, column in _COLUMNS.items() if letter in letters]
        if shown:
            sys.stdout.write("\n".join(_table(self._found, shown)) + "\n\n")
        if "V" in letters:
            for at in range(self._found.variables):
                sys.stdout.write(f"Eigenvector # {at}")
                _vector(self._found.vectors[:, at]).Print()

    def MakeCode(self, filename: Any = "pca", option: Any = "") -> None:
        """``MakeCode``: the two transformations as C++ functions, in ``filename``."""
        name = str(filename)
        self._write(name if name.endswith((".C", ".cxx")) else f"{name}.C", "")

    def MakeMethods(self, classname: Any = "PCA", option: Any = "") -> None:
        """``MakeMethods``: the same as methods of a class, in ``<classname>PCA.cxx``."""
        self._write(f"{classname}PCA.cxx", str(classname))

    def _write(self, name: str, owner: str) -> None:
        found = self._found
        units = found.sigmas if found.normalised else np.ones(found.variables)
        write_code(name, owner, (found.vectors, found.values, found.means, units))

    # -- what is drawn ----------------------------------------------------------------------

    def MakeHistograms(self, name: Any = "pca", option: Any = "epsdx") -> None:
        """``MakeHistograms``: of the rows (``x``), how far fewer components leave them (``d``,
        and ``s`` summed), the components (``p``) and the eigenvalues (``e``), each once."""
        from .principalhists import histograms

        wanted = ""
        for letter in str(option):
            if letter.upper() not in "XDPES":
                message("Warning", "TPrincipal::MakeHistograms", "Unknown option: %c", letter)
            elif self._stored or letter.upper() == "E":
                wanted += letter.upper()
        if not wanted:
            return
        if self._histograms is None:
            self._histograms = TList()
        there = {str(each.GetName()) for each in self._histograms}
        rows = np.reshape(self._data, (-1, self._found.variables))
        for histogram in histograms(str(name), wanted, self._found, rows, there):
            self._histograms.Add(histogram)

    def Test(self, option: Any = "") -> None:
        """``Test``: the residuals against how many components are kept, summed and drawn."""
        self.MakeHistograms("pca", "S")
        if not self._stored:
            return
        drawn = None if self._histograms is None else self._histograms.FindObject("pca_s")
        if not drawn:
            message("Warning", "TPrincipal::Test", "Couldn't get histogram of square residuals")
            return
        drawn.Draw()


def _matrix(values: Any) -> Any:
    from ..linalg.matrices import TMatrixD

    return TMatrixD(values)


def _vector(values: Any) -> Any:
    from ..vectors import TVectorD

    return TVectorD(values)


def _table(found: PrincipalComponents, shown: list[Any]) -> Iterator[str]:
    """``Print``'s table a line at a time: the headings, a rule, and a line for each variable."""
    yield " Variable #  " + "".join(heading for heading, _ in shown)
    yield "-------------" + "+------------" * len(shown)
    for at in range(found.variables):
        yield f"{at:12d} " + "".join(f"| {of(found)[at]:10.4g} " for _, of in shown)
