"""ROOT's quadratic programming: ``TQpProbDens``, its data, variables and residuals, and the two
solvers ``TGondzioSolver`` and ``TMehrotraSolver``, over :mod:`pymaths.quadprog`.

A programme is asked in four objects and solved by a fifth: ``TQpProbDens`` says how large it
is and makes the rest; the ``TQpDataDens`` it makes holds the numbers, ``TQpVar`` where the
search stands - ``fX`` is the answer - and ``TQpResidual`` what is left unsatisfied there.

``fV`` and ``fGamma`` are the slacks and prices of the unknowns' lower bounds, ``fW`` and
``fPhi`` of their upper ones; ``fT`` and ``fLambda``, ``fU`` and ``fPi`` those of the rows of
``C``. Each is a vector on the search's own numbers, so reading one after ``Solve`` reads the
solution; where a programme has no bound of a kind, its two vectors have no elements.
"""

from __future__ import annotations

import typing as _typing

import numpy as np
from pymaths import quadprog

from ..cppstd.streams import cout
from ..errors import UnsupportedFeatureError
from .core.objects import TObject
from .vectors import TVectorD

__all__ = [
    "TGondzioSolver",
    "TMehrotraSolver",
    "TQpDataBase",
    "TQpDataDens",
    "TQpProbBase",
    "TQpProbDens",
    "TQpResidual",
    "TQpSolverBase",
    "TQpVar",
]

#: The verbosity from which ``Solve`` says how every iteration went.
WORDY = 10

#: What a search says as it ends, for each way of ending.
ENDINGS = {
    quadprog.Status.SOLVED: " *** SUCCESSFUL TERMINATION ***",
    quadprog.Status.TOO_MANY: " *** MAXIMUM ITERATIONS REACHED *** ",
    quadprog.Status.INFEASIBLE: " *** TERMINATION: PROBABLY INFEASIBLE *** ",
    quadprog.Status.UNKNOWN: " *** TERMINATION: STATUS UNKNOWN *** ",
}


def _vector(values: _typing.Any) -> TVectorD:
    """A ``TVectorD`` on ``values`` themselves."""
    return TVectorD().Use(len(values), values)


def _held(where: str, *path: str) -> _typing.Any:
    """A data member that is the search's own array: ``where`` is the attribute that keeps the
    engine's object and ``path`` what it calls the array. Assigning writes into it."""

    def read(self: _typing.Any) -> TVectorD:
        return _vector(getattr(getattr(self, where), path[0]))

    def write(self: _typing.Any, value: _typing.Any) -> None:
        getattr(getattr(self, where), path[0])[:] = np.asarray(value)

    return property(read, write)


def _of_pair(kind: tuple[str, str], name: str) -> _typing.Any:
    """A data member kept for one kind of bound: no elements where there is no such bound."""

    def read(self: _typing.Any) -> TVectorD:
        found = self._kept(name).get(kind)
        return TVectorD(0) if found is None else _vector(found)

    return property(read)


class TQpDataBase(TObject):
    """What every formulation of a quadratic programme holds: its sizes and its vectors."""

    classname = "TQpDataBase"

    def __init__(self, nx: int = 0, my: int = 0, mz: int = 0) -> None:
        super().__init__()
        self.fNx, self.fMy, self.fMz = int(nx), int(my), int(mz)
        self.fG, self.fBa = TVectorD(self.fNx), TVectorD(self.fMy)
        self.fXloBound, self.fXloIndex = TVectorD(self.fNx), TVectorD(self.fNx)
        self.fXupBound, self.fXupIndex = TVectorD(self.fNx), TVectorD(self.fNx)
        self.fCloBound, self.fCloIndex = TVectorD(self.fMz), TVectorD(self.fMz)
        self.fCupBound, self.fCupIndex = TVectorD(self.fMz), TVectorD(self.fMz)

    def GetG(self) -> TVectorD:
        """``fG``: what each unknown costs."""
        return self.fG

    def GetBa(self) -> TVectorD:
        """``fBa``: what the equations come to."""
        return self.fBa

    def GetXlowerBound(self) -> TVectorD:
        return self.fXloBound

    def GetiXlowerBound(self) -> TVectorD:
        """``fXloIndex``: one for each unknown that has a lower bound."""
        return self.fXloIndex

    def GetXupperBound(self) -> TVectorD:
        return self.fXupBound

    def GetiXupperBound(self) -> TVectorD:
        return self.fXupIndex

    def GetSlowerBound(self) -> TVectorD:
        return self.fCloBound

    def GetiSlowerBound(self) -> TVectorD:
        return self.fCloIndex

    def GetSupperBound(self) -> TVectorD:
        return self.fCupBound

    def GetiSupperBound(self) -> TVectorD:
        return self.fCupIndex


