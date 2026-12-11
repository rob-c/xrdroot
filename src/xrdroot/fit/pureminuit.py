"""iminuit's ``Minuit`` surface, answered by the pure-Python Minuit2 in ``iminuit2``.

Every fit xrdroot does goes through this module, so the shape here is iminuit's,
member for member, because that is what :mod:`.minuit` and RooFit's minimiser
were written against: ``Minuit(fcn, x0, name=...)``, ``.errordef``, ``.tol``,
``.strategy``, ``.limits``, ``.fixed``, ``.errors``, then ``.migrad()``,
``.hesse()``, ``.minos()`` and the reads ``.values``, ``.errors``,
``.covariance``, ``.fval``, ``.valid``, ``.fmin``, ``.merrors``, ``.nfcn``.

What sits underneath is ``iminuit2``'s object model - ``MnUserParameters``,
``MnMigrad``, ``MnHesse``, ``MnMinos``, ``MnContours`` - so no compiled
extension is loaded and no C++ Minuit2 is called. Two conversions are worth
knowing about:

* ``errordef`` is not a Minuit2 setting but a scale on the result. Minuit2's
  covariance is ``2 H^-1`` in units where a one-sigma rise is ``1``; iminuit
  multiplies by ``errordef``, so the covariance is scaled here and the errors
  take its square root. MINOS returns parameter *values*; iminuit's ``merrors``
  are offsets from the minimum, so the value is subtracted and the offset is
  scaled the same way.
* ``.nfcn`` counts MIGRAD's own calls, as ROOT's ``NCalls`` does, so it is
  captured before any Hessian is computed.
"""

from __future__ import annotations

import math
from typing import Any, ClassVar

import numpy as np

from ..errors import UnsupportedFeatureError

__all__ = [
    "Merror",
    "Minuit",
    "MnPrint",
    "UnsupportedFeatureError",
    "__version__",
    "minimize_compat",
    "normalize",
]
# ``MnContours`` is deliberately absent: it is the engine's own class, fetched through
# ``__getattr__``, so listing it here would name something this module does not define.

#: What iminuit reports as its version; xrdroot's answer is its own engine.
__version__ = "0.0.0+xrdroot"


def normalize(module: Any, names: tuple[str, ...]) -> Any:
    """The engine module's own exports, refused when it is not a Minuit2 one."""
    missing = [name for name in ("MnMigrad", "MnUserParameters") if not hasattr(module, name)]
    if missing:
        raise UnsupportedFeatureError(
            f"{module.__name__} answers for Minuit2 but does not provide "
            f"{', '.join(missing)}; xrdroot's fits need a pure-Python Minuit2 "
            "such as ``pyminuit.minuit2``: pip install pyminuit.minuit2."
        )
    return module


class MnPrint:
    """Minuit2's own diagnostics, as far as a session can raise them.

    iminuit exposes ``MnPrint.global_level`` and prints ``W <where> <text>``
    lines on standard output; :func:`xrdroot.fit.minuit.minuit_messages` turns
    those into ROOT's ``Warning in <Minuit2>:`` lines. The engine here has no
    print level of its own, so the level is recorded and nothing is printed:
    a fit that asks for Minuit2's warnings gets ROOT's silence, which is what
    Minuit2 does at the level a session starts in.
    """

    #: 0 quiet, 1 warnings, 2 the trace of the minimisation.
    global_level: ClassVar[int] = 0

    @classmethod
    def set_level(cls, level: int) -> None:
        """``MnPrint::SetLevel``."""
        cls.global_level = int(level)

    @classmethod
    def set_show(cls) -> None:
        """``MnPrint::SetShow``: warnings on."""
        cls.global_level = max(cls.global_level, 1)

    @classmethod
    def set_hide(cls) -> None:
        """``MnPrint::SetHide``: warnings off."""
        cls.global_level = 0


class Merror:
    """One parameter's MINOS interval: the offsets either side of the minimum."""

    __slots__ = ("is_valid", "lower", "upper")

    def __init__(self, lower: float, upper: float, is_valid: bool = True) -> None:
        self.lower, self.upper, self.is_valid = float(lower), float(upper), bool(is_valid)

    def __repr__(self) -> str:
        return f"Merror(lower={self.lower!r}, upper={self.upper!r}, is_valid={self.is_valid!r})"


