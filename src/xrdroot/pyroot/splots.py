"""``TSPlot``: a tree's events weighted so that a histogram of them is of one species alone.

Pivk and Le Diberder's sPlot technique (Nucl. Instrum. Meth. A 555, 356), as ROOT's class does
it: how many events of each species there are is an extended likelihood fit of the species'
densities in the discriminating variables, and an event's weight for a species comes of those
numbers and their covariance matrix. The fit is made once with every discriminating variable,
whose weights are for the control variables, and once more without each of them in turn, whose
weights are for the one left out.

The densities are columns of the tree too: the class knows no shapes of its own.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, TypeAlias

import numpy as np
from pyminuit.program import Program
from pyminuit.program.printing import error_matrix

from ..cppstd.contraction import fmuladd
from ..pycxx.runtime.objects import delete
from ..random import libm
from ..stdio import printf
from .core.collections import TObjArray
from .core.hists import TH1D
from .core.messages import message
from .core.objects import TObject
from .core.strings import TString
from .linalg.matrices import TMatrixD

__all__ = ["TSPlot"]

Array: TypeAlias = np.ndarray[Any, Any]


def _mixture(numbers: Any, densities: Array) -> Array:
    """Each event's density: every species' own by its number of events, summed."""
    total = np.zeros(len(densities))
    for number, density in zip(numbers, densities.T, strict=True):
        total = np.asarray(fmuladd(float(number), density, total))
    return total


def _minus_two_log(numbers: Any, densities: Array) -> float:
    """The extended likelihood of ``numbers`` as a chi2; a density below nothing counts as 1."""
    likelihood = _mixture(numbers, densities)
    logs = np.asarray(libm.log(np.where(likelihood < 0, 1.0, likelihood)))
    total = float(np.add.accumulate(logs)[-1]) if len(logs) else 0.0
    return float(-2.0 * (total - sum(numbers)))


def fitted(program: Program, densities: Array, start: list[float], level: int
           ) -> tuple[list[float], Array]:  # fmt: skip
    """MIGRAD's number of events of each species, and their covariance matrix."""
    program.clear()
    program.fcn = lambda _npar, _into, values, _flag: _minus_two_log(values, densities)
    program.execute("SET PRINT", [level])
    for at, number in enumerate(start):
        program.define(at, "", number, 1.0)
    program.execute("MIGRAD")
    found = [program.value(at)[0] for at in range(len(start))]
    return found, np.array(error_matrix(program, program.npar, program.level))


def weighed(densities: Array, numbers: list[float], covariance: Array) -> Array:
    """The sWeights: a row an event, a column a species."""
    below = _mixture(numbers, densities)
    above = np.column_stack([_mixture(row, densities) for row in covariance])
    return np.asarray(above / below[:, None])


@dataclass(frozen=True)
class _Column:
    """What one histogram is of: its name, the values, the weights, and the tree's column."""

    name: str
    values: Array
    weights: Array | None
    column: int