class TQpDataDens(TQpDataBase):
    """A programme's numbers, with every element of its matrices: ``TQpDataDens(nx, my, mz)``,
    all nought, or with the thirteen vectors and matrices of ``TQpProbDens::MakeData``."""

    classname = "TQpDataDens"

    def __init__(self, *args: _typing.Any) -> None:
        if len(args) != 13:
            super().__init__(*args)
            self._matrices(np.zeros((self.fNx, self.fNx)), np.zeros((self.fMy, self.fNx)),
                           np.zeros((self.fMz, self.fNx)))  # fmt: skip
            return
        c, q, xlo, ixlo, xup, ixup, a, b, rows, clo, iclo, cup, icup = args
        super().__init__(np.size(c), np.size(b), np.size(clo))
        self._matrices(q, a, rows)
        given = (c, b, xlo, ixlo, xup, ixup, clo, iclo, cup, icup)
        for vector, values in zip(self._vectors(), given, strict=True):
            vector.GetMatrixArray()[:] = np.asarray(values)

    def _matrices(self, q: _typing.Any, a: _typing.Any, rows: _typing.Any) -> None:
        self._q, self._a, self._c = (
            np.array(np.asarray(held), dtype=np.float64) for held in (q, a, rows)
        )

    def _vectors(self) -> tuple[TVectorD, ...]:
        """The vectors in the order ``MakeData`` takes them, the equations' second."""
        return (
            self.fG, self.fBa, self.fXloBound, self.fXloIndex, self.fXupBound, self.fXupIndex,
            self.fCloBound, self.fCloIndex, self.fCupBound, self.fCupIndex,
        )  # fmt: skip

    def programme(self) -> quadprog.Problem:
        """The engine's problem of the numbers as they are now."""
        g, b, *bounds = (vector.GetMatrixArray() for vector in self._vectors())
        return quadprog.Problem(
            g, self._q, quadprog.Bounds(*bounds[:4]), (self._a, b),
            (self._c, quadprog.Bounds(*bounds[4:])),
        )  # fmt: skip

    def DataNorm(self) -> float:
        """The largest number there is, leaving out ``A`` and ``C`` as ROOT's own does."""
        return self.programme().size()

    def ObjectiveValue(self, variables: TQpVar) -> float:
        """What is being made least, at ``variables``."""
        return self.programme().objective(variables.point.x)


class TQpVar(TObject):
    """Where a search stands; ``TQpProbDens::MakeVariables`` makes one."""

    classname = "TQpVar"

    def __init__(self, data: _typing.Any) -> None:
        super().__init__()
        #: The engine's point, which ``Solve`` moves to the solution.
        self.point: quadprog.Point = (
            data.point.copied() if isinstance(data, TQpVar) else quadprog.Point(data.programme())
        )

    def _kept(self, name: str) -> dict[tuple[str, str], _typing.Any]:
        return {(pair.of, pair.side): getattr(pair, name) for pair in self.point.pairs}

    fX, fS = _held("point", "x"), _held("point", "s")
    fY, fZ = _held("point", "y"), _held("point", "z")
    fV, fGamma = _of_pair(("x", "low"), "slack"), _of_pair(("x", "low"), "price")
    fW, fPhi = _of_pair(("x", "high"), "slack"), _of_pair(("x", "high"), "price")
    fT, fLambda = _of_pair(("s", "low"), "slack"), _of_pair(("s", "low"), "price")
    fU, fPi = _of_pair(("s", "high"), "slack"), _of_pair(("s", "high"), "price")

    @property
    def fNComplementaryVariables(self) -> int:
        """How many bounds there are, each with its slack and its price."""
        return self.point.count

    def GetMu(self) -> float:
        """The mean of slack times price, which a search drives to nought."""
        return self.point.gap()

    def MuStep(self, step: TQpVar, alpha: float) -> float:
        """``GetMu`` as it would be ``alpha`` of the way along ``step``."""
        return self.point.gap_after(step.point, float(alpha))

    def Saxpy(self, step: TQpVar, alpha: float) -> None:
        """``alpha`` of ``step`` added."""
        self.point.advance(step.point, float(alpha))

    def Negate(self) -> None:
        self.point.negate()

    def StepBound(self, step: TQpVar) -> float:
        """How much of ``step``, at most all of it, can be taken without crossing a bound."""
        return self.point.reach(step.point)

    def InteriorPoint(self, alpha: float, beta: float) -> None:
        """Every slack ``alpha``, every price ``beta``, and all else nought."""
        self.point.set_inside(float(alpha), float(beta))

    def ShiftBoundVariables(self, alpha: float, beta: float) -> None:
        """``alpha`` added to every slack, and ``beta`` to every price."""
        self.point.shift(float(alpha), float(beta))

    def Violation(self) -> float:
        """How far below nought the lowest slack or price is."""
        return self.point.violation()

    def IsInteriorPoint(self) -> bool:
        """Whether every slack and price that there is is above nought."""
        return all(
            bool((held[pair.there] > 0.0).all())
            for pair in self.point.pairs for held in (pair.slack, pair.price)
        )  # fmt: skip


