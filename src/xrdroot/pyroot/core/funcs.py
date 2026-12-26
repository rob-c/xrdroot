"""``TF1``, ``TF2``, ``TF3`` and ``TFormula``: functions from formulas or from Python code.

``TF1("f", "[0]*exp(-x/[1])", 0, 10)`` is a :class:`xrdroot.Function` of
the formula; ``TF1("f", fn, 0, 10, 2)`` one whose values are ``fn(x, p)``,
called as PyROOT calls it - ``x[0]`` the coordinate, ``p[i]`` the
parameters - once per point. A function made is put in ``gROOT``'s list of
functions, replacing one of its name, so ``FillRandom("f")`` and
``gROOT.GetFunction("f")`` find it, as in ROOT.
"""

from __future__ import annotations

import functools
import inspect
import re
from collections.abc import Callable
from enum import IntEnum
from functools import partial
from typing import Any

import numpy as np

from ...cppstd.containers import std
from ...function import Function
from ...function.members import UNSET
from ...stdio import unflushed_call
from .boxes import Cells, box_integral, cells, drawn
from .effects import has_effects
from .messages import message
from .objects import TAttFill, TAttLine, TAttMarker, TNamed, renamed
from .refs import store, store_many
from .wrapping import adopt, register, remember, unwrap, wrap

__all__ = ["TF1", "TF2", "TF3", "TFormula"]

#: ``TF1``'s default number of points drawn and tabulated.
NPX = 100


