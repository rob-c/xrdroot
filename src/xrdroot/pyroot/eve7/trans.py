"""``REveTrans``: where an element is put, as ROOT's sixteen numbers and the turns of them."""

from __future__ import annotations

from typing import Any

import numpy as np

from ...eve import trans as engine
from ...eve.algebra import single
from ...geom import Matrix
from ..core.objects import TObject
from ..core.vectors import TVector3
from .base import Rooted, accessors
from .vectors import triple

__all__ = ["REveTrans", "fill"]


def fill(target: Any, values: Any) -> None:
    """Write ``values`` into an array a macro passed for them."""
    for i, value in enumerate(values):
        target[i] = value


class _Entry(float):
    """One number of a placement, as C++'s reference to it is: a value, and where it is."""

    def of(self, whole: REveTrans, i: int, j: int) -> _Entry:
        self._whole, self._at = whole, (i, j)
        return self

    def _assign(self, value: Any) -> None:
        self._whole.matrix[self._at] = value


@accessors(EditTrans=bool, EditRotation=bool, EditScale=bool, UseTrans=bool)
class REveTrans(Rooted, TObject):
    """``REveTrans``: three axes and a place, held column by column in ``Array()``."""

    def __init__(self, *given: Any) -> None:
        TObject.__init__(self)
        self.fM = np.eye(4).reshape(16)
        self._told_angles = (0.0, 0.0, 0.0), np.eye(3)
        self.fUseTrans = True
        self.fEditTrans, self.fEditRotation, self.fEditScale = False, True, True
        if given:
            self.SetFrom(given[0])

    @property
    def matrix(self) -> Any:
        """The numbers as rows and columns; writing to it writes to them."""
        return self.fM.reshape(4, 4).T

    def _becomes(self, matrix: Any) -> None:
        self.matrix[...] = matrix

    # -- as a whole

    def UnitTrans(self) -> None:
        self._becomes(np.eye(4))

    def ZeroTrans(self, w: float = 1.0) -> None:
        self._becomes(np.diag([0.0, 0.0, 0.0, w]))

    def UnitRot(self) -> None:
        self.matrix[:3, :3] = np.eye(3)

    def SetTrans(self, other: REveTrans, copy_angles: bool = True) -> None:
        del copy_angles
        self.fM[:] = other.fM
        self._told_angles = other._told_angles

    _assign = SetTrans

    def SetFromArray(self, values: Any) -> None:
        self.fM[:] = [float(values[i]) for i in range(16)]

    def SetFrom(self, source: Any) -> None:
        """``SetFrom``: another placement, sixteen numbers, or a geometry's matrix."""
        if isinstance(source, REveTrans):
            self.SetTrans(source)
        elif hasattr(source, "GetRotationMatrix"):
            self.UnitTrans()
            self.matrix[:3, :3] = np.reshape(source.GetRotationMatrix(), (3, 3))
            self.matrix[:3, 3] = source.GetTranslation()
        else:
            self.SetFromArray(source)

    def SetGeoHMatrix(self, target: Any) -> None:
        """``SetGeoHMatrix``: put the placement into a geometry's matrix."""
        target._set(Matrix(self.matrix[:3, :3].copy(), [float(x) for x in self.matrix[:3, 3]]))

    def Array(self) -> Any:
        return self.fM

    def ArrX(self) -> Any:
        return self.fM[:4]

    def ArrY(self) -> Any:
        return self.fM[4:8]

    def ArrZ(self) -> Any:
        return self.fM[8:12]

    def ArrT(self) -> Any:
        return self.fM[12:]

    def Invert(self) -> float:
        """``Invert``: undo the placement; the determinant it had."""
        made, size = engine.inverse(self.matrix.copy())
        if size == 0:
            raise ValueError("REveTrans::Invert matrix is singular.")
        self._becomes(made)
        return size

    def MultLeft(self, other: REveTrans) -> None:
        self._becomes(other.matrix @ self.matrix)

    def MultRight(self, other: REveTrans) -> None:
        self._becomes(self.matrix @ other.matrix)

    def __imul__(self, other: REveTrans) -> REveTrans:
        self.MultRight(other)
        return self

    def __mul__(self, other: REveTrans) -> REveTrans:
        made = REveTrans(self)
        made.MultRight(other)
        return made

    def TransposeRotationPart(self) -> None:
        self.matrix[:3, :3] = self.matrix[:3, :3].T.copy()

    # -- turned and moved: in its own frame (LF), its parent's (PF), or another's

    def SetupRotation(self, i: int, j: int, angle: float) -> None:
        """``SetupRotation``: the four numbers that turn axis ``i`` towards ``j``, and the rest as
        they were."""
        if i != j:
            at = np.ix_([i - 1, j - 1], [i - 1, j - 1])
            self.matrix[at] = engine.rotation(i, j, angle)[at]

    def OrtoNorm3(self) -> None:
        self._becomes(engine.square(self.matrix))

    def SetupFromToVec(self, start: Any, end: Any) -> None:
        self._becomes(engine.from_to(triple(start), triple(end)))

    def Move3LF(self, x: float, y: float, z: float) -> None:
        self.matrix[:3, 3] += self.matrix[:3, :3] @ np.array([x, y, z], float)

    def MoveLF(self, axis: int, amount: float) -> None:
        self.matrix[:3, 3] += float(amount) * self.matrix[:3, axis - 1]

    def RotateLF(self, i: int, j: int, angle: float) -> None:
        self._becomes(self.matrix @ engine.rotation(i, j, angle))

    def Move3PF(self, x: float, y: float, z: float) -> None:
        self.matrix[:3, 3] += np.array([x, y, z], float)

    def MovePF(self, axis: int, amount: float) -> None:
        self.matrix[axis - 1, 3] += float(amount)

    def RotatePF(self, i: int, j: int, angle: float) -> None:
        self._becomes(engine.rotation(i, j, angle) @ self.matrix)

    def Move3(self, frame: REveTrans, x: float, y: float, z: float) -> None:
        self.matrix[:3, 3] += frame.matrix[:3, :3] @ np.array([x, y, z], float)

    def Move(self, frame: REveTrans, axis: int, amount: float) -> None:
        self.matrix[:3, 3] += float(amount) * frame.matrix[:3, axis - 1]

    # -- one number, or one column

    def __call__(self, i: int, j: int) -> float:
        return float(self.matrix[i - 1, j - 1])

    def __setcall__(self, i: int, j: int, value: Any) -> None:
        self.matrix[i - 1, j - 1] = value

    def CM(self, i: int, j: int) -> _Entry:
        """``CM``: the number in a row and a column counted from zero, which can be set."""
        return _Entry(self.matrix[i, j]).of(self, i, j)

    def __getitem__(self, i: int) -> float:
        return float(self.fM[i])

    def __setitem__(self, i: int, value: Any) -> None:
        self.fM[i] = value

    def SetBaseVec(self, b: int, *given: Any) -> None:
        self.matrix[:3, b - 1] = triple(*given)

    def GetBaseVec(self, b: int, target: Any = None) -> Any:
        """``GetBaseVec``: an axis as a ``TVector3``, or put into the one given."""
        return self._told(self.matrix[:3, b - 1], target)

    def SetPos(self, *given: Any) -> None:
        source = given[0].matrix[:3, 3] if isinstance(given[0], REveTrans) else triple(*given)
        self.matrix[:3, 3] = source

    def GetPos(self, *targets: Any) -> Any:
        """``GetPos``: the place as a ``TVector3``, or put into the vector, the array or the
        three numbers given."""
        place = self.matrix[:3, 3]
        if len(targets) < 2:
            return self._told(place, *targets)
        for cell, value in zip(targets, place, strict=True):
            cell.value = float(value)
        return None

    def _told(self, column: Any, target: Any = None) -> Any:
        values = [float(x) for x in column]
        if target is None:
            return TVector3(*values)
        return target.SetXYZ(*values) if hasattr(target, "SetXYZ") else fill(target, values)

    # -- angles and sizes

    def SetRotByAngles(self, a1: float, a2: float, a3: float) -> None:
        """``SetRotByAngles``: turns about z, y and x, which are kept as they were given."""
        told = single(a1), single(a2), single(a3)
        self.matrix[:3, :3] = engine.from_angles(*told)
        self._told_angles = told, self.matrix[:3, :3].copy()

    def SetRotByAnyAngles(self, a1: float, a2: float, a3: float, pattern: Any) -> None:
        """``SetRotByAnyAngles``: turns about the axes a pattern such as ``"zYx"`` names."""
        self.matrix[:3, :3] = engine.euler(str(pattern), [single(a1), single(a2),
                                                                single(a3)])[:3, :3]

    def GetRotAngles(self, target: Any) -> None:
        """``GetRotAngles``: those it was given while it is still turned so, and else those its
        axes are at."""
        told, turned = self._told_angles
        same = np.array_equal(turned, self.matrix[:3, :3])
        fill(target, told if same else engine.angles(self.matrix))

    def Scale(self, x: float, y: float, z: float) -> None:
        self.matrix[:3, :3] *= np.array([x, y, z], float)

    def SetScale(self, x: float, y: float, z: float) -> None:
        self._becomes(engine.with_scales(self.matrix, (float(x), float(y), float(z))))

    def SetScaleX(self, x: float) -> None:
        self.SetScale(x, *engine.scales(self.matrix)[1:])

    def SetScaleY(self, y: float) -> None:
        x, _, z = engine.scales(self.matrix)
        self.SetScale(x, y, z)

    def SetScaleZ(self, z: float) -> None:
        self.SetScale(*engine.scales(self.matrix)[:2], z)

    def GetScale(self, x: Any, y: Any, z: Any) -> None:
        """``GetScale``: how long each axis is, put into the three given."""
        x.value, y.value, z.value = engine.scales(self.matrix)

    def Unscale(self, *sizes: Any) -> float | None:
        """``Unscale``: make each axis of length one; how long they were, which is put into the
        three given, or on average where none are."""
        found = engine.scales(self.matrix)
        self.SetScale(1, 1, 1)
        for cell, size in zip(sizes, found, strict=False):
            cell.value = size
        return None if sizes else sum(found) / 3

    def IsScale(self, low: float = 0.9, high: float = 1.1) -> bool:
        size = abs(float(np.linalg.det(self.matrix[:3, :3])))
        return not low <= size <= high

    # -- applied

    def MultiplyIP(self, v: Any, w: float = 1) -> None:
        """``MultiplyIP``: take a point - or, with ``w`` of zero, a direction - through it."""
        values = self._through(v, w)
        v.SetXYZ(*values) if hasattr(v, "SetXYZ") else fill(v, values)

    def Multiply(self, v: Any, *given: Any) -> Any:
        """``Multiply``: a point taken through it, which is put into the array given if one is."""
        if given and hasattr(given[0], "__len__"):
            return fill(given[0], self._through(v, *given[1:]))
        return TVector3(*self._through(v, *given))

    def _through(self, v: Any, w: float = 1) -> list[float]:
        moved = self.matrix @ np.array([*triple(v), w])
        return [float(x) for x in moved[:3]]

    def RotateIP(self, v: Any) -> None:
        self.MultiplyIP(v, 0)

    def Rotate(self, v: Any, *turned: Any) -> Any:
        """``Rotate``: a direction taken through it, or itself turned in another's frame."""
        if not turned:
            return self.Multiply(v, 0)
        turn = engine.rotation(int(turned[0]), int(turned[1]), float(turned[2]))
        return self._becomes(v.matrix @ turn @ np.linalg.inv(v.matrix) @ self.matrix)

    def Print(self, option: Any = "") -> None:
        del option
        for row in self.matrix:
            print("".join(f"{x:8.3f} " for x in row[:3]) + f"| {row[3]:8.3f}")