class TQpResidual(TObject):
    """What a ``TQpVar`` leaves unsatisfied; ``TQpProbDens::MakeResiduals`` makes one."""

    classname = "TQpResidual"

    def __init__(self, data: _typing.Any) -> None:
        super().__init__()
        point = quadprog.Point(data.programme())
        self.residual = quadprog.Residual(point)
        self._kinds = [(pair.of, pair.side) for pair in point.pairs]

    def _kept(self, name: str) -> dict[tuple[str, str], _typing.Any]:
        return dict(zip(self._kinds, getattr(self.residual, name), strict=True))

    fRQ, fRA = _held("residual", "slope"), _held("residual", "equal")
    fRC, fRz = _held("residual", "rows"), _held("residual", "prices")
    fRv, fRgamma = _of_pair(("x", "low"), "slacks"), _of_pair(("x", "low"), "products")
    fRw, fRphi = _of_pair(("x", "high"), "slacks"), _of_pair(("x", "high"), "products")
    fRt, fRlambda = _of_pair(("s", "low"), "slacks"), _of_pair(("s", "low"), "products")
    fRu, fRpi = _of_pair(("s", "high"), "slacks"), _of_pair(("s", "high"), "products")

    def GetResidualNorm(self) -> float:
        """The largest of the residuals, the products of slack and price left out."""
        return self.residual.size

    def GetDualityGap(self) -> float:
        """How far the programme's value is from its dual's: nought at the solution."""
        return self.residual.gap

    def CalcResids(self, data: TQpDataDens, variables: TQpVar) -> None:
        """Everything but the products, measured at ``variables``."""
        self.residual.measure(data.programme(), variables.point)


class TQpProbBase(TObject):
    """How large a quadratic programme is: ``nx`` unknowns, ``my`` equations, ``mz`` rows."""

    classname = "TQpProbBase"

    def __init__(self, nx: int = 0, my: int = 0, mz: int = 0) -> None:
        super().__init__()
        self.fNx, self.fMy, self.fMz = int(nx), int(my), int(mz)