class _FMin:
    """``fmin``: the flags ``Minuit2Minimizer::ExamineMinimum`` and ``Hesse`` read."""

    _src: Any
    edm: float
    fval: float
    has_covariance: bool
    has_made_posdef_covar: bool
    has_posdef_covar: bool
    has_reached_call_limit: bool
    hesse_failed: bool
    is_above_max_edm: bool
    is_valid: bool
    ncalls: int
    niterations: int

    __slots__ = (
        "_src",
        "edm",
        "fval",
        "has_covariance",
        "has_made_posdef_covar",
        "has_posdef_covar",
        "has_reached_call_limit",
        "hesse_failed",
        "is_above_max_edm",
        "is_valid",
        "ncalls",
        "niterations",
    )

    def __init__(self, **fields: Any) -> None:
        for name in self.__slots__:
            setattr(self, name, fields[name])


class Minuit:
    """iminuit's ``Minuit``, over ``iminuit2``'s ``MnMigrad``/``MnHesse``/``MnMinos``."""

    def __init__(self, fcn: Any, x0: Any, *, name: Any = None, grad: Any = None,
                 errordef: float = 1.0) -> None:  # fmt: skip
        self._engine = _engine()
        start = [float(value) for value in np.asarray(x0, dtype=np.float64).ravel()]
        self._names = (
            tuple(name) if name is not None else tuple(f"x{index}" for index in range(len(start)))
        )
        if len(self._names) != len(start):
            raise UnsupportedFeatureError(
                f"Minuit was given {len(start)} starting values but {len(self._names)} names; "
                "they name the same parameters, so the counts must match."
            )
        self._params = self._engine.MnUserParameters()
        for label, value in zip(self._names, start, strict=True):
            self._params.Add(label, value, 0.1)
        #: The step each parameter is differentiated with. It is kept apart from the working
        #: errors because a HESSE that used the errors of the previous one would compound them.
        self._steps = dict.fromkeys(self._names, 0.1)
        self._user = fcn
        self._grad = grad
        self._up = float(errordef)
        self.tol = 0.1
        self.strategy = 1
        self.print_level = 0
        self.precision: float | None = None
        self._state: Any = self._engine.MnUserParameterState(self._params)
        self._cov: np.ndarray[Any, Any] | None = None
        self._fmin2: Any = None
        self._nfcn = 0
        self._valid = False
        self._merrors: dict[str, Merror] = {}

    # -- the function as the engine calls it -----------------------------------

    def _fcn(self, values: Any) -> float:
        """The user's function, on a NumPy array, as iminuit hands it over."""
        return float(self._user(np.asarray(values, dtype=np.float64)))

    # -- configuration, iminuit's names ---------------------------------------

    @property
    def errordef(self) -> float:
        """The rise in the function that counts as one standard deviation."""
        return self._up

    @errordef.setter
    def errordef(self, up: float) -> None:
        self._up = float(up)

    @property
    def up(self) -> float:
        """iminuit's other name for :attr:`errordef`."""
        return self._up

    @up.setter
    def up(self, value: float) -> None:
        self._up = float(value)

    @property
    def names(self) -> tuple[str, ...]:
        """The parameter names, in order."""
        return self._names

    @property
    def values(self) -> np.ndarray[Any, Any]:
        """The parameters where the last minimum put them."""
        return np.asarray(
            [parameter.value for parameter in self._params.Params()], dtype=np.float64
        )

    @values.setter
    def values(self, found: Any) -> None:
        found = [float(value) for value in np.asarray(found, dtype=np.float64).ravel()]
        self._params.SetValues(found)

    @property
    def errors(self) -> np.ndarray[Any, Any]:
        """Each parameter's error, as the last HESSE left it, scaled by ``errordef``.

        The engine's error is ``sqrt(diag(2 H^-1))`` in units where a one-sigma rise is 1;
        iminuit reports it at the caller's ``errordef``, which scales the variance linearly,
        so the error scales by its square root.
        """
        scale = math.sqrt(self._up)
        return np.asarray(
            [scale * parameter.error for parameter in self._params.Params()], dtype=np.float64
        )

    @errors.setter
    def errors(self, steps: Any) -> None:
        steps = np.asarray(steps, dtype=np.float64).ravel()
        for label, step in zip(self._names, steps, strict=True):
            self._steps[label] = max(float(step), 1e-12)
            self._params.SetError(label, self._steps[label])

    @property
    def limits(self) -> list[tuple[float, float]]:
        """One ``(low, high)`` per parameter, infinite for none."""
        return [
            (parameter.LowerLimit(), parameter.UpperLimit()) for parameter in self._params.Params()
        ]

    @limits.setter
    def limits(self, pairs: Any) -> None:
        for label, pair in zip(self._names, pairs, strict=True):
            pair = pair if pair is not None else (-math.inf, math.inf)
            low, high = float(pair[0]), float(pair[1])
            self._params.SetLimits(label, low, high)

    @property
    def fixed(self) -> list[bool]:
        """Whether each parameter is held at its value."""
        return [bool(parameter.IsFixed()) for parameter in self._params.Params()]

    @fixed.setter
    def fixed(self, flags: Any) -> None:
        for label, flag in zip(self._names, flags, strict=True):
            self._params.Fix(label) if flag else self._params.Release(label)

    @property
    def tolerances(self) -> float:
        """RooFit's name for the EDM goal, which is iminuit's ``tol``."""
        return float(self.tol)

    @tolerances.setter
    def tolerances(self, value: float) -> None:
        self.tol = float(value)

    # -- the minimisations -----------------------------------------------------

    def _value(self) -> float:
        """``fval`` as a number: a minimisation has run, so there is always one."""
        assert self._fmin2 is not None
        return float(self._fmin2.FVal())

    def migrad(self, ncall: int | None = None, iterate: int = 5,
               use_simplex: bool = True) -> Minuit:  # fmt: skip
        """MIGRAD, then a HESSIAN for the covariance, as iminuit's ``migrad`` does.

        A minimisation that ended worse than it started is run again from the start behind a
        SIMPLEX. Minuit2's ``IsValid`` is EDM's opinion and can be satisfied by a step that
        left the valley altogether - a two-dimensional Gaussian's amplitude ran to ``-3e6``
        with the flag set - so the function's own value is checked as well, which is what
        ``Minuit2Minimizer::Minimize``'s retry does when the first MIGRAD comes back invalid.
        """
        start = self.values.copy()
        before = self._fcn(start)
        if use_simplex:
            self._engine.MnSimplex(self._fcn, self._params, self.strategy, self.tol)()
        found = self._engine.MnMigrad(self._fcn, self._params, self.strategy, self.tol)()
        self._took(found)
        # iminuit's ``iterate``: MIGRAD again from where it stopped, while it is still finding
        # something. One pass walks a hostile landscape slowly - a two-dimensional Gaussian
        # started a million times too high was still 1e4 above its minimum after one - so the
        # passes are what turn a convergent rate into a converged answer.
        for _ in range(max(int(iterate), 1) - 1):
            previous = self._value()
            found = self._engine.MnMigrad(self._fcn, self._params, self.strategy, self.tol)()
            self._took(found)
            if previous - self._value() <= 1e-10 * max(abs(previous), 1.0):
                break
        if not self._valid or (self.fval is not None and self.fval > before):
            self.values = start
            self._engine.MnSimplex(self._fcn, self._params, self.strategy, self.tol)()
            found = self._engine.MnMigrad(self._fcn, self._params, self.strategy, self.tol)()
            self._took(found)
        if self._valid:
            self.hesse()
        return self

    def simplex(self) -> Minuit:
        """The simplex only, as iminuit's ``simplex``."""
        self._took(self._engine.MnSimplex(self._fcn, self._params, self.strategy, self.tol)())
        return self

    def scan(self, points: int = 41) -> Minuit:
        """A scan over each parameter, as iminuit's ``scan``."""
        self._took(self._engine.MnScan(self._fcn, self._params, self.strategy, self.tol)(points))
        return self

    def hesse(self) -> Minuit:
        """The covariance from the Hessian at the current point.

        The Hessian is taken here, with a five-point rule on the diagonal and four points
        off it, rather than through the engine's ``MnHesse``: that one differentiates with
        each parameter's error as its step, so a second HESSE compounds the first, and in a
        flat direction the difference of two large numbers cancels (a Gaussian's width came
        back as 0.0048 where ROOT gives 1.1). The step is a thousandth of the parameter,
        which is small enough to be a derivative and large enough not to cancel. Fixed
        parameters keep a zero row and column, as Minuit2 leaves them.
        """
        values = self.values
        free = [index for index, fixed in enumerate(self.fixed) if not fixed]
        covariance = np.zeros((len(values), len(values)))
        if free:
            hessian = self._hessian(values)[np.ix_(free, free)]
            covariance[np.ix_(free, free)] = 2.0 * _inverted(hessian)
        self._cov, self._state = covariance, self._engine.MnUserParameterState(self._params)
        for index, label in enumerate(self._names):
            self._params.SetError(label, max(math.sqrt(abs(covariance[index][index])), 1e-12))
        return self

    def _hessian(self, values: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
        """Second derivatives of the function at ``values``, by finite differences."""
        size = len(values)
        made = np.zeros((size, size))
        for row in range(size):
            step = max(1e-3, 1e-3 * abs(values[row]))
            made[row][row] = self._curvature(values, row, step)
            for column in range(row + 1, size):
                other = max(1e-3, 1e-3 * abs(values[column]))
                mixed = self._mixed(values, row, column, step, other)
                made[row][column] = made[column][row] = mixed
        return made

    def _curvature(self, values: np.ndarray[Any, Any], row: int, step: float) -> float:
        """``f''`` from five equally spaced points, which cancels to fourth order."""
        raised, lowered = values.copy(), values.copy()
        raised[row] += step
        lowered[row] -= step
        twice_up, twice_down = values.copy(), values.copy()
        twice_up[row] += 2 * step
        twice_down[row] -= 2 * step
        centre = self._fcn(values)
        return float(
            (-self._fcn(twice_up) + 16 * self._fcn(raised) - 30 * centre
             + 16 * self._fcn(lowered) - self._fcn(twice_down)) / (12 * step * step)
        )  # fmt: skip

    def _mixed(self, values: np.ndarray[Any, Any], row: int, column: int, step: float,
               other: float) -> float:  # fmt: skip
        """``d^2f/dx dy`` from the four corners of a rectangle."""
        corners = []
        for first, second in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            moved = values.copy()
            moved[row] += first * step
            moved[column] += second * other
            corners.append(self._fcn(moved))
        return float((corners[0] - corners[1] - corners[2] + corners[3]) / (4 * step * other))

    def minos(self, name: str | None = None, ncall: int | None = None) -> Minuit:
        """MINOS for one parameter, or for every free one."""
        wanted = [name] if name is not None else [
            label for label, fixed in zip(self._names, self.fixed, strict=True) if not fixed
        ]
        for label in wanted:
            found = self._engine.MnMinos(label, self._fcn, self._state, self.tol)(ncall or 0)
            (low, _), (high, _) = found
            centre = self._params.Value(label)
            scale = math.sqrt(self._up)
            self._merrors[label] = Merror(scale * (low - centre), scale * (high - centre))
        return self

    def _took(self, found: Any) -> None:
        """Adopt a ``FunctionMinimum``: values, the call count, and the covariance."""
        self._fmin2 = found
        self._valid = bool(found.IsValid())
        self._nfcn = int(found.NCalls())
        self._state = found.UserState()
        self._adopt(self._state)

    def _adopt(self, state: Any) -> None:
        """Take the parameters and covariance out of a state the engine returned."""
        for parameter in state.Params():
            self._params.SetValue(parameter.name, parameter.value)
            self._params.SetError(parameter.name, max(float(parameter.error), 1e-12))

    # -- what a caller reads afterwards ---------------------------------------

    @property
    def fval(self) -> float | None:
        """The function at the minimum."""
        return None if self._fmin2 is None else float(self._fmin2.FVal())

    @property
    def nfcn(self) -> int:
        """MIGRAD's own call count, as ROOT's ``NCalls``."""
        return self._nfcn

    @property
    def valid(self) -> bool:
        """Whether the descent reached Minuit's EDM."""
        return self._valid

    @property
    def covariance(self) -> np.ndarray[Any, Any] | None:
        """The covariance at the minimum, scaled by ``errordef``; ``None`` before one exists."""
        if self._cov is None:
            return None
        return self._cov * self._up

    @property
    def merrors(self) -> dict[str, Merror]:
        """The MINOS intervals found so far, by parameter name."""
        return self._merrors

    @property
    def fmin(self) -> _FMin:
        """The flags the minimiser's status is read from."""
        has = self._cov is not None and bool(self._cov.any())
        edm = 0.0 if self._fmin2 is None else float(self._fmin2.Edm())
        return _FMin(
            _src=self._state,
            edm=edm,
            fval=0.0 if self._fmin2 is None else float(self._fmin2.FVal()),
            has_covariance=has,
            has_made_posdef_covar=False,
            has_posdef_covar=has or not self._valid,
            has_reached_call_limit=False,
            hesse_failed=not has and self._valid,
            is_above_max_edm=bool(self._valid and edm > float(self.tol)),
            is_valid=self._valid,
            ncalls=self._nfcn,
            niterations=0 if self._fmin2 is None else int(self._fmin2.NIterations()),
        )


def _inverted(matrix: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """``matrix`` inverted, or its pseudo-inverse when it is singular (a flat direction)."""
    try:
        return np.linalg.inv(matrix)
    except np.linalg.LinAlgError:
        return np.linalg.pinv(matrix)


def _engine() -> Any:
    """The pure-Python Minuit2 behind the facade, or a refusal naming the package."""
    from . import backends

    return normalize(backends.require("minuit2"), ("MnMigrad",))


#: Contours, straight from the engine: the facade has no contour of its own.
def __getattr__(name: str) -> Any:
    """``MnContours`` and friends come from the engine module, not from here."""
    if name == "MnContours":
        return _engine().MnContours
    raise AttributeError(name)


def minimize_compat(*args: Any, **kwargs: Any) -> Minuit:
    """``iminuit.minimize``, for callers that use it instead of ``Minuit``."""
    fcn, x0 = args[0], args[1]
    found = Minuit(fcn, x0, **kwargs)
    return found.migrad()
