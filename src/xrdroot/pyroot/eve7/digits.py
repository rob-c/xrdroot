"""``REveDigitSet`` and ``REveBoxSet``: thousands of small boxes or cones, each with a value.

A digit is where its box is, and a value that is either a colour or is given one by a palette.
All of one set are of one kind, which decides what each takes in the buffer the page gets: the
corners of a box of its own, or a place and a size in a texture one shape is drawn from.
"""

from __future__ import annotations

import math
from typing import Any, TypeAlias

import numpy as np

from ...eve.algebra import length, single, times
from ...eve.buffers import texture_size
from .aunts import REveSecondarySelectable
from .base import Rooted, accessors
from .element import REveElement
from .palette import REveRGBAPalette, colored, rgba_of
from .vectors import triple

__all__ = ["REveBoxSet", "REveDigitSet", "REveFrameBox"]

#: The value of a digit that was given none, where values are looked up in a palette.
NO_VALUE = -(2**31)


class DigitBase_t(Rooted):
    """``REveDigitSet::DigitBase_t``: a digit's value, and the numbers that place it."""

    def __init__(self, value: int, numbers: Any) -> None:
        self.fValue, self.fUserData = value, None
        self.numbers = tuple(single(x) for x in numbers)


#: The digit's class by a name that :class:`REveDigitSet` has no member of.
Digit: TypeAlias = DigitBase_t


def _unannounced(box: Any) -> None:
    """A frame tells no one that its colour has changed: a page is told of it with the set."""


@accessors(FrameWidth=float, FrameFill=bool, DrawBack=bool)
class REveFrameBox(Rooted):
    """``REveFrameBox``: the frame round a set of digits: four corners or eight."""

    kFT_None, kFT_Quad, kFT_Box = range(3)

    def __init__(self) -> None:
        self.fFrameType = self.kFT_None
        self.fFramePoints: list[float] = []
        self.fFrameWidth, self.fFrameColor, self.fBackColor = 1.0, 1, 0
        self.fFrameRGBA, self.fBackRGBA = (0, 0, 0, 255), (255, 255, 255, 255)
        self.fFrameFill = self.fDrawBack = False

    GetFrameColor, GetFrameRGBA, SetFrameColor, SetFrameColorRGBA = colored("Frame", _unannounced)
    GetBackColor, GetBackRGBA, SetBackColor, SetBackColorRGBA = colored("Back", _unannounced)

    def _framed(self, kind: int, points: Any) -> None:
        self.fFrameType = kind
        self.fFramePoints = [single(x) for point in points for x in point]

    def SetAAQuadXY(self, x: Any, y: Any, z: Any, dx: Any, dy: Any) -> None:
        self._framed(self.kFT_Quad, [(x, y, z), (x + dx, y, z), (x + dx, y + dy, z),
                                     (x, y + dy, z)])  # fmt: skip

    def SetAAQuadXZ(self, x: Any, y: Any, z: Any, dx: Any, dz: Any) -> None:
        self._framed(self.kFT_Quad, [(x, y, z), (x + dx, y, z), (x + dx, y, z + dz),
                                     (x, y, z + dz)])  # fmt: skip

    def SetQuadByPoints(self, points: Any, count: int) -> None:
        self._framed(self.kFT_Quad, [tuple(points[3 * i + k] for k in range(3))
                                     for i in range(int(count))])  # fmt: skip

    def SetAABox(self, x: Any, y: Any, z: Any, dx: Any, dy: Any, dz: Any) -> None:
        self._framed(self.kFT_Box, [(x + i * dx, y + j * dy, z + k * dz) for k in (0, 1)
                                    for i, j in ((0, 1), (1, 1), (1, 0), (0, 0))])  # fmt: skip

    def SetAABoxCenterHalfSize(self, x: Any, y: Any, z: Any, dx: Any, dy: Any,
                               dz: Any) -> None:  # fmt: skip
        self.SetAABox(x - dx, y - dy, z - dz, 2 * dx, 2 * dy, 2 * dz)

    def GetFrameType(self) -> int:
        return self.fFrameType

    def GetFrameSize(self) -> int:
        return len(self.fFramePoints)

    def GetFramePoints(self) -> list[float]:
        return self.fFramePoints