class TQpProbDens(TQpProbBase):
    """The formulation that keeps whole matrices, and the maker of the other objects."""

    classname = "TQpProbDens"

    def __init__(self, nx: int = 0, my: int = 0, mz: int = 0) -> None:
        super().__init__(nx, my, mz)
        if nx and nx - my - mz <= 0:
            raise ValueError(
                f"TQpProbDens: {nx} unknowns are too few for {my} equations and {mz} rows; "
                "there have to be more unknowns than both together"
            )

    def MakeData(self, *args: _typing.Any) -> TQpDataDens:
        """``MakeData(c, Q, xlo, ixlo, xup, ixup, A, bA, C, clo, iclo, cup, icup)``, of vectors
        and matrices or of plain arrays, each read row by row."""
        if len(args) != 13:
            raise TypeError(f"TQpProbDens::MakeData takes 13 arguments, not {len(args)}")
        x, y, z = (self.fNx,), (self.fMy,), (self.fMz,)
        shapes = (x, x + x, x, x, x, x, y + x, y, z + x, z, z, z, z)
        return TQpDataDens(*(
            np.zeros(shape) if 0 in shape else np.asarray(given, dtype=np.float64).reshape(shape)
            for given, shape in zip(args, shapes, strict=True)
        ))  # fmt: skip

    def MakeVariables(self, data: TQpDataDens) -> TQpVar:
        return TQpVar(data)

    def MakeResiduals(self, data: TQpDataDens) -> TQpResidual:
        return TQpResidual(data)

    def MakeLinSys(self, data: TQpDataDens) -> _typing.NoReturn:
        raise UnsupportedFeatureError(
            "TQpProbDens::MakeLinSys is not supported: the linear system belongs to the solver "
            "here. Call Solve of a TGondzioSolver or a TMehrotraSolver, which makes its own."
        )

    def MakeRandomData(self, *args: _typing.Any) -> _typing.NoReturn:
        raise UnsupportedFeatureError(
            "TQpProbDens::MakeRandomData is not supported: fill the vectors and matrices "
            "yourself, from a TRandom for instance, and give them to MakeData."
        )


class TQpSolverBase(TObject):
    """What both solvers share: their tolerances, and ``Solve``."""

    classname = "TQpSolverBase"
    _method: type[quadprog.InteriorPoint] = quadprog.InteriorPoint

    def __init__(self, of: TQpProbBase, data: TQpDataDens, verbose: int = 0) -> None:
        super().__init__()
        self._search = self._method(self._tell if verbose >= WORDY else None)

    def Solve(self, data: TQpDataDens, variables: TQpVar, residuals: TQpResidual) -> int:
        """Move ``variables`` to the solution and say how that ended: 0 is success, 2 too many
        iterations, 3 a programme that probably has no solution, and 4 a search going nowhere."""
        return int(self._search.solve(data.programme(), variables.point, residuals.residual))

    @property
    def fIter(self) -> int:
        """How many iterations the last ``Solve`` took."""
        return self._search.iterations

    def DataNorm(self) -> float:
        """The largest number of the programme last solved."""
        return self._search.scale

    def SetMuTol(self, tolerance: float) -> None:
        """How small ``TQpVar::GetMu`` has to be: 1e-8 unless it is set."""
        self._search.mean_tolerance = float(tolerance)

    def GetMuTol(self) -> float:
        return self._search.mean_tolerance

    def SetArTol(self, tolerance: float) -> None:
        """How small the residuals have to be beside the data: 1e-8 unless it is set."""
        self._search.size_tolerance = float(tolerance)

    def GetArTol(self) -> float:
        return self._search.size_tolerance

    def _tell(self, now: quadprog.Progress) -> None:
        """``DefMonitor``: an iteration as it starts, or the end."""
        if now.stage == 2:
            return
        cout << "\nDuality Gap: " << now.gap << "\n"
        if now.iteration > 1:
            self._tell_step(now)
        cout << " *** Iteration " << now.iteration << " *** \n"
        cout << " mu = " << now.mean << " relative residual norm = "
        cout << now.size / self._search.scale << "\n"
        if now.stage == 1:
            cout << "\n" << ENDINGS[now.status] << "\n"

    def _tell_step(self, now: quadprog.Progress) -> None:
        cout << " alpha = " << now.reach << "\n"


class TMehrotraSolver(TQpSolverBase):
    """Mehrotra's predictor and corrector: ``TMehrotraSolver(qp, data, verbose)``."""

    classname = "TMehrotraSolver"
    _method = quadprog.Mehrotra


class TGondzioSolver(TQpSolverBase):
    """Gondzio's method, which corrects a step again while that makes it longer."""

    classname = "TGondzioSolver"
    _method = quadprog.Gondzio

    def _tell(self, now: quadprog.Progress) -> None:
        super()._tell(now)
        if now.stage == 2:
            cout << " *** sigma = " << now.centring << "\n**** Entering the correction loop ****\n"

    def _tell_step(self, now: quadprog.Progress) -> None:
        cout << " Number of Corrections = " << now.corrections << " alpha = " << now.reach << "\n"
