"""The value types of ``ROOT::Minuit2``: the numbers a minimiser passes around.

``minuit2`` answers what a script meets first - ``FCNBase``, ``MnUserParameters``, ``MnMigrad``,
``MnHesse``. What a Fumili program, a ``Minuit2Minimizer`` user or a trace object meets next is
here: ``LAVector`` and ``LASymMatrix`` (Minuit2's own storage), ``FunctionGradient``,
``MinimumParameters``/``State``/``Seed``/``Error``, ``MnCross``, the parabola the line search
fits, the three parameter transformations, and the small helpers - ``MnCovarianceSqueeze``,
``MnPosDef``, ``MnGlobalCorrelationCoeff``, ``MnEigen`` - that operate on their matrices.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

__all__ = [
    "BFGSMinimizerType",
    "DeleteAssignment",
    "DerivatorElement",
    "FunctionGradient",
    "LASymMatrix",
    "LAVector",
    "MinimumError",
    "MinimumParameters",
    "MinimumSeed",
    "MinimumState",
    "MnCovarianceSqueeze",
    "MnCross",
    "MnEigen",
    "MnGlobalCorrelationCoeff",
    "MnParabola",
    "MnParabolaFactory",
    "MnPoint",
    "MnPosDef",
    "SimplexParameters",
    "SinParameterTransformation",
    "SqrtLowParameterTransformation",
    "SqrtUpParameterTransformation",
    "StackAllocator",
    "StackAllocatorHolder",
    "StackError",
    "StackOverflow",
    "sym",
    "vec",
]


class _Marker:
    """A type Minuit2 uses only as a name: an exception, a tag or a truncation helper."""

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class StackError(RuntimeError):
    """``StackError``: the exception a stack allocator raises on misuse."""

    def what(self) -> str:
        """``what()``: what the exception says."""
        return str(self)

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class StackOverflow(StackError):
    """``StackOverflow``: the one it raises when the stack is full."""


class DeleteAssignment(_Marker):
    """``DeleteAssignment``: the tag that makes an assignment invalid."""


class DerivatorElement(_Marker):
    """``DerivatorElement``: one element of a numerical derivative."""


class BFGSMinimizerType(_Marker):
    """``BFGSMinimizerType``: the tag that names Minuit2's variable-metric minimiser."""


class _Array:
    """The flat number storage both of Minuit2's matrix types are built on."""

    def __init__(self, values: Any = None) -> None:
        self._values = [float(value) for value in values] if values is not None else []

    def size(self) -> int:
        """``size()``: how many numbers are stored."""
        return len(self._values)

    def Data(self) -> list[float]:
        """``Data()``: the numbers themselves."""
        return self._values

    def __len__(self) -> int:
        return len(self._values)

    def __iter__(self) -> Any:
        return iter(self._values)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Array) and self._values == other._values

    def __iadd__(self, other: Any) -> Any:
        self._values = [a + b for a, b in zip(self._values, other, strict=False)]
        return self

    def __isub__(self, other: Any) -> Any:
        self._values = [a - b for a, b in zip(self._values, other, strict=False)]
        return self

    def __imul__(self, other: Any) -> Any:
        self._values = [a * b for a, b in zip(self._values, other, strict=False)]
        return self

    def _assign(self, other: Any) -> Any:
        self._values = list(other)
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""

    def __repr__(self) -> str:
        return f"<ROOT::Minuit2::{type(self).__name__} {self._values}>"


class LAVector(_Array):
    """``LAVector``: Minuit2's dense vector of numbers."""

    def __call__(self, at: Any) -> float:
        """``operator()(i)``: one element."""
        return self._values[int(at)]

    def __getitem__(self, at: Any) -> float:
        return self._values[int(at)]