@accessors(AntiFlick=bool, DetIdsAsSecondaryIndices=bool, SelectViaFrame=bool,
           HighlightFrame=bool, RenderMode=int, DisableLighting=bool, HistoButtons=bool,
           EmitSignals=bool, CallbackFoo=lambda x: x, TooltipCBFoo=lambda x: x)  # fmt: skip
class REveDigitSet(REveSecondarySelectable, REveElement):
    """``REveDigitSet``: digits of one kind, with the palette their values are shown by."""

    DigitBase_t = DigitBase_t
    kRM_AsIs, kRM_Line, kRM_Fill = range(3)

    def __init__(self, name: Any = "REveDigitSet", title: Any = "") -> None:
        super().__init__(name, title)
        self.digits: list[Digit] = []
        self.fChunk, self.fCapacity = 1, 0
        self.fDigitIds: dict[int, Any] = {}
        self.fDefaultValue, self.fColor = NO_VALUE, 1
        self.fValueIsColor = self.fSingleColor = self.fDetIdsAsSecondaryIndices = False
        self.fAntiFlick = True
        self.fFrame: Any = None
        self.fPalette: Any = None
        self.fRenderMode = self.kRM_Fill
        self.fSelectViaFrame = self.fHighlightFrame = self.fDisableLighting = False
        self.fHistoButtons, self.fEmitSignals = True, False
        self.fCallbackFoo = self.fTooltipCBFoo = None
        self.fLastIdx = -1

    # -- its digits

    def _emptied(self, values_are_colors: Any, chunk: int) -> None:
        self.fValueIsColor = bool(values_are_colors)
        self.fDefaultValue = 0 if values_are_colors else NO_VALUE
        self.digits, self.fCapacity, self.fChunk = [], 0, max(int(chunk), 1)
        self.fDigitIds, self.fLastIdx = {}, -1

    def _added(self, numbers: Any) -> None:
        """A digit more; room is made for a chunk of them at a time."""
        self.digits.append(DigitBase_t(self.fDefaultValue, numbers))
        self.fLastIdx = len(self.digits) - 1
        if len(self.digits) > self.fCapacity:
            self.fCapacity += self.fChunk

    def RefitPlex(self) -> None:
        """``RefitPlex``: keep no more room than there are digits."""
        self.fCapacity = len(self.digits)

    def GetDigit(self, at: int) -> Digit:
        return self.digits[int(at)]

    def SetCurrentDigit(self, at: int) -> None:
        """``SetCurrentDigit``: the digit the calls after this are about."""
        self.fLastIdx = int(at)

    def DigitValue(self, value: Any) -> None:
        self.digits[self.fLastIdx].fValue = int(value)

    def DigitColor(self, *given: Any) -> None:
        """``DigitColor``: the last digit's colour: one of ROOT's and how transparent, or the
        four bytes of one."""
        if len(given) == 1 and hasattr(given[0], "__len__"):
            given = tuple(given[0][i] for i in range(4))
        red, green, blue, alpha = (
            rgba_of(*given) if len(given) < 3 else (*(int(x) for x in given), 255)[:4])
        self.digits[self.fLastIdx].fValue = red | green << 8 | blue << 16 | alpha << 24

    def DigitId(self, *given: Any) -> None:
        """``DigitId``: an object to go with the last digit, or with one of a number."""
        at = int(given[0]) if len(given) == 2 else self.fLastIdx
        self.fDigitIds[at] = given[-1]

    def GetId(self, at: int) -> Any:
        return self.fDigitIds.get(int(at))

    def ScanMinMaxValues(self, low: Any, high: Any) -> None:
        """``ScanMinMaxValues``: the least and the greatest value, put into the two given."""
        values = [digit.fValue for digit in self.digits] or [0]
        low.value, high.value = min(values), max(values)

    # -- their colours

    def UseSingleColor(self) -> None:
        self.fSingleColor = True

    def SetMainColorPtr(self, color: Any) -> None:
        """``SetMainColorPtr``: have a main colour of its own, which a set otherwise has not, to
        begin with the one pointed to."""
        self.SetupDefaultColorAndTransparency(color.value, self.fCanEditMainColor, True)

    def SetMainColor(self, color: Any) -> None:
        if self.fSingleColor:
            self.fColor = int(color)
            self.StampObjProps()
        super().SetMainColor(color)

    def GetValueIsColor(self) -> bool:
        return self.fValueIsColor

    def GetPalette(self) -> Any:
        return self.fPalette

    def SetPalette(self, palette: Any) -> None:
        if self.fPalette is not None:
            self.fPalette.RemoveNiece(self)
        self.fPalette = palette
        if palette is not None:
            palette.AddNiece(self)

    def AssertPalette(self) -> Any:
        """``AssertPalette``: the palette, made to fit the values where there was none."""
        if self.fPalette is None:
            made = REveRGBAPalette()
            if not self.fValueIsColor:
                values = [digit.fValue for digit in self.digits] or [0]
                made.SetLimits(min(values), max(values))
                made.SetMinMax(min(values), max(values))
            self.SetPalette(made)
        return self.fPalette

    def IsDigitVisible(self, digit: Digit) -> bool:
        """``IsDigitVisible``: one of no colour, or of a value its palette cuts off, is not."""
        if self.fSingleColor:
            return True
        if self.fValueIsColor:
            return digit.fValue != 0
        if self.fPalette is not None:
            return bool(self.fPalette.shows(digit.fValue))
        print("Error REveDigitSet::IsDigitVisible() unhadled case")
        return False

    def _packed(self, digit: Digit) -> int:
        """A digit's colour as one number, its four bytes from the lowest up."""
        if self.fValueIsColor:
            return int(digit.fValue)
        red, green, blue, _ = self.fPalette.ColorFromValue(digit.fValue)
        return int(red | green << 8 | blue << 16)

    # -- selecting them

    def GetShapeIdxFromAtomIdx(self, atom: int) -> int:
        """``GetShapeIdxFromAtomIdx``: which of the digits shown a digit is; -1 for none."""
        if not self.IsDigitVisible(self.digits[int(atom)]):
            print(f"REveDigitSet::GetShapeIdxFromAtomIdx:: Atom with idx {int(atom)} does not have "
                  "a visible shape ")  # fmt: skip
            return -1
        return sum(self.IsDigitVisible(digit) for digit in self.digits[: int(atom)])

    def GetAtomIdxFromShapeIdx(self, shape: int) -> int:
        shown = [i for i, digit in enumerate(self.digits) if self.IsDigitVisible(digit)]
        if 0 <= int(shape) < len(shown):
            return shown[int(shape)]
        print("REveDigitSet::GetAtomIdxFromShapeIdx Error locating atom idx from shape idx "
              f"{int(shape)}")  # fmt: skip
        return -1

    def NewShapePicked(self, shape: int, selection: int, multi: Any) -> None:
        """``NewShapePicked``: the page says which shape was picked, the selection its digit."""
        from .element import live_manager

        chosen = live_manager().FindElementById(selection)
        chosen.NewElementPicked(self.fElementId, multi, True, {self.GetAtomIdxFromShapeIdx(shape)})

    def RequiresExtraSelectionData(self) -> bool:
        return self.fAlwaysSecSelect

    def extra_selection(self, parts: Any) -> Any:
        """The digits chosen as the page counts them: among those that are shown."""
        return {"shape_idcs": [self.GetShapeIdxFromAtomIdx(int(i)) for i in sorted(parts)]}

    def GetHighlightTooltip(self, parts: Any) -> str:
        """``GetHighlightTooltip``: what a macro's own function says of the first digit, or the
        name of the object it has, or which it is - where digits are selected at all."""
        if not self.fAlwaysSecSelect:
            return super().GetHighlightTooltip(parts)
        first = min((int(part) for part in parts), default=0)
        if self.fTooltipCBFoo is not None:
            return str(self.fTooltipCBFoo(self, first))
        known = self.GetId(first)
        return str(known.GetName()) if known else f"{self.fName}; idx={first}"

    def GetFrame(self) -> Any:
        return self.fFrame

    def SetFrame(self, frame: Any) -> None:
        self.fFrame = frame

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core.update(fSingleColor=self.fSingleColor, fAntiFlick=self.fAntiFlick,
                    fSecondarySelect=self.fAlwaysSecSelect,
                    fDetIdsAsSecondaryIndices=self.fDetIdsAsSecondaryIndices)  # fmt: skip
        return size