class TSPlot(TObject):
    """``TSPlot(nx, ny, ne, ns, tree)``: ``nx`` control and ``ny`` discriminating variables,
    the first ``ne`` events of ``tree``, and ``ns`` species."""

    classname = "TSPlot"
    CLASS_TITLE = "class to disentangle signal from background"

    def __init__(self, nx: int = 0, ny: int = 0, ne: int = 0, ns: int = 0,
                 tree: Any = None) -> None:  # fmt: skip
        super().__init__()
        self._nx, self._ny, self._events, self._species = int(nx), int(ny), int(ne), int(ns)
        self._tree = tree
        self._x, self._y, self._densities = (np.zeros((self._events, 0)) for _ in range(3))
        self._low: list[float] = []
        self._high: list[float] = []
        self._weights = np.zeros((self._events, self._species * (self._ny + 1)))
        self._numbers: list[float] | None = None
        self._hists = {kind: TObjArray() for kind in ("x", "y", "pdf", "weighted")}
        self._said: dict[str, TString | None] = dict.fromkeys(("tree", "expression", "selection"))

    # -- what is asked of it -------------------------------------------------------------------

    def SetNX(self, nx: int) -> None:
        self._nx = int(nx)

    def SetNY(self, ny: int) -> None:
        self._ny = int(ny)

    def SetNSpecies(self, ns: int) -> None:
        self._species = int(ns)

    def SetNEvents(self, ne: int) -> None:
        self._events = int(ne)

    def SetTree(self, tree: Any) -> None:
        self._tree = tree

    def GetNevents(self) -> int:
        return self._events

    def GetNspecies(self) -> int:
        return self._species

    def GetTreeName(self) -> TString | None:
        return self._said["tree"]

    def GetTreeSelection(self) -> TString | None:
        return self._said["selection"]

    def GetTreeExpression(self) -> TString | None:
        return self._said["expression"]

    def SetInitialNumbersOfSpecies(self, numbers: Any) -> None:
        """Where the fit starts: how many events of each species there may be."""
        self._numbers = [float(int(numbers[at])) for at in range(self._species)]

    # -- the events ------------------------------------------------------------------------------

    def SetTreeSelection(self, varexp: Any = "", selection: Any = "", firstentry: int = 0) -> None:
        """The tree's columns, colons between them: the control variables, the discriminating
        ones, then each species' densities in those; without any, the tree's first leaves.

        As many entries are read as there were events, and the events are then the rows of them
        that ``selection`` keeps.
        """
        columns, cut = str(varexp), str(selection)
        self._said = {"tree": TString(self._tree.GetName()), "expression": TString(columns),
                      "selection": TString(cut)}  # fmt: skip
        wanted = self._nx + self._ny * (1 + self._species)
        if not columns:
            leaves = self._tree.GetListOfLeaves()
            columns = ":".join(str(leaves.At(at).GetName()) for at in range(wanted))
        read = self._tree._evaluated(columns, cut, self._events, int(firstentry))
        self._keep(np.array([np.asarray(one, dtype=np.float64) for one in read]).T)

    def _keep(self, rows: Array) -> None:
        """The events read, each column's least and greatest value with them."""
        self._events = len(rows)
        self._x, self._y, self._densities = np.split(rows, [self._nx, self._nx + self._ny], axis=1)
        self._low = np.min(rows, axis=0, initial=1e30).tolist()
        self._high = np.max(rows, axis=0, initial=-1e30).tolist()
        self._weights = np.zeros((self._events, self._species * (self._ny + 1)))

    # -- the weights ---------------------------------------------------------------------------

    def MakeSPlot(self, option: Any = "v") -> None:
        """``MakeSPlot``: the fits and the weights; ``"Q"`` says nothing of them, ``"VV"`` has
        Minuit's own print-out and the sums of the weights besides.

        Each fit starts from the numbers the one before it found.
        """
        if self._numbers is None:
            message("Error", "TSPlot::MakeSPlot",
                    "Initial numbers of events in species have not been set")  # fmt: skip
            return
        asked = str(option).upper().replace("VV", "W")
        program = Program(room=self._species, say=lambda line: printf(f"{line}\n"))
        level = 0 if "W" in asked else -1
        for excluded in range(-1, self._ny):
            densities = self._product(excluded)
            self._numbers, covariance = fitted(program, densities, self._numbers, level)
            if "Q" not in asked:
                self._say_numbers()
            columns = slice((excluded + 1) * self._species, (excluded + 2) * self._species)
            self._weights[:, columns] = weighed(densities, self._numbers, covariance)
            if "W" in asked:
                self._say_sums(self._weights[:, columns])

    def _product(self, excluded: int) -> Array:
        """Each event's density for each species, in every discriminating variable but one."""
        product = np.ones((self._events, self._species))
        for at in (at for at in range(self._ny) if at != excluded):
            product *= self._densities[:, at :: self._ny]
        return product

    def _say_numbers(self) -> None:
        for species, number in enumerate(self._numbers or ()):
            printf(f"estimated #of events in species {species} = {number:f}\n")
        printf("\n")

    def _say_sums(self, weights: Array) -> None:
        for species, total in enumerate(np.add.accumulate(weights)[-1]):
            printf(f"checking sum of weights[{species}]={total:f}\n")
        printf("\n")

    def GetSWeights(self, weights: Any) -> None:
        """The weights into a matrix, a column a species for each fit; or, a species after
        another for each event, the first fit's into an array."""
        if isinstance(weights, TMatrixD):
            weights.ResizeTo(*self._weights.shape)
            weights.matrix()[:] = self._weights
            return
        for at, weight in enumerate(self._weights[:, : self._species].ravel().tolist()):
            weights[at] = weight

    # -- the histograms ------------------------------------------------------------------------

    def _columns(self, kind: str) -> list[_Column]:
        """What each of the histograms of one kind is of, in ROOT's order."""
        each = range(self._species)
        if kind == "pdf":
            return [self._density(of, at) for of in each for at in range(self._ny)]
        if kind == "weighted":
            fitted = [*((one, 0) for one in self._variables("x")),
                      *((one, at + 1) for at, one in enumerate(self._variables("y")))]  # fmt: skip
            return [self._for_species(one, of, fit) for one, fit in fitted for of in each]
        return self._variables(kind)

    def _variables(self, kind: str) -> list[_Column]:
        """The control variables, or the discriminating ones, as they are in the tree."""
        values, first = (self._x, 0) if kind == "x" else (self._y, self._nx)
        return [_Column(f"{kind}{at}", column, None, first + at)
                for at, column in enumerate(values.T)]  # fmt: skip

    def _density(self, species: int, at: int) -> _Column:
        """A species' density in one discriminating variable."""
        of = species * self._ny + at
        return _Column(f"pdf_species{species}_y{at}", self._densities[:, of], None,
                       self._nx + self._ny + of)  # fmt: skip

    def _for_species(self, variable: _Column, species: int, fit: int) -> _Column:
        """A variable with the weights one of the fits gave a species."""
        return replace(variable, name=f"{variable.name}_species{species}",
                       weights=self._weights[:, self._species * fit + species])  # fmt: skip

    def _made(self, column: _Column, nbins: int, low: float, high: float) -> TH1D:
        h = TH1D(column.name, column.name, int(nbins), low, high)
        if column.weights is not None:
            h.Sumw2()
        h.FillN(self._events, column.values, column.weights)
        return h

    def _drop(self, kind: str) -> None:
        """The histograms of one kind deleted, so that new ones may have their names."""
        for h in self._hists[kind]:
            delete(h)
        self._hists[kind].Clear()

    def _fill(self, kind: str, nbins: int) -> None:
        """The histograms of one kind, over their variables' ranges: kept if there are some of
        as many bins already."""
        held = self._hists[kind]
        if not held.IsEmpty():
            if held.First().GetNbinsX() == int(nbins):
                return
            self._drop(kind)
        for each in self._columns(kind):
            held.Add(self._made(each, nbins, self._low[each.column], self._high[each.column]))

    def FillXvarHists(self, nbins: int = 100) -> None:
        """The control variables, as they are in the tree."""
        self._fill("x", nbins)

    def FillYvarHists(self, nbins: int = 100) -> None:
        """The discriminating variables, as they are in the tree."""
        self._fill("y", nbins)

    def FillYpdfHists(self, nbins: int = 100) -> None:
        """The species' densities, as they are in the tree."""
        self._fill("pdf", nbins)

    def FillSWeightsHists(self, nbins: int = 50) -> None:
        """Every variable with each species' weights."""
        if not self._weights.size:
            message("Error", "TSPlot::GetSWeightsHists", "SWeights were not computed")
            return
        self._fill("weighted", nbins)

    def GetXvarHists(self) -> TObjArray:
        self.FillXvarHists()
        return self._hists["x"]

    def GetXvarHist(self, ixvar: int) -> Any:
        return self.GetXvarHists().UncheckedAt(int(ixvar))

    def GetYvarHists(self) -> TObjArray:
        self.FillYvarHists()
        return self._hists["y"]

    def GetYvarHist(self, iyvar: int) -> Any:
        return self.GetYvarHists().UncheckedAt(int(iyvar))

    def GetYpdfHists(self) -> TObjArray:
        """The densities' histograms, of a hundred bins unless they were filled already."""
        if self._hists["pdf"].IsEmpty():
            self.FillYpdfHists()
        return self._hists["pdf"]

    def GetYpdfHist(self, iyvar: int, ispecies: int) -> Any:
        return self.GetYpdfHists().UncheckedAt(self._ny * int(ispecies) + int(iyvar))

    def GetSWeightsHists(self) -> TObjArray:
        """The weighted histograms, of fifty bins unless they were filled already."""
        if self._hists["weighted"].IsEmpty():
            self.FillSWeightsHists()
        return self._hists["weighted"]

    def GetSWeightsHist(self, ixvar: int, ispecies: int, iyexcl: int = -1) -> Any:
        """A control variable for a species; with ``ixvar`` -1, the discriminating variable
        ``iyexcl``, weighted by the fit that was made without it."""
        variable = self._nx + int(iyexcl) if ixvar == -1 else int(ixvar)
        return self.GetSWeightsHists().UncheckedAt(self._species * variable + int(ispecies))

    def RefillHist(self, type: int, var: int, nbins: int, min: float, max: float,
                   nspecies: int = -1) -> None:  # fmt: skip
        """One histogram made again between ``min`` and ``max``: of a control variable (1), a
        discriminating one (2), a density (3), or either variable weighted (4 and 5).

        ROOT weights a discriminating variable made again by the fit with every variable, not
        by the one without it that ``FillSWeightsHists`` takes, and so does this.
        """
        if not 1 <= type <= 5:
            message("Error", "TSPlot::RefillHist", "type must lie between 1 and 5")
            return
        kind = ("x", "y", "pdf", "weighted", "weighted")[type - 1]
        at = int(var)
        if type == 3:
            at += int(nspecies) * self._ny
        elif type > 3:
            at = self._species * (at + (self._nx if type == 5 else 0)) + int(nspecies)
        column = self._columns(kind)[at]
        if type == 5:
            column = replace(column, weights=self._weights[:, int(nspecies)])
        held = self._hists[kind]
        if at < len(held):
            delete(held.At(at))
        held.AddAt(self._made(column, nbins, float(min), float(max)), at)

    # -- in a browser ----------------------------------------------------------------------------

    def IsFolder(self) -> bool:
        return True

    def Browse(self, browser: Any = None) -> None:
        """Every histogram there is, and the weights."""
        for kind in ("weighted", "pdf", "y", "x"):
            for h in self._hists[kind]:
                browser.Add(h, h.GetName())
        weights = TMatrixD(*self._weights.shape)
        self.GetSWeights(weights)
        browser.Add(weights, "sWeights")