class LASymMatrix(_Array):
    """``LASymMatrix``: a symmetric matrix kept by its upper triangle, as Minuit2 keeps it."""

    #: The matrix's order, which the triangle's length follows from.
    _n: int = 0

    def __init__(self, values: Any = None, size: Any = None) -> None:
        if isinstance(values, LASymMatrix):
            self._n = values._n
            super().__init__(values.Data())
            return
        if size:
            self._n = int(size)
        elif isinstance(values, int):
            self._n = int(values)
        elif values and isinstance(values[0], (list, tuple, np.ndarray)):
            self._n = len(values)
        else:
            self._n = 0
        if isinstance(values, int) or values is None:
            super().__init__([0.0] * (self._n * (self._n + 1) // 2))
        else:
            super().__init__(_triangle(values))

    def Nrow(self) -> int:
        """``Nrow()``: the matrix's order."""
        order: int = self._n
        return order

    Ncol = Nrow

    def _offset(self, row: int, column: int) -> int:
        """Where an element sits: row by row from the diagonal, which is how Minuit2 stores it."""
        low, high = sorted((int(row), int(column)))
        return low * (2 * self._n - low + 1) // 2 + (high - low)

    def __call__(self, row: Any, column: Any) -> float:
        """``operator()(i, j)``: one element, from the triangle."""
        return self._values[self._offset(row, column)]

    def __setitem__(self, cell: tuple[int, int], value: Any) -> None:
        self._values[self._offset(*cell)] = float(value)

    def Dense(self) -> Any:
        """The matrix written out, which the inverse and the eigenvalues need."""
        return np.array([[self(row, column) for column in range(self._n)]
                         for row in range(self._n)])  # fmt: skip

    def Invert(self) -> bool:
        """``Invert()``: the inverse, in place; false when the matrix is singular."""
        if self._n == 0:
            return False
        try:
            inverse = np.linalg.inv(self.Dense())
        except np.linalg.LinAlgError:
            return False
        self._values = _triangle_of(inverse)
        return True

    InvertSymmetric = Invert


def _triangle(values: Any) -> list[float]:
    """A matrix's numbers, from a flat upper triangle or from nested rows."""
    rows = list(values)
    if rows and isinstance(rows[0], (list, tuple, np.ndarray)):
        size = len(rows)
        return [float(rows[row][column]) for row in range(size) for column in range(row, size)]
    return [float(value) for value in rows]


def _triangle_of(matrix: Any) -> list[float]:
    """The upper triangle of a dense matrix, row by row."""
    size = matrix.shape[0]
    return [float(matrix[row, column]) for row in range(size) for column in range(row, size)]


vec = LAVector


def sym(values: Any = None, size: Any = None) -> LASymMatrix:
    """``Minuit2::sym(...)``: a symmetric matrix of those numbers."""
    return values if isinstance(values, LASymMatrix) else LASymMatrix(values, size)


class MnPoint:
    """``MnPoint``: a point of a parabola, ``(x, y)``."""

    def __init__(self, x: Any = 0.0, y: Any = 0.0) -> None:
        self._x, self._y = float(x), float(y)

    def X(self) -> float:
        """``X()``: the abscissa."""
        return self._x

    def Y(self) -> float:
        """``Y()``: the ordinate."""
        return self._y

    def _assign(self, other: Any) -> Any:
        self._x, self._y = other._x, other._y
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class MnParabola:
    """``MnParabola``: ``a + b x + c x^2``, the parabola Minuit's line search fits."""

    def __init__(self, a: Any = 0.0, b: Any = 0.0, c: Any = 0.0) -> None:
        self._a, self._b, self._c = float(a), float(b), float(c)

    def A(self) -> float:
        """``A()``: the constant term."""
        return self._a

    def B(self) -> float:
        """``B()``: the linear coefficient."""
        return self._b

    def C(self) -> float:
        """``C()``: the quadratic coefficient."""
        return self._c

    def Y(self, x: Any) -> float:
        """``Y(x)``: the parabola at ``x``."""
        return self._a + self._b * float(x) + self._c * float(x) ** 2

    def __call__(self, x: Any) -> float:
        return self.Y(x)

    def Min(self) -> float:
        """``Min()``: where the minimum is, or zero for a straight line."""
        return -self._b / (2 * self._c) if self._c else 0.0

    def YMin(self) -> float:
        """``YMin()``: its value there."""
        return self.Y(self.Min())

    def _assign(self, other: Any) -> Any:
        self._a, self._b, self._c = other._a, other._b, other._c
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class MnParabolaFactory:
    """``MnParabolaFactory``: the parabola through three points, as Minuit's line search fits it."""

    def __call__(self, first: Any = None, second: Any = None,
                 third: Any = None) -> MnParabola:  # fmt: skip
        """``operator()(p1, p2, p3)``: that parabola, or an empty one for fewer points."""
        if second is None:
            return MnParabola()
        if third is None:
            return MnParabola(first, second, 0.0)
        return _through(first, second, third)

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


def _through(first: Any, second: Any, third: Any) -> MnParabola:
    """The parabola through three ``MnPoint``s, by solving for its coefficients."""
    points = [(first.X(), first.Y()), (second.X(), second.Y()), (third.X(), third.Y())]
    abscissae = [point[0] for point in points]
    if len(set(abscissae)) < 3:
        return MnParabola()
    system = np.array([[1.0, x, x * x] for x in abscissae])
    ordinates = np.array([y for _, y in points])
    a, b, c = np.linalg.solve(system, ordinates)
    return MnParabola(float(a), float(b), float(c))


class FunctionGradient:
    """``FunctionGradient``: the gradient at a point, and the curvature along it."""

    def __init__(self, gradient: Any = None, g2: Any = None) -> None:
        self._vec = LAVector(gradient if gradient is not None else [])
        self._g2 = None if g2 is None else float(g2)
        self._step = LAVector([])

    def Vec(self) -> LAVector:
        """``Vec()``: the gradient's components."""
        return self._vec

    Grad = Vec

    def G2(self) -> Any:
        """``G2()``: the curvature along the gradient, or nothing when it is not known."""
        return self._g2

    def Gstep(self) -> LAVector:
        """``Gstep()``: the step each derivative was taken with."""
        return self._step

    def HasG2(self) -> bool:
        """``HasG2()``: whether the curvature is known."""
        return self._g2 is not None

    def IsAnalytical(self) -> bool:
        """``IsAnalytical()``: whether the components were given, not differenced."""
        return True

    def IsValid(self) -> bool:
        """``IsValid()``: whether there is a gradient at all."""
        return len(self._vec) > 0

    class Data(_Marker):
        """``FunctionGradient::Data``: what the object shares when it is copied."""

    def _assign(self, other: Any) -> Any:
        self._vec, self._g2, self._step = other._vec, other._g2, other._step
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class MinimumParameters:
    """``MinimumParameters``: a point the minimiser stopped at, and the EDM it reached."""

    def __init__(self, values: Any = None, fval: Any = 0.0, edm: Any = 0.0) -> None:
        self._vec = LAVector(values if values is not None else [])
        self._fval, self._edm = float(fval), float(edm)

    def Vec(self) -> LAVector:
        """``Vec()``: the parameters' values."""
        return self._vec

    def Dirin(self) -> LAVector:
        """``Dirin()``: the direction they last moved in, which this does not keep."""
        return LAVector([])

    def Fval(self) -> float:
        """``Fval()``: the function there."""
        return self._fval

    def Edm(self) -> float:
        """``Edm()``: the estimated distance to the minimum."""
        return self._edm

    def HasStepSize(self) -> bool:
        """``HasStepSize()``: whether a step size is known, which it is not here."""
        return False

    def IsValid(self) -> bool:
        """``IsValid()``: whether a point was stored."""
        return len(self._vec) > 0

    class Data(_Marker):
        """``MinimumParameters::Data``: what a copy shares."""

    def _assign(self, other: Any) -> Any:
        self._vec, self._fval, self._edm = other._vec, other._fval, other._edm
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class MinimumError:
    """``MinimumError``: the error matrix at a minimum, in Minuit's ``2 up H^-1`` units."""

    def __init__(self, inverse: Any = None, valid: Any = True) -> None:
        self._inverse = sym(inverse) if inverse is not None else LASymMatrix()
        self._valid = bool(valid)

    def InvHessian(self) -> LASymMatrix:
        """``InvHessian()``: the inverse Hessian it wraps."""
        return self._inverse

    def Matrix(self) -> LASymMatrix:
        """``Matrix()``: the covariance, which Minuit keeps as the same matrix scaled by ``up``."""
        return self._inverse

    def Hessian(self) -> LASymMatrix:
        """``Hessian()``: the Hessian itself, the inverse of what is stored."""
        made = LASymMatrix(self._inverse.Data(), self._inverse.Nrow())
        made.Invert()
        return made

    def Dcovar(self) -> float:
        """``Dcovar()``: the determinant of the covariance."""
        if not self._inverse.Nrow():
            return 0.0
        return float(np.linalg.det(self._inverse.Dense()))

    def IsValid(self) -> bool:
        """``IsValid()``: whether a usable error matrix was made."""
        return self._valid

    def IsPosDef(self) -> bool:
        """``IsPosDef()``: whether the covariance is positive definite."""
        if not self._inverse.Nrow():
            return False
        return bool(np.all(np.linalg.eigvalsh(self._inverse.Dense()) > 0))

    def IsAvailable(self) -> bool:
        """``IsAvailable()``: whether there is a matrix at all."""
        return self._inverse.Nrow() > 0

    def Nrow(self) -> int:
        """``Nrow()``: the matrix's order, which ROOT reads from ``InvHessian()``."""
        return self._inverse.Nrow()

    IsAccurate = IsAvailable
    IsMadePosDef = IsPosDef
    IsNotPosDef = IsValid
    InvertFailed = IsValid
    HesseFailed = IsValid
    HasReachedCallLimit = IsValid

    def GetStatus(self) -> int:
        """``GetStatus()``: Minuit2's status word for the error matrix."""
        return 0 if self.IsPosDef() else 1

    class Data(_Marker):
        """``MinimumError::Data``: what a copy shares."""

    def _assign(self, other: Any) -> Any:
        self._inverse, self._valid = other._inverse, other._valid
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class MinimumState:
    """``MinimumState``: the parameters, the error, the EDM and the call count of one step."""

    def __init__(self, parameters: Any = None, error: Any = None, edm: Any = 0.0,
                 nfcn: Any = 0) -> None:  # fmt: skip
        self._parameters = parameters if parameters is not None else MinimumParameters()
        self._error = error if error is not None else MinimumError()
        self._edm, self._nfcn = float(edm), int(nfcn)

    def Parameters(self) -> MinimumParameters:
        """``Parameters()``: the point."""
        return self._parameters

    def Error(self) -> MinimumError:
        """``Error()``: the error matrix."""
        return self._error

    def Edm(self) -> float:
        """``Edm()``: the estimated distance to the minimum."""
        return self._edm

    def NFcn(self) -> int:
        """``NFcn()``: how many function calls it took."""
        return self._nfcn

    def Fval(self) -> float:
        """``Fval()``: the function at the point."""
        return self._parameters.Fval()

    def Vec(self) -> LAVector:
        """``Vec()``: the point's values."""
        return self._parameters.Vec()

    def Gradient(self) -> FunctionGradient:
        """``Gradient()``: the gradient, which a ``MinimumState`` does not carry."""
        return FunctionGradient([])

    def IsValid(self) -> bool:
        """``IsValid()``: whether the point and the error are usable."""
        return self._parameters.IsValid() and self._error.IsValid()

    def HasParameters(self) -> bool:
        """``HasParameters()``: whether a point was stored."""
        return self._parameters.IsValid()

    def HasCovariance(self) -> bool:
        """``HasCovariance()``: whether an error matrix was stored."""
        return self._error.IsAvailable()

    def size(self) -> int:
        """``size()``: how many parameters the state has."""
        return len(self._parameters.Vec())

    class Data(_Marker):
        """``MinimumState::Data``: what a copy shares."""

    def _assign(self, other: Any) -> Any:
        self._parameters, self._error = other._parameters, other._error
        self._edm, self._nfcn = other._edm, other._nfcn
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class MinimumSeed:
    """``MinimumSeed``: what a seed generator hands the minimiser to start from."""

    def __init__(self, state: Any = None, transformation: Any = None,
                 valid: Any = True) -> None:  # fmt: skip
        self._state = state if state is not None else MinimumState()
        self._trafo = transformation
        self._valid = bool(valid)

    def State(self) -> MinimumState:
        """``State()``: the state the minimiser starts at."""
        return self._state

    def Trafo(self) -> Any:
        """``Trafo()``: the transformation the parameters were made with."""
        return self._trafo

    def Parameters(self) -> MinimumParameters:
        """``Parameters()``: the starting point."""
        return self._state.Parameters()

    def Error(self) -> MinimumError:
        """``Error()``: its error matrix."""
        return self._state.Error()

    def Gradient(self) -> FunctionGradient:
        """``Gradient()``: its gradient."""
        return self._state.Gradient()

    def Fval(self) -> float:
        """``Fval()``: the function there."""
        return self._state.Fval()

    def Edm(self) -> float:
        """``Edm()``: the EDM there."""
        return self._state.Edm()

    def NFcn(self) -> int:
        """``NFcn()``: how many calls it took."""
        return self._state.NFcn()

    def Precision(self) -> Any:
        """``Precision()``: the machine precision, which is a double's."""
        return float(np.finfo(np.float64).eps) * 4

    def IsValid(self) -> bool:
        """``IsValid()``: whether the seed is usable."""
        return self._valid and self._state.IsValid()

    class Data(_Marker):
        """``MinimumSeed::Data``: what a copy shares."""

    def _assign(self, other: Any) -> Any:
        self._state, self._trafo, self._valid = other._state, other._trafo, other._valid
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class MnCross:
    """``MnCross``: where a profile crossed a level, and what stopped the search."""

    class CrossFcnLimit(_Marker):
        """``CrossFcnLimit``: the search ran out of function calls."""

    class CrossNewMin(_Marker):
        """``CrossNewMin``: the search found a new minimum instead of a crossing."""

    class CrossParLimit(_Marker):
        """``CrossParLimit``: the search ran out of parameter range."""

    def __init__(self, point: Any = 0.0, state: Any = None, value: Any = 0.0,
                 valid: Any = False, at_limit: Any = False, nfcn: Any = 0) -> None:  # fmt: skip
        self._point, self._state, self._value = float(point), state, float(value)
        self._valid, self._at_limit, self._nfcn = bool(valid), bool(at_limit), int(nfcn)

    def Value(self) -> float:
        """``Value()``: the function's value where it crossed."""
        return self._value

    def State(self) -> Any:
        """``State()``: the state at the crossing."""
        return self._state

    def AtLimit(self) -> bool:
        """``AtLimit()``: whether a parameter limit stopped the search."""
        return self._at_limit

    def AtMaxFcn(self) -> bool:
        """``AtMaxFcn()``: whether the call limit stopped it."""
        return not self._valid and not self._at_limit

    def IsValid(self) -> bool:
        """``IsValid()``: whether a crossing was found."""
        return self._valid

    def NFcn(self) -> int:
        """``NFcn()``: how many calls the search took."""
        return self._nfcn

    def __call__(self) -> float:
        return self._point

    def _assign(self, other: Any) -> Any:
        self.__dict__.update(other.__dict__)
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class _Transformation:
    """``Minuit2::MinuitParameterTransformation``: a bounded parameter's mapping to R."""

    def Int2ext(self, internal: float, low: float, up: float) -> float:
        """``Int2ext(i, lo, up)``: the external value of an internal one."""
        raise NotImplementedError("a transformation maps one value to another")

    def Ext2int(self, external: float, low: float, up: float) -> float:
        """``Ext2int(x, lo, up)``: the internal value of an external one."""
        raise NotImplementedError("a transformation maps back")

    def DInt2Ext(self, internal: float, low: float, up: float) -> float:
        """``DInt2Ext(i, lo, up)``: the derivative of :meth:`Int2ext`."""
        return 1.0

    def DExt2Int(self, external: float, low: float, up: float) -> float:
        """``DExt2Int(x, lo, up)``: the derivative of :meth:`Ext2int`."""
        return 1.0

    def D2Int2Ext(self, internal: float, low: float, up: float) -> float:
        """``D2Int2Ext(i, lo, up)``: the second derivative of :meth:`Int2ext`."""
        return 0.0

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class SinParameterTransformation(_Transformation):
    """``SinParameterTransformation``: Minuit's sine bound, for a parameter with two limits."""

    def Int2ext(self, internal: float, low: float, up: float) -> float:
        return 0.5 * (up + low) + 0.5 * (up - low) * math.sin(internal)

    def Ext2int(self, external: float, low: float, up: float) -> float:
        middle, half = 0.5 * (up + low), 0.5 * (up - low)
        return math.asin(max(-1.0, min(1.0, (external - middle) / half)))

    def DInt2Ext(self, internal: float, low: float, up: float) -> float:
        return 0.5 * (up - low) * math.cos(internal)

    def DExt2Int(self, external: float, low: float, up: float) -> float:
        half = 0.5 * (up - low)
        return 1.0 / (half * math.cos(self.Ext2int(external, low, up)))

    def D2Int2Ext(self, internal: float, low: float, up: float) -> float:
        return -0.5 * (up - low) * math.sin(internal)


class SqrtLowParameterTransformation(_Transformation):
    """``SqrtLowParameterTransformation``: Minuit's square root for a lower limit only."""

    def Int2ext(self, internal: float, low: float, up: float = math.inf) -> float:
        return low + internal * internal

    def Ext2int(self, external: float, low: float, up: float = math.inf) -> float:
        return math.sqrt(max(0.0, external - low))

    def DInt2Ext(self, internal: float, low: float, up: float = math.inf) -> float:
        return 2.0 * internal

    def DExt2Int(self, external: float, low: float, up: float = math.inf) -> float:
        return 1.0 / (2.0 * math.sqrt(max(1e-300, external - low)))

    def D2Int2Ext(self, internal: float, low: float, up: float = math.inf) -> float:
        return 2.0


class SqrtUpParameterTransformation(_Transformation):
    """``SqrtUpParameterTransformation``: the same for an upper limit."""

    def Int2ext(self, internal: float, low: float = -math.inf, up: float = 0.0) -> float:
        return up - internal * internal

    def Ext2int(self, external: float, low: float = -math.inf, up: float = 0.0) -> float:
        return math.sqrt(max(0.0, up - external))

    def DInt2Ext(self, internal: float, low: float = -math.inf, up: float = 0.0) -> float:
        return -2.0 * internal

    def DExt2Int(self, external: float, low: float = -math.inf, up: float = 0.0) -> float:
        return -1.0 / (2.0 * math.sqrt(max(1e-300, up - external)))

    def D2Int2Ext(self, internal: float, low: float = -math.inf, up: float = 0.0) -> float:
        return -2.0


class MnEigen:
    """``MnEigen``: the eigen-decomposition Minuit2 runs on a covariance matrix."""

    def __call__(self, matrix: Any) -> Any:
        """``operator()(m)``: the eigenvalues of a symmetric matrix, smallest first."""
        values = matrix.Dense() if isinstance(matrix, LASymMatrix) else np.asarray(matrix, float)
        return np.linalg.eigvalsh(values)

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class MnPosDef:
    """``MnPosDef``: the repair that makes a matrix positive definite, as Minuit's does."""

    def __call__(self, covariance: Any, minimum: Any = None) -> LASymMatrix:
        """``operator()(c)``: the matrix with its negative eigenvalues lifted to ``eps``."""
        if isinstance(covariance, MinimumError):
            covariance = covariance.InvHessian()
        size = covariance.Nrow()
        if size == 0:
            return LASymMatrix()
        values, vectors = np.linalg.eigh(covariance.Dense())
        floor = float(np.finfo(np.float64).eps)
        repaired = vectors @ np.diag(np.maximum(values, floor)) @ vectors.T
        return LASymMatrix(_triangle_of(repaired), size)

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class MnCovarianceSqueeze:
    """``MnCovarianceSqueeze``: the covariance with one parameter taken out."""

    def __call__(self, covariance: Any, which: Any) -> LASymMatrix:
        """``operator()(c, k)``: the matrix without row and column ``k``."""
        size = covariance.Nrow()
        kept = [index for index in range(size) if index != int(which)]
        values = [covariance(row, column) for row in kept for column in kept if row <= column]
        return LASymMatrix(values, len(kept))

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class MnGlobalCorrelationCoeff:
    """``MnGlobalCorrelationCoeff``: every off-diagonal correlation of a covariance matrix."""

    def __init__(self, covariance: Any = None) -> None:
        self._values = sym(covariance) if covariance is not None else LASymMatrix()
        self._coefficients = self._computed()

    def _computed(self) -> list[float]:
        size = self._values.Nrow()
        scale = [math.sqrt(max(self._values(index, index), 0.0)) for index in range(size)]
        if size < 2 or any(value == 0 for value in scale):
            return []
        return [self._values(row, column) / (scale[row] * scale[column])
                for row in range(size) for column in range(row + 1, size)]  # fmt: skip

    def GlobalCC(self) -> list[float]:
        """``GlobalCC()``: the correlations, row by row above the diagonal."""
        return self._coefficients

    def IsValid(self) -> bool:
        """``IsValid()``: whether any correlation could be computed."""
        return bool(self._coefficients)

    def _assign(self, other: Any) -> Any:
        self._values, self._coefficients = other._values, other._coefficients
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class SimplexParameters:
    """``SimplexParameters``: the corners the simplex method carries, best first."""

    def __init__(self, corners: Any = None) -> None:
        self._corners = list(corners or [])

    def Parameters(self) -> list[Any]:
        """``Parameters()``: the corners, best first."""
        return list(self._corners)

    def Jl(self) -> int:
        """``Jl()``: the index of the worst corner."""
        return len(self._corners) - 1

    def Jh(self) -> int:
        """``Jh()``: the index of the best."""
        return 0

    def Edm(self) -> float:
        """``Edm()``: how far apart the best and the worst corner's values are."""
        if len(self._corners) < 2:
            return 0.0
        return abs(float(self._corners[-1][0]) - float(self._corners[0][0]))

    def Dirin(self) -> LAVector:
        """``Dirin()``: the direction from the worst corner, which is not kept here."""
        return LAVector([])

    def Update(self, corner: Any) -> Any:
        """``Update(c)``: a new worst corner, replacing the last one."""
        if self._corners:
            self._corners[-1] = corner
        return self

    def __call__(self, at: Any) -> Any:
        return self._corners[int(at)]

    def _assign(self, other: Any) -> Any:
        self._corners = list(other._corners)
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class StackAllocator:
    """``StackAllocator``: Minuit2's stack of numbers, which keeps a hot loop off the heap."""

    def __init__(self, size: Any = 0) -> None:
        self._stack = [0.0] * int(size)
        self._top = 0

    def Allocate(self, size: Any) -> int:
        """``Allocate(n)``: reserve ``n`` numbers and give their offset."""
        needed = int(size)
        if self._top + needed > len(self._stack):
            raise StackOverflow("the Minuit2 stack is full")
        made = self._top
        self._top += needed
        return made

    def Deallocate(self, size: Any) -> None:
        """``Deallocate(n)``: give the last ``n`` numbers back."""
        self._top = max(0, self._top - int(size))

    def AlignedSize(self, size: Any) -> int:
        """``AlignedSize(n)``: ``n`` in whole doubles, which it already is."""
        return int(size)

    def CheckConsistency(self) -> bool:
        """``CheckConsistency()``: whether the stack's pointer is inside it."""
        return 0 <= self._top <= len(self._stack)

    def CheckOverflow(self, size: Any) -> bool:
        """``CheckOverflow(n)``: whether ``n`` more numbers would not fit."""
        return self._top + int(size) > len(self._stack)

    def WriteInt(self, offset: Any, value: Any) -> Any:
        """``WriteInt(o, v)``: a whole number stored as a double, as Minuit2 stores indices."""
        self._stack[int(offset)] = float(value)
        return self

    def ReadInt(self, offset: Any) -> int:
        """``ReadInt(o)``: that number back."""
        return int(self._stack[int(offset)])

    def ToInt(self, value: Any) -> int:
        """``ToInt(x)``: a value as the whole number Minuit2 keeps."""
        return int(value)

    def _assign(self, other: Any) -> Any:
        self.__dict__.update(other.__dict__)
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class StackAllocatorHolder:
    """``StackAllocatorHolder``: the interface an object with a stack allocator implements."""

    def __init__(self, allocator: Any = None) -> None:
        self._allocator = allocator if allocator is not None else StackAllocator(0)

    def Get(self) -> Any:
        """``Get()``: the allocator it holds."""
        return self._allocator

    def _assign(self, other: Any) -> Any:
        self._allocator = other._allocator
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""
