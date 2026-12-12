"""``TMinuit`` and ``gMinuit``: Minuit under ROOT's names, over :mod:`pyminuit.program`.

Minuit is a program that takes commands, and ROOT's class is the C++ it was turned into: a
macro defines parameters, gives it ``MIGRAD`` and reads the numbers back through references.
The engine is that program step for step; here are ROOT's spellings of it, the function as ROOT
calls it - ``fcn(npar, gin, f, par, iflag)``, which writes its value through ``f`` - and
``gMinuit``, which is whichever ``TMinuit`` was made last, a fit's own among them.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
from pyminuit.program import UNDEFINED, Driver, Program
from pyminuit.program.printing import error_matrix, results

from ...cppstd.buffers import CharBuffer, text_into
from ...cppstd.cells import Cell
from .messages import message
from .objects import TNamed
from .refs import load, store
from .strings import TString

__all__ = ["TMinuit", "gMinuit"]

#: The ``TMinuit`` made last, which ``gMinuit`` stands for; none until there is one.
LAST: dict[str, Any] = {"minuit": None}

#: The least number of points a contour is a graph of.
FEWEST = 4


def give(target: Any, value: Any) -> None:
    """Put ``value`` where a reference points, and nowhere for a bare number or nothing."""
    if target is not None and not isinstance(target, (int, float, str)):
        store(target, value)


def give_name(target: Any, name: str) -> None:
    """A name into a ``TString``, a ``char`` array or a reference to either's variable."""
    if isinstance(target, TString):
        target.assign(name)
    elif isinstance(target, CharBuffer):
        text_into(target, name)
    else:
        give(target, name)


def numbers(held: Any, count: int) -> list[float]:
    """The first ``count`` numbers of a C array, or of what ``&x`` points at."""
    if not count or held is None:
        return []
    if hasattr(held, "__getitem__"):
        return [float(held[at]) for at in range(int(count))]
    return [float(load(held))]


#: ``TMinuit``'s public members and what each is of the program's.
MEMBERS: dict[str, Callable[[Any], Any]] = {
    "fAmin": lambda program: program.amin,
    "fEDM": lambda program: program.edm,
    "fUp": lambda program: program.up,
    "fNpar": lambda program: program.npar,
    "fNu": lambda program: len(program.u),
    "fNfcn": lambda program: program.calls,
    "fU": lambda program: program.u,
    "fWerr": lambda program: program.werr,
    "fErp": lambda program: program.erp,
    "fErn": lambda program: program.ern,
    "fGlobcc": lambda program: program.globcc,
    "fCstatu": lambda program: program.status,
    "fUndefi": lambda program: float(UNDEFINED),
}