def _corners(numbers: Any) -> Any:
    return np.reshape(numbers, (-1, 3))


@accessors(DefWidth=single, DefHeight=single, DefDepth=single, BoxSkip=int)
class REveBoxSet(REveDigitSet):
    """``REveBoxSet``: boxes, six-sided prisms or cones."""

    kBT_Undef, kBT_FreeBox, kBT_Instanced, kBT_InstancedScaled = range(4)
    kBT_InstancedScaledRotated = 4
    kBox, kHex, kCone, kConeCapped = range(4)
    #: How each kind is placed in the texture, as the page is told it, and its texels a digit.
    _FLAGS = ("", "", "FixedDimension", "ScalePerDigit", "Mat4Trans")
    _TEXELS = (0, 0, 1, 2, 4)
    #: What ROOT says of a box that is not of the set's kind.
    _WANTED = ("", "AddBox expect free", "AddBox expect axis-aligned fixed-dimension",
               "AddBox expect axis-aligned", "AddMat4Box expect Mat4")  # fmt: skip

    def __init__(self, name: Any = "REveBoxSet", title: Any = "") -> None:
        super().__init__(name, title)
        self.fBoxType, self.fShapeType = self.kBT_Undef, self.kBox
        self.fDefWidth = self.fDefHeight = self.fDefDepth = 1.0
        self.fBoxSkip = self.fTexX = self.fTexY = 0
        self.fDrawConeCap = False
        self.InitMainTrans()

    def Reset(self, kind: Any = None, values_are_colors: Any = None, chunk: int = 64) -> None:
        """``Reset``: no digits, and from now on ones of the kind given."""
        self.fBoxType = self.fBoxType if kind is None else int(kind)
        self._emptied(self.fValueIsColor if values_are_colors is None else values_are_colors,
                      self.fChunk if kind is None else chunk)  # fmt: skip

    def SetShape(self, shape: int) -> None:
        self.fShapeType = int(shape)

    def GetDrawConeCap(self) -> bool:
        return self.fDrawConeCap

    def SetDrawConeCap(self, on: Any) -> None:
        self.fDrawConeCap = bool(on)
        self.StampObjProps()

    def Instanced(self) -> bool:
        return self.fBoxType != self.kBT_FreeBox

    # -- its digits

    def _of(self, kind: int, numbers: Any) -> None:
        if self.fBoxType != kind:
            raise ValueError(f"REveBoxSet::{self._WANTED[kind]} box-type.")
        self._added(numbers)

    def AddFreeBox(self, corners: Any) -> None:
        self._of(self.kBT_FreeBox, [corners[i] for i in range(24)])

    def AddInstance(self, a: Any, b: Any, c: Any) -> None:
        self._of(self.kBT_Instanced, (a, b, c))

    def AddInstanceScaled(self, a: Any, b: Any, c: Any, w: Any, h: Any, d: Any) -> None:
        self._of(self.kBT_InstancedScaled, (a, b, c, w, h, d))

    def AddInstanceMat4(self, matrix: Any) -> None:
        self._of(self.kBT_InstancedScaledRotated, [matrix[i] for i in range(16)])

    def AddBox(self, *given: Any) -> None:
        """``AddBox``: by its corners, by its place and size, or by its place alone."""
        ways: dict[int, Any] = {1: self.AddFreeBox, 3: self.AddInstance,
                                6: self.AddInstanceScaled}  # fmt: skip
        ways[len(given)](*given)

    def _turned(self, kind: int, place: Any, axes: Any) -> None:
        """A shape with axes of its own, each as long as the shape is made along it."""
        self.fShapeType = kind
        self.AddInstanceMat4([x for axis in axes for x in (*axis, 0.0)] + [*triple(place), 1.0])

    def AddCone(self, place: Any, direction: Any, radius: Any) -> None:
        self.AddEllipticCone(place, direction, radius, radius)

    def AddEllipticCone(self, place: Any, direction: Any, radius: Any, other: Any,
                        angle: Any = 0) -> None:  # fmt: skip
        """``AddEllipticCone``: from its apex, its axis as long as it is high, its two radii
        turned by an angle in degrees."""
        d = triple(direction)
        high = length(d)
        flat = math.hypot(d[0], d[1])
        rise, reach = (d[2] / high, flat / high) if high else (0.0, 1.0)
        c, s = (d[0] / flat, d[1] / flat) if flat else (1.0, 0.0)
        up, side = (c * rise, s * rise, -reach), (-s, c, 0.0)
        turn = math.radians(float(angle))
        first = [u * math.cos(turn) + v * math.sin(turn) for u, v in zip(up, side, strict=True)]
        second = [v * math.cos(turn) - u * math.sin(turn) for u, v in zip(up, side, strict=True)]
        self._turned(self.kCone, place, (times(triple(first), float(radius)),
                                         times(triple(second), float(other)), d))  # fmt: skip

    def AddHex(self, place: Any, radius: Any, angle: Any, depth: Any) -> None:
        turn, r = math.radians(float(angle)), float(radius)
        c, s = r * math.cos(turn), r * math.sin(turn)
        self._turned(self.kHex, place, ((c, s, 0.0), (-s, c, 0.0), (0.0, 0.0, float(depth))))

    def Test(self, count: int) -> None:
        """``Test``: so many boxes anywhere, to see how many a page can draw."""
        from ..core.randoms import TRandom

        random = TRandom(0)
        self.Reset(self.kBT_InstancedScaled, True, count)
        for _ in range(int(count)):
            self.AddInstanceScaled(*(random.Uniform(-10, 10) for _ in range(3)),
                                   *(random.Uniform(0.2, 1) for _ in range(3)))  # fmt: skip
            self.DigitColor(*(int(random.Uniform(20, 255)) for _ in range(4)))

    # -- what the page is sent

    def _texels(self, digit: Digit) -> tuple[float, ...]:
        """A digit in the texture: its place first, then its size or its axes.

        One with neither still has the last number, and so takes five, not four: those after the
        first are each a number out of step, in ROOT 6.40 as here.
        """
        n = digit.numbers
        if self.fBoxType == self.kBT_InstancedScaledRotated:
            return (*n[12:15], 0.0, *n[:3], 0.0, *n[4:7], 0.0, *n[8:11], 0.0)
        return (*n[:3], 0.0, *n[3:], 2.0)

    def _bounds(self) -> list[float]:
        """The box all the digits are in, or their places are where each is turned its way."""
        sizes = (self.fDefWidth, self.fDefHeight, self.fDefDepth)
        places: list[Any] = []
        for digit in self.digits:
            n = digit.numbers
            if self.fBoxType == self.kBT_FreeBox:
                places += list(_corners(n))
            elif self.fBoxType == self.kBT_InstancedScaledRotated:
                places.append(n[12:15])
            else:
                size = n[3:] or sizes
                places += [n[:3], tuple(a + b for a, b in zip(n[:3], size, strict=True))]
        at = np.array(places, dtype=np.float64)
        return [float(x) for pair in zip(at.min(axis=0), at.max(axis=0), strict=True)
                for x in pair]  # fmt: skip

    def BuildRenderData(self) -> None:
        if not self.digits:
            return
        buffers = self._drawn_by("makeBoxSet")
        for digit in self.digits:
            if self.IsDigitVisible(digit):
                buffers.add_vertices(self._texels(digit) if self.Instanced() else digit.numbers)
                buffers.add_indices(() if self.fSingleColor else (self._packed(digit),))
        if self.Instanced():
            texels = self.fCapacity * self._TEXELS[self.fBoxType]
            self.fTexX, self.fTexY = texture_size(texels, max(self._TEXELS))
            buffers.fit(4 * self.fTexX * self.fTexY)
        buffers.add_normals(self._bounds())
        buffers.place(self.RefMainTrans().Array())

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core.update(boxType=self.fBoxType, shapeType=self.fShapeType, instanced=self.Instanced())
        if self.fShapeType == self.kCone:
            core["coneCap"] = self.fDrawConeCap
        if self.Instanced():
            core.update(
                N=self.fCapacity, texX=self.fTexX, texY=self.fTexY, defWidth=self.fDefWidth,
                defHeight=self.fDefHeight, defDepth=self.fDefDepth,
                instanceFlag=self._FLAGS[self.fBoxType],
            )  # fmt: skip
        return size