def _arguments(fn: Callable[..., Any]) -> int:
    """How many arguments a Python function takes: ``(x)`` alone, or ``(x, p)``."""
    try:
        found = inspect.signature(fn).parameters.values()
    except (TypeError, ValueError):
        return 2
    positional = [p for p in found if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    return 1 if len(positional) == 1 and not any(p.kind == p.VAR_POSITIONAL for p in found) else 2


def adapted(fn: Callable[..., Any], dimensions: int) -> Callable[[Any, Any], Any]:
    """``fn(x, p)`` as PyROOT calls it, made into xrdroot's ``model(points, params)``.

    Many points are first tried on ``fn`` all at once, ``x[0]`` an array of
    every point's first coordinate: a translated macro's arithmetic, and
    ``TMath``'s functions, take arrays as they take numbers, each value the
    same operations in the same order, so the same to the last bit - and an
    integral's thousands of points cost one call rather than thousands. Code
    that takes one point at a time - a test on ``x[0]``, ``math.exp`` -
    raises or answers wrongly shaped, and is then called a point at a time;
    and so is code that does something each time it is called, as a count of
    its calls does (:mod:`~xrdroot.pyroot.core.effects`).
    """
    takes = _arguments(fn)
    single: list[bool] = []

    def call(x: Any, values: Any) -> Any:
        return fn(x) if takes == 1 else fn(x, values)

    def model(points: Any, params: Any) -> Any:
        rows = np.asarray(points, dtype=np.float64).reshape(-1, dimensions)
        values = np.asarray(params, dtype=np.float64)
        if not single:  # asked when first called: a macro's functions may be made in any order
            single.append(has_effects(fn))
        found = None if single[0] or len(rows) < 2 else _at_once(call, rows, values)
        model.rejected = None  # type: ignore[attr-defined]
        if found is not None:
            return found
        out, flags = np.empty(len(rows)), np.zeros(len(rows), dtype=bool)
        for at, row in enumerate(rows):
            REJECTING[0] = False
            out[at] = scalar(call(row, values))
            flags[at] = REJECTING[0]
        model.rejected = flags if flags.any() else None  # type: ignore[attr-defined]
        return out

    return model


#: ``TF1::RejectPoint``'s flag: set by the code of a function evaluated at one point, that the
#: point be left out of the fit.
REJECTING = [False]


def scalar(answer: Any) -> float:
    """One point's value as a number, from a NumPy answer that carries it as a one-element array.

    Code written for arrays answers a **one-row** input with a one-element array - the normal way
    to write a ``TF1`` here, since the same code takes thousands of rows at once - and ``float()``
    of such an array was accepted with a deprecation warning until NumPy 2 made it an error
    (``only 0-dimensional arrays can be converted to Python scalars``), which is what turned CI red
    on 3.11-3.13 while 3.10's NumPy 1.x stayed green. Several numbers for one point is not one
    point's value, so that is refused rather than truncated.
    """
    found = np.asarray(answer, dtype=np.float64)
    if found.size != 1:
        raise ValueError(f"a function gave {found.size} values for one point, not one")
    return float(found.reshape(()))


def _at_once(call: Callable[[Any, Any], Any], rows: Any, values: Any) -> Any:
    """Every point's value from one call with the coordinates as arrays, or ``None`` when
    the code is not written for arrays: it raised, gave not one finite number per point,
    or divided by zero where a point at a time would have raised."""
    try:
        with np.errstate(divide="raise", invalid="raise", over="ignore", under="ignore"):
            found = np.asarray(call(rows.T, values), dtype=np.float64)
    except Exception:
        return None
    if found.shape != (len(rows),) or not np.all(np.isfinite(found)):
        return None
    return found


def _coordinates(x: Any) -> np.ndarray[Any, Any]:
    """The point ``x`` points to: an array, or - ``&x`` of one number - the one it holds."""
    return np.asarray([x.value] if hasattr(x, "value") else x, dtype=np.float64)


def _ranges(numbers: list[float], dimensions: int) -> Any:
    """The range for each variable from ROOT's ``xmin, xmax[, ymin, ymax[, zmin, zmax]]``."""
    pairs = [(numbers[2 * at], numbers[2 * at + 1]) for at in range(dimensions)]
    return pairs[0] if dimensions == 1 else tuple(pairs)


def _register(function: Any) -> None:
    """Put ``function`` in ``gROOT``'s list, in place of one of its name."""
    from .troot import gROOT

    listed = gROOT.GetListOfFunctions()
    old = listed.FindObject(function.GetName())
    if old is not None:
        listed.Remove(old)
    listed.Add(function)


#: A word of a formula: what may be the name of a function made before it.
WORD = re.compile(r"(?<![\w\[.:])([A-Za-z_]\w*)(?![\w(\[])")
#: A parameter by number in an expression: ``[p3]`` or ``[3]``.
PARAMETER = re.compile(r"\[p?(\d+)\]")


def composed(formula: str) -> str:
    """``formula`` with every function it names by name - ``[3]*form1`` - written in full.

    As ROOT lets one formula use another made before it, each name of a
    function in ``gROOT``'s list becomes its expression, in brackets, its
    parameters numbered after the ones the formula uses itself.
    """
    from ...fillrandom import STANDARD
    from .troot import gROOT

    listed = {item.GetName(): item for item in gROOT.GetListOfFunctions()}

    def expanded(found: re.Match[str]) -> str:
        inner = listed.get(found.group(1))
        if inner is None or found.group(1) in STANDARD:
            return found.group(0)
        used = [int(n) for n in PARAMETER.findall(formula)]
        shift = max(used) + 1 if used else 0
        text = PARAMETER.sub(lambda p: f"[{int(p.group(1)) + shift}]", inner.GetExpFormula())
        return f"({text})"

    return WORD.sub(expanded, formula)


def standard_function(name: str) -> Any:
    """``gROOT->GetFunction("gaus")``: one of ROOT's standard functions, made when first asked."""
    from ...fillrandom import STANDARD
    from ...fillrandom import standard_function as made

    if name not in STANDARD:
        return None
    found = wrap(made(name))
    _register(found)
    return found


_CALL_IDENT = re.compile(r"\b([A-Za-z_]\w*(?:::[A-Za-z_]\w*)*)\s*\(")
_VAR_NDIM = (("t", 4), ("z", 3), ("y", 2))


def _resolve_declared_call(name: str, declared: dict[str, Any]) -> Any:
    """Resolve a C++ free function or ``Class::method`` callable from ``DECLARED``."""
    parts = name.split("::")
    cur: Any = declared.get(parts[0])
    for part in parts[1:]:
        cur = getattr(cur, part, None) if cur is not None else None
    return cur if callable(cur) else None


def _coord(xs: Any, index: int) -> int | float:
    """Coordinate ``index`` as ``int`` when integral, else ``float``."""
    val = float(xs[index]) if len(xs) > index else 0.0
    return int(val) if val.is_integer() else val


def _interpreted_formula(name: str, text: str, title: str) -> Any:
    """Build a callable-backed :class:`Function` when ``text`` invokes interpreted C++ calls."""
    from ...pycxx.runtime.namespace import DECLARED

    calls = {m.group(1) for m in _CALL_IDENT.finditer(text)}
    env: dict[str, Any] = {}
    expr = text
    for idx, call in enumerate(sorted(calls, key=len, reverse=True)):
        fn = _resolve_declared_call(call, DECLARED)
        if fn is not None:
            alias = f"_fn_{idx}"
            env[alias] = fn
            expr = re.sub(rf"\b{re.escape(call)}\b", alias, expr)
    if not env:
        return None
    ndim = next((dim for var, dim in _VAR_NDIM if re.search(rf"\b{var}\b", expr)), 1)
    code = compile(expr, "<TFormula>", "eval")

    def model(xs: Any, _params: Any) -> float:
        ns = {**env, "x": _coord(xs, 0), "y": _coord(xs, 1), "z": _coord(xs, 2), "t": _coord(xs, 3)}
        return float(eval(code, {"__builtins__": {}}, ns))

    made = Function.from_callable(name, adapted(model, ndim), 0, dimensions=ndim, range=(0.0, 1.0))
    made._named()["fTitle"] = title
    return made


class TFormula(TNamed):
    """``TFormula``: a formula of variables and parameters, in ROOT's language."""

    CLASS_TITLE = "The Formula class"
    DIM = 1
    CladStorage = std.vector["double"]

    def __init__(self, name: Any = "", formula: Any = "", *rest: Any) -> None:
        super().__init__()
        text = composed(str(formula)) if formula else "0"
        title = str(formula) or "0"
        try:
            # A formula is a TFormula of its own, as ROOT writes one, not the TF1 holding it.
            self._xrd = Function(str(name), text, title=title).as_formula()
        except Exception:
            interpreted = _interpreted_formula(str(name), text, title)
            if interpreted is None:
                raise
            self._xrd = interpreted
        remember(self._xrd, self)
        if name:
            _register(self)

    def _adopted(self, xrd: Any) -> None:
        TNamed.__init__(self)
        self._xrd = xrd

    def _named(self) -> dict[str, Any]:
        named: dict[str, Any] = self._xrd._named()
        return named

    def GetName(self) -> str:
        return str(self._named()["fName"])

    def SetName(self, name: Any) -> None:
        renamed(self)
        self._named()["fName"] = str(name)

    def GetTitle(self) -> str:
        return str(self._named()["fTitle"])

    def SetTitle(self, title: Any = "") -> None:
        self._named()["fTitle"] = str(title)

    def ClassName(self) -> str:
        """``TFormula`` for a formula; for a function, the ``TF1``, ``TF2`` or ``TF3`` it is."""
        return "TFormula" if type(self) is TFormula else str(self._xrd.classname)

    def _bitword(self) -> int:
        return int(self._named().get("fBits", 0) or 0) & 0x00FFFFFF

    def _store_bits(self, bits: int) -> None:
        self._named()["fBits"] = int(bits)

    # -- parameters ----------------------------------------------------------------------

    def GetNpar(self) -> int:
        return int(self._xrd.npar)

    def GetNdim(self) -> int:
        return int(self._xrd.dimensions)

    def GetNumber(self) -> int:
        return int(self._xrd.number)

    def _index(self, parameter: Any) -> int:
        return int(self._xrd._index(parameter if isinstance(parameter, str) else int(parameter)))

    def SetParameter(self, parameter: Any, value: float) -> None:
        values = self._xrd.parameters.copy()
        values[self._index(parameter)] = float(value)
        self._xrd.parameters = values

    def SetParameters(self, *values: Any) -> None:
        """``SetParameters(p0, p1, ...)`` or ``SetParameters(array)``: from the first on."""
        given = (
            list(np.ravel(values[0]))
            if len(values) == 1 and np.ndim(values[0]) > 0
            else list(values)
        )
        held = self._xrd.parameters.copy()
        count = min(len(given), len(held))
        held[:count] = [float(value) for value in given[:count]]
        self._xrd.parameters = held

    def GetParameter(self, parameter: Any) -> float:
        return float(self._xrd.parameters[self._index(parameter)])

    def GetParameters(self, params: Any = None) -> np.ndarray[Any, Any]:
        """``GetParameters``: every parameter; given an array, it is filled with them too."""
        values: np.ndarray[Any, Any] = self._xrd.parameters.copy()
        if params is not None:
            for at, value in enumerate(values):
                params[at] = float(value)
        return values

    def SetParName(self, parameter: int, name: Any) -> None:
        names = list(self._xrd.parameter_names)
        names[int(parameter)] = str(name)
        self._xrd.parameter_names = names

    def SetParNames(self, *names: Any) -> None:
        held = list(self._xrd.parameter_names)
        for at, name in enumerate(names[: len(held)]):
            held[at] = str(name)
        self._xrd.parameter_names = held

    def GetParName(self, parameter: int) -> str:
        return str(self._xrd.parameter_names[int(parameter)])

    def GetParNumber(self, name: Any) -> int:
        names = list(self._xrd.parameter_names)
        return names.index(str(name)) if str(name) in names else -1

    def GetExpFormula(self, option: str = "") -> str:
        """``GetExpFormula``: the expression as ROOT keeps it, parameters by name."""
        return str(self._xrd.formula or "")

    def GetFormula(self) -> Any:
        return self

    def GetLinearPart(self, i: int) -> Any:
        """``TFormula::GetLinearPart(i)``: the ``i``-th ``++``-separated linear basis term."""
        raw = str(self.GetTitle() or self.GetExpFormula() or "")
        parts = [p.strip() for p in raw.split("++") if p.strip()]
        idx = int(i)
        if not 0 <= idx < len(parts):
            return None
        return TFormula(f"{self.GetName()}_lin_{idx}", parts[idx])

    def Eval(self, x: Any, y: Any = 0.0, z: Any = 0.0, t: Any = 0.0) -> Any:
        """``Eval(x[, y[, z]])``: the value at a point, or at each of arrays of points.

        As ROOT's ``Eval`` - and a function's call - it is the formula itself,
        never divided by the integral a normalised function keeps; that is
        ``EvalPar``'s and ``Integral``'s.
        """
        given = np.broadcast_arrays(
            *(np.asarray(v, dtype=np.float64) for v in (x, y, z)[: self.GetNdim()])
        )
        columns = [np.ravel(column) for column in given]
        found = np.asarray(self._xrd._raw(columns, self._xrd.parameters), dtype=np.float64)
        return float(found[0]) if given[0].ndim == 0 else found.reshape(given[0].shape)

    def __call__(self, *args: Any) -> Any:
        """``f(x)``, ``f(x, y)``; ``f(xs, params)`` with an array of coordinates is ``EvalPar``."""
        if len(args) == 2 and np.ndim(args[0]) > 0:
            return self.EvalPar(args[0], args[1])
        if len(args) == 1 and np.ndim(args[0]) > 0 and self.GetNdim() > 1:
            return self.Eval(*list(args[0])[: self.GetNdim()])
        return self.Eval(*args)

    def EvalPar(self, x: Any, params: Any = None) -> float:
        """``EvalPar(x, params)``: at the point ``x`` - an array - with ``params`` in place."""
        point = _coordinates(x).reshape(1, -1)[:, : self.GetNdim()]
        column = point[:, 0] if self.GetNdim() == 1 else point
        given = None if params is None else np.asarray(params, dtype=np.float64)[: self.GetNpar()]
        return float(self._xrd.evaluate(column, given)[0])

    def _formula_point(self, x: Any) -> np.ndarray[Any, Any]:
        """The point ``GradientPar``/``HessianPar`` is given, as the engine takes it."""
        dims = max(1, int(self.GetNdim()))
        coords = [float(value) for value in list(x)[:dims]]
        coords.extend([0.0] * (dims - len(coords)))
        column = np.array(coords, dtype=np.float64)
        return column if dims == 1 else column.reshape(1, dims)

    @staticmethod
    def _write_par_result(result: Any, values: list[float], what: str) -> None:
        """Put each derivative in ``result``, resizing it with ROOT's warning when short."""
        wanted = len(values)
        size_attr = getattr(result, "size", None)
        size = int(size_attr()) if callable(size_attr) else len(result)
        if size < wanted:
            message(
                "Warning",
                f"TFormula::{what.capitalize()}Par",
                f"The size of {what} result is {size} but {wanted} is required. Resizing.",
            )
            resized = getattr(result, "resize", None)
            if callable(resized):
                resized(wanted)
            else:
                result.extend([0.0] * (wanted - size))
        for at, value in enumerate(values):
            result[at] = float(value)

    def _gradient_values(self, x: Any) -> list[float]:
        """The derivative by every parameter; clad's exact zero replaces rounding noise."""
        point = self._formula_point(x)
        found = np.ravel(self._xrd.gradient(point))[: self.GetNpar()]
        return [0.0 if abs(float(value)) < 1e-12 else float(value) for value in found]

    def _numerical_hessian(self, point: np.ndarray[Any, Any]) -> list[float]:
        """Second derivatives from two-sided differences of the first derivatives."""
        count = int(self.GetNpar())
        base = self._xrd.parameters.copy()
        rows = []
        for k in range(count):
            step = 1e-5 * max(1.0, abs(float(base[k])))
            upper = base.copy()
            lower = base.copy()
            upper[k] += step
            lower[k] -= step
            at_upper = np.ravel(self._xrd.gradient(point, upper))[:count]
            at_lower = np.ravel(self._xrd.gradient(point, lower))[:count]
            rows.append((at_upper - at_lower) / (2.0 * step))
        return [float(value) for value in np.ravel(rows)]

    def GradientPar(self, x: Any, result: Any) -> None:
        """``GradientPar(x, result)``: the derivative by each parameter into ``result``."""
        self._write_par_result(result, self._gradient_values(x), "gradient")

    def HessianPar(self, x: Any, result: Any) -> None:
        """``HessianPar(x, result)``: every second derivative, row-major, into ``result``."""
        point = self._formula_point(x)
        curved = self._xrd.curvature(point)
        values = (
            self._numerical_hessian(point)
            if curved is None
            else [float(value) for value in np.ravel(curved[:, :, 0])]
        )
        self._write_par_result(result, values, "hessian")

    def GenerateGradientPar(self) -> bool:
        """``GenerateGradientPar``: this formula's gradient is ready without code generation."""
        return True

    def GetGradientFormula(self) -> Any:
        """``GetGradientFormula``: the name clad's generated gradient would carry."""
        from .strings import TString

        return TString(f"void TFormula____id{id(self)}_grad_1(double* x, double* p);")

    def GenerateHessianPar(self) -> bool:
        """``GenerateHessianPar``: this formula's Hessian is ready without code generation."""
        return True

    def GetHessianFormula(self) -> Any:
        """``GetHessianFormula``: the name clad's generated Hessian would carry."""
        from .strings import TString

        return TString(f"void TFormula____id{id(self)}_hessian_1(double* x, double* p);")

    @unflushed_call
    def Print(self, option: str = "") -> None:
        """``TFormula::Print``: the name and title, then the expression."""
        print(f" {self.GetName():>20} : {self.GetTitle()} Ndim= {self.GetNdim()}, "
              f"Npar= {self.GetNpar()}, Number= {self.GetNumber()} ")  # fmt: skip
        print(" Formula expression: ")
        print(f"\t{self.GetExpFormula()} ")
        if "V" in str(option).upper():
            self._print_parameters("Par%4d %20s =  %10f ")

    def _print_parameters(self, line: str) -> None:
        from .cformat import c_format

        if self.GetNpar() > 0:
            print("List of  Parameters: ")
            for at in range(self.GetNpar()):
                values = (at, self.GetParName(at), self.GetParameter(at))
                print(c_format(line, *(values if line.startswith("Par") else values[1:])))


class EAddToList(IntEnum):
    """``TF1::EAddToList``: whether a new function goes in ``gROOT``'s list of functions."""

    kDefault = 0
    kAdd = 1
    kNo = 2


def _member(source: Any, rest: tuple[Any, ...]) -> tuple[Any, tuple[Any, ...]]:
    """``TF1(name, object, &Class::Member, ...)``: the member called on the object."""
    if rest and callable(rest[0]) and source is not None:
        return functools.partial(rest[0], source), rest[1:]
    return source, rest


def _ignoring(fn: Callable[[Any], Any]) -> Callable[[Any, Any], Any]:
    """``fn(x)`` as a function of the coordinates and the parameters it does not take."""
    return lambda x, params: fn(x)


def _keyworded(rest: tuple[Any, ...], npar: Any, ndim: Any) -> tuple[Any, ...]:
    """PyROOT's ``TF1(name, f, xmin, xmax, npar=2, ndim=1)``: C++'s trailing arguments, which
    the keywords name, after those given in order."""
    if npar is None and ndim is None:
        return rest
    return (*rest, int(npar or 0), *(() if ndim is None else (int(ndim),)))


class TF1(TFormula, TAttLine, TAttFill, TAttMarker):
    """``TF1``: a function of one variable, from a formula or from Python code."""

    CLASS_TITLE = "The Parametric 1-D function"
    DIM = 1
    EAddToList = EAddToList

    def __init__(
        self, name: Any = "", source: Any = None, *rest: Any, npar: Any = None, ndim: Any = None
    ) -> None:
        TNamed.__init__(self)
        listed = EAddToList.kNo not in [v for v in rest if isinstance(v, EAddToList)]
        rest = tuple(v for v in rest if not isinstance(v, EAddToList))
        rest = _keyworded(rest, npar, ndim)
        if isinstance(name, TF1):
            self._xrd = name._xrd.copy()
        else:
            self._xrd = self._made(str(name), source, rest)
        remember(self._xrd, self)
        if name and listed:
            _register(self)

    def _made(self, name: str, source: Any, rest: tuple[Any, ...]) -> Function:
        """The xrdroot function ROOT's constructor arguments describe."""
        source, rest = _member(source, rest)
        numbers = [float(value) for value in rest if not isinstance(value, str)]
        spans = numbers[: 2 * self.DIM] + [0.0, 1.0] * (self.DIM - len(numbers) // 2)
        span = _ranges(spans, self.DIM)
        from .strings import TString

        if callable(source) and not isinstance(source, (str, TString)):  # a TString is a formula
            extra = numbers[2 * self.DIM :]
            npar = int(extra[0]) if extra else 0
            model = adapted(source, self.DIM)
            self.__dict__["_code"] = source if _arguments(source) == 2 else _ignoring(source)
            return Function.from_callable(name, model, npar, dimensions=self.DIM, range=span)
        formula = str(source) if source is not None else "0"
        return Function(name, composed(formula), range=span, title=formula)

    def _attribute_holder(self) -> dict[str, Any]:
        f1: dict[str, Any] = self._xrd._f1
        return f1

    # -- a Python function's own coordinates --------------------------------------------------

    def _coded(self) -> Any:
        """The Python function this was made of, when it is called as C++ calls it: unscaled."""
        code = self.__dict__.get("_code")
        return None if code is None or self._xrd.normalized else code

    def Eval(self, x: Any, y: Any = 0.0, z: Any = 0.0, t: Any = 0.0) -> Any:
        """``Eval(x, y, z, t)``: a Python function is handed all four coordinates, as ROOT
        hands its ``double*`` - a ``TF1``'s code may read ``x[1]``."""
        code = self._coded()
        if code is None or np.ndim(x) > 0:
            return super().Eval(x, y, z, t)
        return float(code(np.array([x, y, z, t], dtype=np.float64), self.GetParameters()))

    def EvalPar(self, x: Any, params: Any = None) -> Any:
        """``EvalPar(x, params)``: a Python function at the point ``x`` - every coordinate of
        it - or, as PyROOT has it, at each row of a two-dimensional array of points."""
        code = self._coded()
        if code is None:
            return super().EvalPar(x, params)
        given = self.GetParameters() if params is None else np.asarray(params, dtype=np.float64)
        points = _coordinates(x)
        if points.ndim == 2:
            return np.array([scalar(code(row, given)) for row in points])
        return scalar(code(points.reshape(-1), given))

    # -- the range and the drawing grid ---------------------------------------------------

    def SetRange(self, *limits: float) -> None:
        """``SetRange(xmin, xmax)``; a ``TF2`` takes ``(xmin, ymin, xmax, ymax)``, as ROOT does."""
        half = len(limits) // 2
        pairs = [(float(limits[at]), float(limits[at + half])) for at in range(half)]
        self._xrd.range = pairs[0] if len(pairs) == 1 else tuple(pairs)

    def GetRange(self, *refs: Any) -> tuple[float, ...]:
        """``GetRange(xmin, xmax[, ...])``: into what is given - and handed back."""
        pairs = [self._xrd.range] if self.GetNdim() == 1 else list(self._xrd.range)
        found = tuple(pair[0] for pair in pairs) + tuple(pair[1] for pair in pairs)
        for target, value in zip(refs, found, strict=False):
            store(target, float(value))
        return tuple(float(value) for value in found)

    def GetXmin(self) -> float:
        return self.GetRange()[0]

    def GetXmax(self) -> float:
        return self.GetRange()[self.GetNdim()]

    def IsInside(self, x: Any) -> bool:
        """``IsInside(x)``: is this point - an array - in the range, its edges with it?"""
        limits, count = self.GetRange(), self.GetNdim()
        return not any(x[d] < limits[d] or x[d] > limits[d + count] for d in range(count))

    def SetNpx(self, npx: int = NPX) -> None:
        self._xrd._f1["fNpx"] = int(npx)

    def SetVectorized(self, vectorized: bool) -> None:
        """``SetVectorized``: evaluated at many points at once - as every function here is."""
        self.__dict__["_vectorized"] = bool(vectorized)

    def IsVectorized(self) -> bool:
        return bool(self.__dict__.get("_vectorized", False))

    def GetNpx(self) -> int:
        return int(self._xrd._f1.get("fNpx") or NPX)

    # -- parameters for fitting -------------------------------------------------------------

    def SetParError(self, parameter: Any, error: float) -> None:
        errors = self._xrd.parameter_errors.copy()
        errors[self._index(parameter)] = float(error)
        self._xrd.parameter_errors = errors

    def SetParErrors(self, errors: Any) -> None:
        self._xrd.parameter_errors = np.asarray(errors, dtype=np.float64)[: self.GetNpar()]

    def GetParError(self, parameter: Any) -> float:
        return float(self._xrd.parameter_errors[self._index(parameter)])

    def GetParErrors(self) -> np.ndarray[Any, Any]:
        errors: np.ndarray[Any, Any] = self._xrd.parameter_errors.copy()
        return errors

    def SetParLimits(self, parameter: Any, low: float, high: float) -> None:
        self._xrd.set_limits(self._index(parameter), float(low), float(high))

    def GetParLimits(self, parameter: Any, low: Any, high: Any) -> tuple[float, float]:
        at = self._index(parameter)
        found = (
            float(self._xrd._per_parameter("fParMin")[at]),
            float(self._xrd._per_parameter("fParMax")[at]),
        )
        store(low, found[0])
        store(high, found[1])
        return found

    def FixParameter(self, parameter: Any, value: float) -> None:
        self._xrd.fix(self._index(parameter), float(value))

    def ReleaseParameter(self, parameter: Any) -> None:
        self._xrd.release(self._index(parameter))

    def IsFixed(self, parameter: Any) -> bool:
        return bool(self._xrd.fixed[self._index(parameter)])

    def GetNumberFreeParameters(self) -> int:
        return self.GetNpar() - sum(self._xrd.fixed)

    def _fit(self, key: str) -> Any:
        found = self._xrd.fit_result
        return 0 if found is None else found[key]

    def GetChisquare(self) -> float:
        return float(self._fit("chi2"))

    def GetNDF(self) -> int:
        """``GetNDF``: the fit's, or where it has none - option ``U``'s - the points less the
        parameters."""
        points, npar = self.GetNumberFitPoints(), self.GetNpar()
        return int(self._fit("ndf")) or (points - npar if points > npar else 0)

    def GetNumberFitPoints(self) -> int:
        return int(self._fit("npfits"))

    def GetProb(self) -> float:
        from ...stats import prob

        return prob(self.GetChisquare(), self.GetNDF())

    def SetChisquare(self, chi2: float) -> None:
        self._xrd._f1["fChisquare"] = float(chi2)

    def SetNDF(self, ndf: int) -> None:
        self._xrd._f1["fNDF"] = int(ndf)

    @staticmethod
    def RejectPoint(reject: bool = True) -> None:
        """``TF1::RejectPoint()``: the point the function's code is at left out of the fit."""
        REJECTING[0] = bool(reject)

    @staticmethod
    def RejectedPoint() -> bool:
        return REJECTING[0]

    def InitArgs(self, x: Any = None, params: Any = None) -> None:
        """``InitArgs(x, params)``: what ROOT has ``EvalPar`` called with, noted beforehand for
        its interpreter; ``EvalPar`` takes both itself, so there is nothing to note."""

    def SetNumberFitPoints(self, npfits: int) -> None:
        self._xrd._f1["fNpfits"] = int(npfits)

    def SetFitResult(self, result: Any, indpar: Any = None) -> None:
        """``SetFitResult(result, indices)``: the parameters - each the result's of its index,
        a negative one left as it is - their errors, and the fit's chi-square (its minimum,
        if it had none) and degrees of freedom, as ``TF1::SetFitResult`` takes them."""
        chi2 = float(result.Chi2())
        self.SetChisquare(chi2 if chi2 > 0 else float(result.MinFcnValue()))
        self.SetNDF(int(result.Ndf()))
        self.SetNumberFitPoints(int(result.Ndf()) + int(result.NFreeParameters()))
        for i in range(self.GetNpar()):
            at = int(indpar[i]) if indpar is not None else i
            if at >= 0:
                self.SetParameter(i, float(result.Parameter(at)))
                self.SetParError(i, float(result.Error(at)))
        self.Update()

    def SetNormalized(self, flag: bool) -> None:
        self._xrd.normalized = bool(flag)

    def IsValid(self) -> bool:
        return True

    def Update(self) -> None:
        """``Update``: the normalising integral redone, as changing a parameter does."""
        self._xrd._renormalise()

    # -- numbers from it --------------------------------------------------------------------

    def Integral(self, a: float, b: float, *rest: float) -> float:
        """``Integral(a, b[, epsrel])``; a ``TF2`` takes ``(ax, bx, ay, by)``, a ``TF3`` six.

        Over two or three variables it is ``AdaptiveIntegratorMultiDim``'s answer, as near as
        the tolerance asks: ROOT's is the same one.
        """
        if self.GetNdim() == 1:
            return float(self._xrd.integral(float(a), float(b), *(rest[:1] or (1e-12,))))
        ends = 2 * self.GetNdim() - 2
        limits = [float(a), float(b), *(float(value) for value in rest[:ends])]
        return box_integral(self, limits, *rest[ends : ends + 1])

    def IntegralError(
        self, a: float, b: float, params: Any = None, covmat: Any = None, epsilon: float = 1e-2
    ) -> float:
        """``IntegralError(a, b[, params, covmat])``: the integral's error from the parameters'.

        The covariance is ``covmat``, a flat ``npar*npar`` array, or else the
        latest fit's, as ROOT takes it from ``TVirtualFitter``; each
        parameter's effect is the integral's derivative in it.
        """
        from .fitters import LATEST

        kept = np.array(self.GetParameters(), dtype=np.float64)
        given = kept if params is None else np.asarray(params, dtype=np.float64)[: len(kept)]
        chosen = LATEST["result"].covariance if covmat is None else covmat
        cov = np.asarray(chosen, dtype=np.float64).reshape(len(kept), len(kept))
        grad = np.zeros(len(kept))
        for index, value in enumerate(given):
            step = 1e-3 * max(abs(value), 1.0)
            sides = []
            for shift in (step, -step):
                moved = given.copy()
                moved[index] = value + shift
                self.SetParameters(moved)
                sides.append(self.Integral(a, b))
            grad[index] = (sides[0] - sides[1]) / (2 * step)
        self.SetParameters(kept)
        return float(np.sqrt(max(grad @ cov @ grad, 0.0)))

    def Derivative(self, x: float, params: Any = None, eps: float = 0.001) -> float:
        if params is not None:
            self.SetParameters(params)
        return float(self._xrd.derivative(float(x), eps))

    def GetMaximum(self, xmin: float = 0.0, xmax: float = 0.0, *rest: Any) -> float:
        return float(self._xrd.maximum(float(xmin), float(xmax)))

    def GetMinimum(self, xmin: float = 0.0, xmax: float = 0.0, *rest: Any) -> float:
        return float(self._xrd.minimum(float(xmin), float(xmax)))

    def GetMaximumX(self, xmin: float = 0.0, xmax: float = 0.0, *rest: Any) -> float:
        return float(self._xrd.maximum_x(float(xmin), float(xmax)))

    def GetMinimumX(self, xmin: float = 0.0, xmax: float = 0.0, *rest: Any) -> float:
        return float(self._xrd.minimum_x(float(xmin), float(xmax)))

    def GetX(
        self,
        y: float,
        xmin: float = 0.0,
        xmax: float = 0.0,
        epsilon: float = 1e-10,
        maxiter: int = 100,
        logx: bool = False,
    ) -> float:
        """``GetX(y[, xmin, xmax, eps, maxiter, logx])``: solve ``f(x) = y`` on ``[xmin, xmax]``."""
        lo, hi = float(xmin), float(xmax)
        if lo >= hi:
            lo, hi = float(self.GetXmin()), float(self.GetXmax())
        use_log = bool(logx and lo > 0.0 and hi > lo)
        found = _solve_root_bracket(
            lambda x: float(self.Eval(x)) - float(y), lo, hi, float(epsilon), int(maxiter), use_log
        )
        return found if found is not None else float(self._xrd.x_at(float(y), lo, hi))

    def GetRandom(self, *args: Any) -> float:
        """``GetRandom([xmin, xmax][, rng])``: a number distributed as the function."""
        from .randoms import current_generator

        numbers = [float(value) for value in args if isinstance(value, (int, float))]
        given = [value for value in args if hasattr(value, "_xrd") or hasattr(value, "rndm")]
        generator = unwrap(given[0]) if given else current_generator()
        span = (numbers[0], numbers[1]) if len(numbers) >= 2 and numbers[0] < numbers[1] else None
        return float(self._xrd.get_random(rng=generator, range=span))

    def GetQuantiles(self, n: int, xp: Any, p: Any) -> int:
        """``GetQuantiles(n, xp, p)``: where the integral reaches each share ``p``, into ``xp``."""
        shares = np.asarray(getattr(p, "value", p), dtype=np.float64).reshape(-1)[: int(n)]
        try:
            found = self._xrd.quantiles(shares)
        except ValueError as why:
            message("Error", "TF1::GetQuantiles", str(why))
            return 0
        if found.negative:
            message("Warning", "TF1::GetQuantiles",
                    "function:%s has %d negative values: abs assumed",
                    self.GetName(), found.negative)  # fmt: skip
        store_many(xp, found.values.tolist())
        return int(n)

    def Moment(
        self, n: float, a: float, b: float, params: Any = None, epsilon: float = 1e-6
    ) -> float:
        """``Moment(n, a, b)``: the absolute ``n``th moment of the function over ``[a, b]``."""
        from ...function.function import _numerically

        if params is not None:
            self.SetParameters(params)
        weight = _numerically(_one_coordinate(self._xrd, 0.0, 0.0), float(a), float(b), epsilon)
        if weight == 0:
            message("Error", "TF1::Moment", "Integral zero over range")
            return 0.0
        shifted = _numerically(_one_coordinate(self._xrd, n, 0.0), float(a), float(b), epsilon)
        return float(shifted / weight)

    def CentralMoment(
        self, n: float, a: float, b: float, params: Any = None, epsilon: float = 1e-6
    ) -> float:
        """``CentralMoment(n, a, b)``: the absolute ``n``th central moment of the function."""
        from ...function.function import _numerically

        if params is not None:
            self.SetParameters(params)
        weight = _numerically(_one_coordinate(self._xrd, 0.0, 0.0), float(a), float(b), epsilon)
        if weight == 0:
            message("Error", "TF1::Moment", "Integral zero over range")
            return 0.0
        mean = _numerically(
            _one_coordinate(self._xrd, 1.0, 0.0), float(a), float(b), epsilon
        ) / weight
        shifted = _numerically(
            _one_coordinate(self._xrd, n, mean), float(a), float(b), epsilon
        )
        return float(shifted / weight)

    def Mean(self, a: float, b: float, params: Any = None, epsilon: float = 1e-6) -> float:
        return self.Moment(1, a, b, params, epsilon)

    def Variance(self, a: float, b: float, params: Any = None, epsilon: float = 1e-6) -> float:
        return self.CentralMoment(2, a, b, params, epsilon)

    # -- printing, copying, drawing ------------------------------------------------------------

    @unflushed_call
    def Print(self, option: str = "") -> None:
        """``TF1::Print``: a formula's name and expression, or what code it is made of."""
        if self._xrd.formula is not None:
            print(f"Formula based function:     {self.GetName()} ")
            TFormula.Print(self, option)
            return
        print(self._code_line())
        if "V" in str(option).upper():
            self._print_parameters(" %20s =  %10f ")

    def _code_line(self) -> str:
        """What ``Print`` says of a function of code: Python's, or the points ROOT saved of C++."""
        shape = f"Ndim = {self.GetNdim()}, Npar = {self.GetNpar()}"
        if self._xrd._model is not None:
            return f"Compiled based function: {self.GetName()}  based on a functor object.  {shape}"
        saved = len(np.ravel(self._xrd._f1.get("fSave", ())))
        return (
            f"Function based on a list of points from a compiled based function: "
            f"{self.GetName()}.  {shape}, Npx = {saved}"
        )

    def Clone(self, newname: str = "") -> Any:
        """``Clone``: the same function, sharing nothing, and not put in ``gROOT``'s list -
        its histogram, and so its axes' titles, copied as ``TF1::Copy`` copies them."""
        made = wrap(self._xrd.copy(str(newname) if newname else None))
        kept = self.__dict__.get("_histogram")
        if kept is not None:
            made.__dict__["_histogram"] = kept.Clone()
            made.__dict__["_grid"] = self.__dict__.get("_grid")
        return made

    def Copy(self, obj: Any) -> None:
        obj._xrd = self._xrd.copy()

    def DrawCopy(self, option: str = "") -> Any:
        made = self.Clone()
        made.Draw(option)
        return made

    def GetHistogram(self) -> Any:
        """``GetHistogram``: the function sampled at the centres of ``Npx`` bins over its range.

        ROOT keeps the one histogram, so titles set on its axes stay; it is
        sampled afresh each time it is asked for, as ROOT does on each paint.
        """
        from ...hist import Histogram

        low, high = self.GetXmin(), self.GetXmax()
        edges = np.linspace(low, high, self.GetNpx() + 1)
        centres = 0.5 * (edges[1:] + edges[:-1])
        values = np.asarray(self._xrd(centres), dtype=np.float64)
        grid = (low, high, self.GetNpx())
        kept = self.__dict__.get("_histogram")
        if kept is not None and self.__dict__.get("_grid") == grid:
            kept._xrd._cells()[1:-1] = values
        else:
            self.__dict__["_grid"] = grid
            made = Histogram.new(
                "Func", edges, values, title=self.GetTitle(), errors=np.zeros(len(values))
            )
            kept = self.__dict__["_histogram"] = wrap(made)
        kept.SetMinimum(self.GetMinimumStored())
        kept.SetMaximum(self.GetMaximumStored())
        return kept

    def GetXaxis(self) -> Any:
        return self.GetHistogram().GetXaxis()

    def GetYaxis(self) -> Any:
        return self.GetHistogram().GetYaxis()

    def GetZaxis(self) -> Any:
        return self.GetHistogram().GetZaxis()

    def SetMaximum(self, maximum: float = UNSET) -> None:
        """``SetMaximum``: the top of the frame the function is drawn in."""
        self._xrd._f1["fMaximum"] = float(maximum)

    def SetMinimum(self, minimum: float = UNSET) -> None:
        """``SetMinimum``: the bottom of the frame the function is drawn in."""
        self._xrd._f1["fMinimum"] = float(minimum)

    def GetMaximumStored(self) -> float:
        return float(self._xrd._f1.get("fMaximum", UNSET))

    def GetMinimumStored(self) -> float:
        return float(self._xrd._f1.get("fMinimum", UNSET))


def _bisect_root(
    fn: Any, a: float, b: float, fa: float, tol: float, maxiter: int
) -> float:
    """Refine a bracketed sign change on ``[a, b]`` via bisection to ``tol``."""
    left, right, f_left = a, b, fa
    for _ in range(max(maxiter, 1)):
        mid = 0.5 * (left + right)
        if mid in (left, right):
            return mid
        f_mid = float(fn(mid))
        if f_mid == 0.0 or abs(right - left) <= tol:
            return mid
        if (f_left > 0.0) == (f_mid > 0.0):
            left, f_left = mid, f_mid
        else:
            right = mid
    return 0.5 * (left + right)


def _solve_root_bracket(
    fn: Any, lo: float, hi: float, tol: float, maxiter: int, logx: bool
) -> float | None:
    """Locate the first sign change of ``fn`` on ``[lo, hi]`` (linear or log-spaced) and refine."""
    grid = np.geomspace(lo, hi, 200) if logx else np.linspace(lo, hi, 200)
    prev_x = float(grid[0])
    prev_f = float(fn(prev_x))
    if prev_f == 0.0:
        return prev_x
    for raw_x in grid[1:]:
        cur_x = float(raw_x)
        cur_f = float(fn(cur_x))
        if cur_f == 0.0:
            return cur_x
        if (prev_f > 0.0) != (cur_f > 0.0):
            return _bisect_root(fn, prev_x, cur_x, prev_f, tol, maxiter)
        prev_x, prev_f = cur_x, cur_f
    return None


#: ``TF2``'s level not yet given: the painter spreads such levels evenly over the values.
UNSET_LEVEL = -9999.0


def _one_coordinate(
    function: Any, power: float, origin: float
) -> Callable[[Any], np.ndarray[Any, Any]]:
    """``|f(x)| * (x - origin)^power`` as a vectorised function for an integrator."""
    def value(x: Any) -> np.ndarray[Any, Any]:
        points = np.atleast_1d(np.asarray(x, dtype=np.float64))
        values = np.abs(np.asarray(function.evaluate(points), dtype=np.float64))
        if power:
            values = np.power(points - origin, power) * values
        return values

    return value


class _BoxWeighted:
    """A function over a box times powers of its coordinates, for ``box_integral``."""

    def __init__(self, function: Any, terms: tuple[tuple[int, float, float], ...]) -> None:
        self.function = function
        self.terms = terms

    def _xrd(self, *coords: Any) -> np.ndarray[Any, Any]:
        arrays = [np.asarray(coord, dtype=np.float64) for coord in coords]
        spread = np.broadcast_arrays(*arrays)
        shape = spread[0].shape
        points = np.stack([array.ravel() for array in spread], axis=1)
        values = np.asarray(self.function._xrd.evaluate(points), dtype=np.float64).reshape(shape)
        for axis, power, origin in self.terms:
            values = np.power(spread[axis] - origin, power) * values
        return values

    def _counts(self) -> list[int]:
        return [int(count) for count in self.function._counts()]

    def GetNdim(self) -> int:
        return int(self.function.GetNdim())

    def ClassName(self) -> str:
        return str(self.function.ClassName())

    def GetName(self) -> str:
        return str(self.function.GetName())


def _box_norm(function: Any, limits: tuple[float, ...], epsilon: float, label: str) -> float:
    """The integral of a 2-D or 3-D function over a box, reporting ROOT's zero error."""
    norm = box_integral(function, limits, epsilon)
    if norm == 0:
        message("Error", label, "Integral zero over range")
    return norm


def _box_average(
    function: Any,
    limits: tuple[float, ...],
    powers: tuple[float, ...],
    origins: tuple[float, ...],
    epsilon: float,
) -> float:
    """The box integral of a function times each coordinate's shifted power."""
    terms = tuple((axis, powers[axis], origins[axis]) for axis in range(len(powers)))
    return box_integral(_BoxWeighted(function, terms), limits, epsilon)


class TF2(TF1):
    """``TF2``: a function of two variables."""

    CLASS_TITLE = "The Parametric 2-D function"
    DIM = 2

    def SetNpy(self, npy: int = 30) -> None:
        self._xrd.members["fNpy"] = int(npy)

    def GetNpy(self) -> int:
        return int(self._xrd.members.get("fNpy") or 30)

    def GetYmin(self) -> float:
        return self.GetRange()[1]

    def GetYmax(self) -> float:
        return self.GetRange()[1 + self.GetNdim()]

    def GetHistogram(self) -> Any:
        """``TF2::GetHistogram``: a ``TH2F`` "Func" of ``Npx`` by ``Npy`` bins over the ranges,
        each the function at the bin's centre, kept - its axes' titles too - and filled
        afresh each time, as ``CreateHistogram`` fills ROOT's."""
        from .hists import TH2F

        xmin, ymin, xmax, ymax = self.GetRange()
        nx, ny = self.GetNpx(), self.GetNpy()
        grid = (xmin, xmax, ymin, ymax, nx, ny)
        kept = self.__dict__.get("_histogram")
        if kept is None or self.__dict__.get("_grid") != grid:
            kept = TH2F("Func", self.GetTitle(), nx, xmin, xmax, ny, ymin, ymax)
            kept.SetDirectory(0)
            self.__dict__["_grid"], self.__dict__["_histogram"] = grid, kept
        xs = xmin + (np.arange(1, nx + 1) - 0.5) * ((xmax - xmin) / nx)
        ys = ymin + (np.arange(1, ny + 1) - 0.5) * ((ymax - ymin) / ny)
        columns = [np.repeat(xs, ny), np.tile(ys, nx)]
        values = np.asarray(self._xrd._raw(columns, self._xrd.parameters), dtype=np.float64)
        for at, value in enumerate(values):
            kept.SetBinContent(at // ny + 1, at % ny + 1, float(value))
        kept.SetEntries(1)  # ROOT fills one entry of no weight outside, that it count as filled
        kept.SetMinimum(self.GetMinimumStored())
        kept.SetMaximum(self.GetMaximumStored())
        return kept

    def Moment2(
        self,
        nx: float,
        ax: float,
        bx: float,
        ny: float,
        ay: float,
        by: float,
        epsilon: float = 1e-6,
    ) -> float:
        """``Moment2(nx, ax, bx, ny, ay, by)``: a 2-D density's absolute moment over a box."""
        limits = (float(ax), float(bx), float(ay), float(by))
        eps = float(epsilon)
        norm = _box_norm(self, limits, eps, "TF2::Moment2")
        if norm == 0:
            return 0.0
        powers = (float(nx), float(ny))
        return _box_average(self, limits, powers, (0.0, 0.0), eps) / norm

    def CentralMoment2(
        self,
        nx: float,
        ax: float,
        bx: float,
        ny: float,
        ay: float,
        by: float,
        epsilon: float = 1e-6,
    ) -> float:
        """``CentralMoment2(...)``: a 2-D density's central moment over a box."""
        limits = (float(ax), float(bx), float(ay), float(by))
        eps = float(epsilon)
        norm = _box_norm(self, limits, eps, "TF2::CentralMoment2")
        if norm == 0:
            return 0.0
        xbar = 0.0
        if nx != 0:
            xbar = _box_average(self, limits, (1.0, 0.0), (0.0, 0.0), eps) / norm
        ybar = 0.0
        if ny != 0:
            ybar = _box_average(self, limits, (0.0, 1.0), (0.0, 0.0), eps) / norm
        powers = (float(nx), float(ny))
        return _box_average(self, limits, powers, (xbar, ybar), eps) / norm

    def Mean2X(
        self, ax: float, bx: float, ay: float, by: float, epsilon: float = 1e-6
    ) -> float:
        return self.Moment2(1, ax, bx, 0, ay, by, epsilon)

    def Mean2Y(
        self, ax: float, bx: float, ay: float, by: float, epsilon: float = 1e-6
    ) -> float:
        return self.Moment2(0, ax, bx, 1, ay, by, epsilon)

    def Variance2X(
        self, ax: float, bx: float, ay: float, by: float, epsilon: float = 1e-6
    ) -> float:
        return self.CentralMoment2(2, ax, bx, 0, ay, by, epsilon)

    def Variance2Y(
        self, ax: float, bx: float, ay: float, by: float, epsilon: float = 1e-6
    ) -> float:
        return self.CentralMoment2(0, ax, bx, 2, ay, by, epsilon)

    def Covariance2XY(
        self, ax: float, bx: float, ay: float, by: float, epsilon: float = 1e-6
    ) -> float:
        return self.CentralMoment2(1, ax, bx, 1, ay, by, epsilon)

    def _counts(self) -> list[int]:
        return [self.GetNpx(), self.GetNpy()]

    def Save(self, xmin: Any, xmax: Any, ymin: Any, ymax: Any, zmin: Any = 0.0,
             zmax: Any = 0.0) -> None:
        """``Save(xmin, xmax, ymin, ymax, zmin, zmax)``: the function sampled on a grid for
        ``GetSave``; see :mod:`.funcsave`."""
        from .funcsave import sample

        dim = self.GetNdim()
        found = self.GetRange()
        own = [(found[d], found[d + dim]) for d in range(dim)]
        evaluate = partial(self._xrd._raw, params=self._xrd.parameters)
        self.__dict__["_save"] = sample(evaluate, (xmin, xmax, ymin, ymax, zmin, zmax), own,
                                        self._counts())

    def GetSave(self, x: Any) -> float:
        """``GetSave(x)``: the saved samples interpolated at ``x``, zero outside them."""
        from .funcsave import interpolate

        return interpolate(self.__dict__.get("_save"), [x[d] for d in range(self.GetNdim())])

    def SetContour(self, nlevels: Any = 20, levels: Any = None) -> None:
        """``SetContour(n[, levels])``: the levels the function is drawn with - those given,
        or ``n`` of them, ROOT's ``-9999`` each until the painter spreads them evenly."""
        count = max(int(nlevels), 0)
        given = levels is not None
        chosen = [float(levels[i]) for i in range(count)] if given else [UNSET_LEVEL] * count
        self._xrd.members["fContour"] = np.asarray(chosen, dtype=np.float64)

    def _levels(self) -> np.ndarray[Any, Any]:
        found = self._xrd.members.get("fContour")
        return np.zeros(0) if found is None else np.asarray(found)

    def GetContour(self, levels: Any = None) -> int:
        found = self._levels()
        for i in range(len(found) if levels is not None else 0):
            levels[i] = float(found[i])
        return len(found)

    def GetContourLevel(self, level: Any) -> float:
        found = self._levels()
        return float(found[int(level)]) if 0 <= int(level) < len(found) else 0.0

    def SetContourLevel(self, level: Any, value: Any) -> None:
        """``SetContourLevel(i, value)``: one level set, the function's levels the user's."""
        found = self._xrd.members.get("fContour")
        if found is not None and 0 <= int(level) < len(found):
            found[int(level)] = float(value)

    def _cells(self) -> Cells | None:
        """The table a point is drawn from, made once for the function as it is - as
        ``fIntegral`` is, until a parameter, the range or the number of cells changes."""
        key = (tuple(self._xrd.parameters), self.GetRange(), tuple(self._counts()))
        held = self.__dict__.get("_table")
        if held is None or held[0] != key:
            held = self.__dict__["_table"] = (key, cells(self))
        found: Cells | None = held[1]
        return found

    def _drawn(self, into: tuple[Any, ...], rng: Any) -> tuple[float, ...]:
        """A point drawn, put where it was asked for; nothing is put of a function of nought."""
        from .randoms import current_generator

        table = self._cells()
        if table is None:
            return (0.0,) * self.GetNdim()
        point = drawn(table, unwrap(rng) if rng is not None else current_generator())
        for held, value in zip(into, point, strict=True):
            store(held, value)
        return tuple(point)

    def GetRandom2(self, x: Any = None, y: Any = None, rng: Any = None) -> tuple[float, ...]:
        """``GetRandom2(x, y)``: a point distributed as the function, by ROOT's grid of cells."""
        return self._drawn((x, y), rng)


class TF3(TF2):
    """``TF3``: a function of three variables."""

    CLASS_TITLE = "The Parametric 3-D function"
    DIM = 3

    def SetNpz(self, npz: int = 30) -> None:
        self._xrd.members["fNpz"] = int(npz)

    def GetNpz(self) -> int:
        return int(self._xrd.members.get("fNpz") or 30)

    def Moment3(
        self,
        nx: float,
        ax: float,
        bx: float,
        ny: float,
        ay: float,
        by: float,
        nz: float,
        az: float,
        bz: float,
        epsilon: float = 1e-6,
    ) -> float:
        """``Moment3(nx, ax, bx, ny, ay, by, nz, az, bz)``: a 3-D density's moment over a box."""
        limits = (float(ax), float(bx), float(ay), float(by), float(az), float(bz))
        eps = float(epsilon)
        norm = _box_norm(self, limits, eps, "TF3::Moment3")
        if norm == 0:
            return 0.0
        powers = (float(nx), float(ny), float(nz))
        return _box_average(self, limits, powers, (0.0, 0.0, 0.0), eps) / norm

    def CentralMoment3(
        self,
        nx: float,
        ax: float,
        bx: float,
        ny: float,
        ay: float,
        by: float,
        nz: float,
        az: float,
        bz: float,
        epsilon: float = 1e-6,
    ) -> float:
        """``CentralMoment3(...)``: a 3-D density's central moment over a box."""
        limits = (float(ax), float(bx), float(ay), float(by), float(az), float(bz))
        eps = float(epsilon)
        norm = _box_norm(self, limits, eps, "TF3::CentralMoment3")
        if norm == 0:
            return 0.0
        xbar = 0.0
        if nx != 0:
            xbar = _box_average(self, limits, (1.0, 0.0, 0.0), (0.0, 0.0, 0.0), eps) / norm
        ybar = 0.0
        if ny != 0:
            ybar = _box_average(self, limits, (0.0, 1.0, 0.0), (0.0, 0.0, 0.0), eps) / norm
        zbar = 0.0
        if nz != 0:
            zbar = _box_average(self, limits, (0.0, 0.0, 1.0), (0.0, 0.0, 0.0), eps) / norm
        powers = (float(nx), float(ny), float(nz))
        return _box_average(self, limits, powers, (xbar, ybar, zbar), eps) / norm

    def Mean3X(
        self,
        ax: float,
        bx: float,
        ay: float,
        by: float,
        az: float,
        bz: float,
        epsilon: float = 1e-6,
    ) -> float:
        return self.Moment3(1, ax, bx, 0, ay, by, 0, az, bz, epsilon)

    def Mean3Y(
        self,
        ax: float,
        bx: float,
        ay: float,
        by: float,
        az: float,
        bz: float,
        epsilon: float = 1e-6,
    ) -> float:
        return self.Moment3(0, ax, bx, 1, ay, by, 0, az, bz, epsilon)

    def Mean3Z(
        self,
        ax: float,
        bx: float,
        ay: float,
        by: float,
        az: float,
        bz: float,
        epsilon: float = 1e-6,
    ) -> float:
        return self.Moment3(0, ax, bx, 0, ay, by, 1, az, bz, epsilon)

    def Variance3X(
        self,
        ax: float,
        bx: float,
        ay: float,
        by: float,
        az: float,
        bz: float,
        epsilon: float = 1e-6,
    ) -> float:
        return self.CentralMoment3(2, ax, bx, 0, ay, by, 0, az, bz, epsilon)

    def Variance3Y(
        self,
        ax: float,
        bx: float,
        ay: float,
        by: float,
        az: float,
        bz: float,
        epsilon: float = 1e-6,
    ) -> float:
        return self.CentralMoment3(0, ax, bx, 2, ay, by, 0, az, bz, epsilon)

    def Variance3Z(
        self,
        ax: float,
        bx: float,
        ay: float,
        by: float,
        az: float,
        bz: float,
        epsilon: float = 1e-6,
    ) -> float:
        return self.CentralMoment3(0, ax, bx, 0, ay, by, 2, az, bz, epsilon)

    def Covariance3XY(
        self,
        ax: float,
        bx: float,
        ay: float,
        by: float,
        az: float,
        bz: float,
        epsilon: float = 1e-6,
    ) -> float:
        return self.CentralMoment3(1, ax, bx, 1, ay, by, 0, az, bz, epsilon)

    def Covariance3XZ(
        self,
        ax: float,
        bx: float,
        ay: float,
        by: float,
        az: float,
        bz: float,
        epsilon: float = 1e-6,
    ) -> float:
        return self.CentralMoment3(1, ax, bx, 0, ay, by, 1, az, bz, epsilon)

    def Covariance3YZ(
        self,
        ax: float,
        bx: float,
        ay: float,
        by: float,
        az: float,
        bz: float,
        epsilon: float = 1e-6,
    ) -> float:
        return self.CentralMoment3(0, ax, bx, 1, ay, by, 1, az, bz, epsilon)

    def GetRandom3(
        self, x: Any = None, y: Any = None, z: Any = None, rng: Any = None
    ) -> tuple[float, ...]:
        """``GetRandom3(x, y, z)``: a point distributed as the function, by ROOT's grid."""
        return self._drawn((x, y, z), rng)

    def GetZmin(self) -> float:
        return self.GetRange()[2]

    def _counts(self) -> list[int]:
        return [self.GetNpx(), self.GetNpy(), self.GetNpz()]

    def GetZmax(self) -> float:
        return self.GetRange()[5]


for _cls in (TF1, TF2, TF3, TFormula):
    register(_cls.__name__, factory=partial(adopt, _cls))