class TMinuit(TNamed):
    """``TMinuit``: Minuit, with its parameters, its commands and its printout."""

    CLASS_TITLE = "The MINUIT minimisation package"

    def __init__(self, maxpar: int = 25) -> None:
        super().__init__("MINUIT", "The Minimization package")
        self._program = Program(self._value, room=int(maxpar))
        self._fcn: Any = None
        self._status, self._iterations = 0, 500
        self._object: Any = None
        LAST["minuit"] = self

    def __getattr__(self, name: str) -> Any:
        reader = MEMBERS.get(name)
        if reader is None:
            raise AttributeError(f"ROOT's TMinuit has {name}, or it does not exist; it is not here")
        return reader(self._program)

    # -- the function ------------------------------------------------------------------

    def _value(self, npar: int, gradient: list[float], values: list[float], flag: int) -> float:
        """The function as ROOT calls it, which is nothing at all where none was given.

        Its value comes back through ``f``; a Python function may return it instead.
        """
        if self._fcn is None:
            return 0.0
        into = Cell(0.0, "double")
        back = self._fcn(npar, gradient, into, np.asarray(values, dtype=np.float64), flag)
        return float(into.value if back is None else back)

    def SetFCN(self, fcn: Any) -> None:
        """The function minimised: ``fcn(npar, gin, f, par, iflag)``."""
        self._fcn, self._program.fcn = fcn, self._value

    def Eval(self, npar: int, grad: Any, fval: Any, par: Any, flag: int) -> int:
        """``Eval``: the function at ``par``, put into ``fval``."""
        if self._fcn is not None:
            give(fval, self._value(npar, grad, par, flag))
        return 0

    # -- commands ------------------------------------------------------------------------

    def Command(self, command: Any) -> int:
        """A command as a line of text; 0 when it was understood and worked."""
        return self._program.command(str(command))

    def mnexcm(self, command: Any, plist: Any, llist: int, ierflg: Any = None) -> None:
        """A command with its first ``llist`` numbers, its error flag put into ``ierflg``."""
        give(ierflg, self._program.execute(str(command), numbers(plist, int(llist))))

    def mncomd(self, crdbin: Any, icondn: Any = None) -> None:
        """``mncomd``: :meth:`Command`, its answer put into ``icondn``."""
        give(icondn, self.Command(crdbin))

    def mncler(self) -> None:
        """``mncler``: every parameter forgotten."""
        self._program.clear()

    def Migrad(self) -> int:
        """``MIGRAD`` with its own limits."""
        return self._program.execute("MIGRAD")

    def FixParameter(self, parNo: int) -> int:
        """A parameter held where it is."""
        return self._program.execute("FIX", [int(parNo) + 1])

    def Release(self, parNo: int) -> int:
        """A fixed parameter let go again."""
        return self._program.execute("RELEASE", [int(parNo) + 1])

    def SetErrorDef(self, up: float) -> int:
        """How far above its minimum the function is at one standard deviation."""
        return self._program.execute("SET ERRDEF", [float(up)])

    def SetPrintLevel(self, printLevel: int = 0) -> int:
        """-1 for no output at all, 0 for a little, 1 for the usual and 3 for everything."""
        answer = self._program.execute("SET PRINT", [int(printLevel)])
        if printLevel <= -1:
            self._program.execute("SET NOWarnings")
        return answer

    def SetMaxIterations(self, maxiter: int = 500) -> None:
        """Kept and given back: Minuit's own commands say how many calls they may make."""
        self._iterations = int(maxiter)

    def GetMaxIterations(self) -> int:
        return self._iterations

    # -- parameters ------------------------------------------------------------------------

    def DefineParameter(self, parNo: int, name: Any, initVal: float, initErr: float,
                        lowerLimit: float, upperLimit: float) -> int:  # fmt: skip
        """A parameter, numbered from nothing; 1 where the definition is refused."""
        start, limits = (float(initVal), float(initErr)), (float(lowerLimit), float(upperLimit))
        return self._program.define(int(parNo), str(name), *start, *limits)

    def mnparm(self, k: int, cnamj: Any, uk: float, wk: float, a: float, b: float,
               ierflg: Any = None) -> None:  # fmt: skip
        """``mnparm``: :meth:`DefineParameter`, its answer put into ``ierflg``."""
        give(ierflg, self.DefineParameter(k, cnamj, uk, wk, a, b))

    def mnpout(self, iuext: int, chnam: Any, val: Any, err: Any, xlolim: Any, xuplim: Any,
               iuint: Any = None) -> int:  # fmt: skip
        """A parameter's name, value, error and limits, and its number among the free ones.

        That number, counted from one, is 0 for a fixed parameter and -1 for none; it is the
        answer too, as it is ``GetParameter``'s.
        """
        program, at = self._program, int(iuext)
        name, value, error, low, high, inside = "undefined", 0.0, 0.0, 0.0, 0.0, -1
        if 0 <= at < len(program.u) and program.kind[at] >= 0:
            name, inside = program.names[at], program.inside(at) + 1
            value, error = program.value(at)
            if program.kind[at] == 4:
                low, high = program.low[at], program.high[at]
        give_name(chnam, name)
        for target, held in zip((val, err, xlolim, xuplim, iuint),
                                (value, error, low, high, inside), strict=True):  # fmt: skip
            give(target, held)
        return inside

    def GetParameter(self, parNo: int, currentValue: Any, currentError: Any) -> int:
        """A parameter's value and error, put into the two references."""
        return self.mnpout(parNo, None, currentValue, currentError, None, None)

    def GetNumPars(self) -> int:
        return self._program.npar + len(self._program.fixed)

    def GetNumFreePars(self) -> int:
        return self._program.npar

    def GetNumFixedPars(self) -> int:
        return len(self._program.fixed)

    # -- what was found ----------------------------------------------------------------------

    def GetStatus(self) -> int:
        """What the last :meth:`Contour` ended with."""
        return self._status

    def mnstat(self, fmin: Any = None, fedm: Any = None, errdef: Any = None, npari: Any = None,
               nparx: Any = None, istat: Any = None) -> None:  # fmt: skip
        """The minimum, how near it is, the error definition, the parameters, and the matrix's
        status - 0 for none to 3 for an accurate one - each put into its reference."""
        program = self._program
        known = program.amin != UNDEFINED
        near = program.edm if known and program.edm != 123456 else program.up
        found = (program.amin if known else 0.0, near, program.up, program.npar,
                 len(program.u), program.covariance if known else 0)  # fmt: skip
        for target, value in zip((fmin, fedm, errdef, npari, nparx, istat), found, strict=True):
            give(target, value)

    def mnerrs(self, number: int, eplus: Any, eminus: Any, eparab: Any, gcc: Any) -> None:
        """A parameter's MINOS errors, its parabolic one and its global correlation."""
        found = self._program.minos_errors(int(number))
        for target, value in zip((eplus, eminus, eparab, gcc), found, strict=True):
            give(target, value)

    def mnemat(self, emat: Any, ndim: int) -> None:
        """The free parameters' error matrix, into the first rows of one of ``ndim`` by ``ndim``.

        Where Minuit has none yet, ``emat`` is left as it is.
        """
        program, size = self._program, int(ndim)
        if len(program.v) < program.npar:
            return
        rows = error_matrix(program, size, program.level)
        for i, row in enumerate(rows):
            for j, value in enumerate(row):
                emat[i * size + j] = value

    def mnprin(self, inkode: int, fval: float) -> None:
        """Minuit's table of the minimum, for a function's value of ``fval``."""
        results(self._program, int(inkode), float(fval))

    # -- graphs ----------------------------------------------------------------------------------

    def Contour(self, npoints: int = 10, pa1: int = 0, pa2: int = 1) -> Any:
        """A closed ``TGraph`` round the minimum in the plane of two parameters, or nothing.

        It is where the function, minimised again over the other parameters, has risen by
        :meth:`SetErrorDef`'s amount.
        """
        if npoints < FEWEST:
            self._status = 2
            return None
        found = self._program.contour_of(int(pa1), int(pa2), int(npoints))
        points = found or []
        if len(points) < FEWEST:
            message("Warning", "TMinuit::Contour",
                    "Cannot find more than 4 points, no TGraph returned")  # fmt: skip
            self._status = -1 if found is None else len(points) or 1
            return None
        if len(points) != npoints:
            message("Warning", "TMinuit::Contour", "Returning a TGraph with %d points only",
                    len(points))  # fmt: skip
        self._status = 0
        return _graph(*zip(*points, points[0], strict=True))

    def GetPlot(self) -> Any:
        """The last scan, as a ``TGraph``; nothing before one."""
        curve = self._program.curve
        return _graph(*curve) if curve else None

    def GetObjectFit(self) -> Any:
        return self._object

    def SetObjectFit(self, obj: Any) -> None:
        self._object = obj


def _graph(xs: Any, ys: Any) -> Any:
    from .graphs import TGraph

    return TGraph(len(xs), np.array(xs, dtype=np.float64), np.array(ys, dtype=np.float64))


class _Last:
    """``gMinuit``: the last ``TMinuit`` made, whenever it is asked; false when there is none."""

    def __getattr__(self, name: str) -> Any:
        if LAST["minuit"] is None:
            raise AttributeError(f"gMinuit is null - no TMinuit was made yet - so has no {name}")
        return getattr(LAST["minuit"], name)

    def __bool__(self) -> bool:
        return LAST["minuit"] is not None

    def __eq__(self, other: object) -> bool:
        return LAST["minuit"] is other

    def __hash__(self) -> int:
        return id(self)

    def __repr__(self) -> str:
        return repr(LAST["minuit"])


#: The global ``gMinuit``.
gMinuit: Any = _Last()


def _fits_own(room: int) -> Program:
    """The program of a fit, which is a ``TMinuit``'s and so what ``gMinuit`` is after it."""
    return TMinuit(room)._program


Driver.make = staticmethod(_fits_own)
