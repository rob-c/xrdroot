"""3-D OpenGL visual objects: ``TGLVertex3``, ``TGLTH3Composition``, ``TGLParametricEquation``."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ...formula import compile_formula
from ..core.objects import TNamed

__all__ = ["TGLVertex3", "TGLTH3Composition", "TGLParametricEquation"]


class TGLVertex3:
    """``TGLVertex3``: mutable 3-D vertex passed to parametric surface callbacks."""

    def __init__(self, x: float = 0.0, y: float = 0.0, z: float = 0.0) -> None:
        self._x = float(x)
        self._y = float(y)
        self._z = float(z)

    def X(self) -> float:
        return self._x

    def Y(self) -> float:
        return self._y

    def Z(self) -> float:
        return self._z

    def SetX(self, value: float) -> None:
        self._x = float(value)

    def SetY(self, value: float) -> None:
        self._y = float(value)

    def SetZ(self, value: float) -> None:
        self._z = float(value)


class TGLTH3Composition(TNamed):
    """``TGLTH3Composition``: composite 3-D histogram scene (boxes and/or spheres)."""

    kBox = 0
    kSphere = 1

    def __init__(self, name: str = "TGLTH3Composition", title: str = "") -> None:
        super().__init__(str(name), str(title))
        self._hists: list[tuple[Any, int]] = []

    def AddTH3(self, hist: Any, opt: int = kBox) -> None:
        """``AddTH3(hist[, opt])``: register a ``TH3`` with box or sphere rendering style."""
        self._hists.append((hist, int(opt)))

    def GetHists(self) -> list[tuple[Any, int]]:
        """Registered ``(hist, style)`` pairs in addition order."""
        return list(self._hists)

    def Draw(self, option: Any = "") -> None:
        """``Draw([option])``: attach this composition to the active pad."""
        super().Draw(str(option))


def _eval_parametric(
    expr: str, u: np.ndarray[Any, Any], v: np.ndarray[Any, Any]
) -> np.ndarray[Any, Any]:
    """Evaluate a parametric coordinate formula over ``(u, v)`` grids."""
    cleaned = str(expr).replace("^", "**")
    compiled = compile_formula(cleaned, ("u", "v", "pi"))
    cols = {"u": u.ravel(), "v": v.ravel(), "pi": np.full(u.size, math.pi, dtype=np.float64)}
    return np.asarray(compiled.evaluate(cols), dtype=np.float64).reshape(u.shape)


def _parse_parametric(
    args: tuple[Any, ...],
) -> tuple[Any, tuple[str, str, str], tuple[float, float], tuple[float, float]]:
    """Parse either ``(fn, umin, umax, vmin, vmax)`` or ``(x, y, z, umin, umax, vmin, vmax)``."""
    if len(args) == 5 and callable(args[0]):
        fn, u_min, u_max, v_min, v_max = args
        return fn, ("", "", ""), (float(u_min), float(u_max)), (float(v_min), float(v_max))
    if len(args) == 7:
        x_eq, y_eq, z_eq, u_min, u_max, v_min, v_max = args
        return (
            None,
            (str(x_eq), str(y_eq), str(z_eq)),
            (float(u_min), float(u_max)),
            (float(v_min), float(v_max)),
        )
    raise TypeError("TGLParametricEquation expects (name, fn, u0, u1, v0, v1) or 3 formula strings")


class TGLParametricEquation(TNamed):
    """``TGLParametricEquation``: 3-D parametric surface ``(x(u,v), y(u,v), z(u,v))``."""

    def __init__(self, name: Any, *args: Any) -> None:
        super().__init__(str(name), str(name))
        self._fn, self._eqs, self._u_range, self._v_range = _parse_parametric(args)

    def GetURange(self) -> tuple[float, float]:
        """Parameter domain ``(u_min, u_max)``."""
        return self._u_range

    def GetVRange(self) -> tuple[float, float]:
        """Parameter domain ``(v_min, v_max)``."""
        return self._v_range

    def EvalVertex(self, u: float, v: float) -> tuple[float, float, float]:
        """Evaluate one surface point ``(x, y, z)`` at ``(u, v)``."""
        if self._fn is not None:
            dst = TGLVertex3()
            self._fn(dst, float(u), float(v))
            return dst.X(), dst.Y(), dst.Z()
        u_arr = np.array([float(u)], dtype=np.float64)
        v_arr = np.array([float(v)], dtype=np.float64)
        return (
            float(_eval_parametric(self._eqs[0], u_arr, v_arr)[0]),
            float(_eval_parametric(self._eqs[1], u_arr, v_arr)[0]),
            float(_eval_parametric(self._eqs[2], u_arr, v_arr)[0]),
        )

    def GetMesh(
        self, nu: int = 24, nv: int = 24
    ) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any], np.ndarray[Any, Any]]:
        """Sample ``(X, Y, Z)`` coordinate grids across ``[u_min, u_max] x [v_min, v_max]``."""
        u_lin = np.linspace(self._u_range[0], self._u_range[1], int(nu))
        v_lin = np.linspace(self._v_range[0], self._v_range[1], int(nv))
        uu, vv = np.meshgrid(u_lin, v_lin, indexing="ij")
        if self._fn is not None:
            pairs = zip(uu.ravel(), vv.ravel(), strict=True)
            pts = [self.EvalVertex(float(u), float(v)) for u, v in pairs]
            arr = np.asarray(pts, dtype=np.float64).reshape((*uu.shape, 3))
            return arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
        return (
            _eval_parametric(self._eqs[0], uu, vv),
            _eval_parametric(self._eqs[1], uu, vv),
            _eval_parametric(self._eqs[2], uu, vv),
        )

    def Draw(self, option: Any = "") -> None:
        """``Draw([option])``: attach this parametric surface to the active pad."""
        super().Draw(str(option))
