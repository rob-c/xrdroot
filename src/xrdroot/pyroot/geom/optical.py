"""How light leaves a surface: ``TGeoOpticalSurface``, where one is, and the numbers it uses.

An optical surface is a model's name, a finish, a type and a number, with properties - a
reflectivity, an index of refraction - each the name of a ``TGDMLMatrix`` of the geometry's, or
of a constant of it. A ``TGeoSkinSurface`` puts one all round a volume, and a
``TGeoBorderSurface`` between two placed ones. A material refers to properties the same way.
"""

from __future__ import annotations

from typing import Any, ClassVar

from ..core.cformat import printf
from ..core.collections import TList, TObjArray
from ..core.objects import TNamed
from ..core.refs import store
from .iterators import _put

__all__ = ["TGDMLMatrix", "TGeoBorderSurface", "TGeoOpticalSurface", "TGeoSkinSurface"]

#: The words of each type, model and finish, in the order of ROOT's enumerations; an empty one
#: for those ROOT has a constant for and no word.
TYPES = ("dielectric_metal", "dielectric_dielectric", "dielectric_LUT", "",
         "dielectric_dichroic", "firsov", "x_ray")  # fmt: skip
MODELS = ("glisur", "unified", "LUT", "", "dichoic")
COATINGS = "lumirrorair lumirrorglue air teflonair tioair tyvekair vm2000air vm2000glue".split()
FINISHES = (
    "polished", "polishedfrontpainted", "polishedbackpainted", "ground", "groundfrontpainted",
    "groundbackpainted",
    *(f"{kind}{coating}" for kind in ("polished", "etched", "ground") for coating in COATINGS),
    *[""] * 9,
)  # fmt: skip
#: The finishes of the DAVIS model, the last nine, which have no words.
DAVIS = ("Rough", "RoughTeflon", "RoughESR", "RoughESRGrease", "Polished", "PolishedTeflon",
         "PolishedESR", "PolishedESRGrease", "Detector")  # fmt: skip


def _geometry() -> Any:
    from .manager import current_manager

    return current_manager()


class Propertied(TNamed):
    """What refers to the geometry's matrices and constants: a material, or a surface."""

    #: What ROOT calls it in a complaint.
    KIND: ClassVar[str]

    def __init__(self, name: Any = "", title: Any = "") -> None:
        super().__init__(name, title)
        self._properties, self._constants = TList(), TList()

    def _refer(self, where: str, held: TList, name: str, refers: str) -> bool:
        if held.FindObject(name) is not None:
            said = "Constant property" if held is self._constants else "Property"
            kind = self.KIND if held is self._properties else "material"
            self.Error(where, f"{said} %s already added to {kind} %s", name, self.GetName())
            return False
        held.Add(TNamed(name, refers))
        return True

    @staticmethod
    def _found(held: TList, which: Any) -> Any:
        return held.FindObject(which) if isinstance(which, str) else held.At(int(which))

    def _refers(self, held: TList, which: Any) -> str:
        found = self._found(held, which)
        return "" if found is None else str(found.GetTitle())

    def AddProperty(self, name: str, refers: str) -> bool:
        return self._refer("AddProperty", self._properties, str(name), str(refers))

    def AddConstProperty(self, name: str, refers: str) -> bool:
        return self._refer("AddConstProperty", self._constants, str(name), str(refers))

    def GetProperties(self) -> TList:
        return self._properties

    def GetConstProperties(self) -> TList:
        return self._constants

    def GetNproperties(self) -> int:
        return int(self._properties.GetSize())

    def GetNconstProperties(self) -> int:
        return int(self._constants.GetSize())

    def GetPropertyRef(self, which: Any) -> str:
        """The name of the matrix a property refers to."""
        return self._refers(self._properties, which)

    def GetConstPropertyRef(self, which: Any) -> str:
        return self._refers(self._constants, which)

    def GetProperty(self, which: Any) -> Any:
        """The matrix a property refers to, if it has the property and the geometry the matrix."""
        found = self._found(self._properties, which)
        return None if found is None else _geometry().GetGDMLMatrix(found.GetTitle())

    def GetConstProperty(self, which: Any, error: Any = None) -> float:
        """The number a constant property refers to, and into ``error`` whether there is none."""
        found = self._found(self._constants, which)
        if found is not None:
            return float(_geometry().GetProperty(found.GetTitle(), error))
        if error is not None:
            store(error, True)
        return 0.0


class TGDMLMatrix(TNamed):
    """``TGDMLMatrix(name, rows, cols)``: a table of numbers, as text too when it was read."""

    def __init__(self, name: Any = "", rows: int = 0, cols: int = 0) -> None:
        super().__init__(name, "")
        self._cols = int(cols)
        self._values = [[0.0] * self._cols for _row in range(int(rows))]

    def Set(self, row: int, col: int, value: float) -> None:
        self._values[row][col] = float(value)

    def Get(self, row: int, col: int) -> float:
        return self._values[row][col]

    def GetRows(self) -> int:
        return len(self._values)

    def GetCols(self) -> int:
        return self._cols

    def SetMatrixAsString(self, text: str) -> None:
        self.SetTitle(text)

    def GetMatrixAsString(self) -> str:
        return str(self.GetTitle())

    def Print(self, option: str = "") -> None:
        printf("*** matrix: %-20s coldim = %zu  rows = %zu\n", self.GetName(), self._cols,
               self.GetRows())  # fmt: skip
        if self.GetTitle():
            printf("   %s\n", self.GetTitle())
            return
        for row in self._values:
            printf("   %s\n", "".join(f"{value:8.3g}" for value in row))


def _word(words: tuple[str, ...], which: int, what: str) -> str:
    return words[int(which)] or f"unhandled {what}"


def _number(words: tuple[str, ...], text: Any, otherwise: int) -> int:
    """A word's place, or the number said instead of one."""
    said = str(text)
    if said and said in words:
        return words.index(said)
    return int(said) if said.isdigit() and int(said) < len(words) else otherwise


class TGeoOpticalSurface(Propertied):
    """``TGeoOpticalSurface(name, model, finish, type, value)``."""

    KIND = "optical surface"
    (kTdielectric_metal, kTdielectric_dielectric, kTdielectric_LUT, kTdielectric_LUTDAVIS,
     kTdielectric_dichroic, kTfirsov, kTx_ray) = range(7)  # fmt: skip
    kMglisur, kMunified, kMLUT, kMDAVIS, kMdichroic = range(5)

    def __init__(self, name: Any = "", model: int = 0, finish: int = 0, type: int = 1,
                 value: float = 1.0) -> None:  # fmt: skip
        super().__init__(name, "")
        self._model, self._finish, self._type = int(model), int(finish), int(type)
        self._value = float(value)
        glisur = self._model == self.kMglisur
        self._polish, self._sigma = (self._value, 0.0) if glisur else (0.0, self._value)

    # -- words and numbers ------------------------------------------------------------

    @staticmethod
    def TypeToString(type: int) -> str:
        return _word(TYPES, type, "surface type")

    @staticmethod
    def ModelToString(model: int) -> str:
        return _word(MODELS, model, "model type")

    @staticmethod
    def FinishToString(finish: int) -> str:
        return _word(FINISHES, finish, "model finish")

    @staticmethod
    def StringToType(name: Any) -> int:
        """The type a word or a number says. A number counts only the ones that have words."""
        if str(name) in ("3", "4"):
            return int(name) + 1
        return _number(TYPES, name, TGeoOpticalSurface.kTx_ray)

    @staticmethod
    def StringToModel(name: Any) -> int:
        return _number(MODELS[:3], name, TGeoOpticalSurface.kMdichroic)

    @staticmethod
    def StringToFinish(name: Any) -> int:
        return _number(FINISHES[:30], name, 29)

    # -- what it is ---------------------------------------------------------------------

    def GetType(self) -> int:
        return self._type

    def GetModel(self) -> int:
        return self._model

    def GetFinish(self) -> int:
        return self._finish

    def GetValue(self) -> float:
        return self._value

    def GetPolish(self) -> float:
        return self._polish

    def GetSigmaAlpha(self) -> float:
        return self._sigma

    def SetType(self, type: int) -> None:
        self._type = int(type)

    def SetModel(self, model: int) -> None:
        self._model = int(model)

    def SetFinish(self, finish: int) -> None:
        self._finish = int(finish)

    def SetValue(self, value: float) -> None:
        self._value = float(value)

    def SetPolish(self, polish: float) -> None:
        self._polish = float(polish)

    def SetSigmaAlpha(self, sigma: float) -> None:
        self._sigma = float(sigma)

    def Print(self, option: str = "") -> None:
        printf("*** opticalsurface: %s   type: %s   model: %s   finish: %s   value = %g\n",
               self.GetName(), self.TypeToString(self._type), self.ModelToString(self._model),
               self.FinishToString(self._finish), self._value)  # fmt: skip
        for held in self._properties:
            printf("   property: %s ref: %s\n", held.GetName(), held.GetTitle())
        for held in self._constants:
            printf("   constant: %s ref: %s value: %g\n", held.GetName(), held.GetTitle(),
                   self.GetConstProperty(held.GetName()))  # fmt: skip


for _at, _finish in enumerate((*(word for word in FINISHES if word),
                               *(f"{look}_LUT" for look in DAVIS))):  # fmt: skip
    setattr(TGeoOpticalSurface, f"kF{_finish}", _at)


class TGeoSkinSurface(TNamed):
    """``TGeoSkinSurface(name, ref, surface, volume)``: an optical surface all round a volume."""

    def __init__(self, name: Any = "", ref: Any = "", surface: Any = None,
                 volume: Any = None) -> None:  # fmt: skip
        super().__init__(name, ref)
        self._surface, self._volume = surface, volume

    def GetSurface(self) -> Any:
        return self._surface

    def GetVolume(self) -> Any:
        return self._volume

    def Print(self, option: str = "") -> None:
        if self._volume is None:
            self.Error("Print", "Skin surface %s: volume not set", self.GetName())
            return
        printf("*** skinsurface: %s   surfaceproperty: %s   volumeref: %s \n", self.GetName(),
               self.GetTitle(), self._volume.GetName())  # fmt: skip


class TGeoBorderSurface(TNamed):
    """``TGeoBorderSurface(name, ref, surface, node1, node2)``: one between two placed volumes."""

    def __init__(self, name: Any = "", ref: Any = "", surface: Any = None, node1: Any = None,
                 node2: Any = None) -> None:  # fmt: skip
        super().__init__(name, ref)
        self._surface, self._nodes = surface, (node1, node2)

    def GetSurface(self) -> Any:
        return self._surface

    def GetNode1(self) -> Any:
        return self._nodes[0]

    def GetNode2(self) -> Any:
        return self._nodes[1]

    def Print(self, option: str = "") -> None:
        if None in self._nodes:
            self.Error("Print", "Border surface %s: nodes not set", self.GetName())
            return
        printf("*** bordersurface: %s   surfaceproperty: %s   physvolref: %s  %s \n",
               self.GetName(), self.GetTitle(),
               *(node.GetName() for node in self._nodes))  # fmt: skip


class OpticalTables(TNamed):
    """The part of ``TGeoManager`` that keeps these, and the constants properties refer to."""

    def __init__(self, name: Any = "", title: Any = "") -> None:
        super().__init__(name, title)
        self._matrices, self._surfaces = TObjArray(), TObjArray()
        self._skins, self._borders = TObjArray(), TObjArray()
        self._constants: dict[str, float] = {}

    def _keep(self, held: TObjArray, where: str, what: str, one: Any) -> None:
        if held.FindObject(one.GetName()) is not None:
            self.Error(where, f"{what} %s already added to manager", one.GetName())
            return
        held.Add(one)

    def AddGDMLMatrix(self, matrix: Any) -> None:
        self._keep(self._matrices, "AddGDMLMatrix", "Matrix", matrix)

    def AddOpticalSurface(self, surface: Any) -> None:
        self._keep(self._surfaces, "AddOpticalSurface", "Surface", surface)

    def AddSkinSurface(self, surface: Any) -> None:
        self._keep(self._skins, "AddSkinSurface", "Surface", surface)

    def AddBorderSurface(self, surface: Any) -> None:
        self._keep(self._borders, "AddBorderSurface", "Surface", surface)

    def GetGDMLMatrix(self, name: str) -> Any:
        return self._matrices.FindObject(str(name))

    def GetOpticalSurface(self, name: str) -> Any:
        return self._surfaces.FindObject(str(name))

    def GetSkinSurface(self, name: str) -> Any:
        return self._skins.FindObject(str(name))

    def GetBorderSurface(self, name: str) -> Any:
        return self._borders.FindObject(str(name))

    def GetListOfGDMLMatrices(self) -> TObjArray:
        return self._matrices

    def GetListOfOpticalSurfaces(self) -> TObjArray:
        return self._surfaces

    def GetListOfSkinSurfaces(self) -> TObjArray:
        return self._skins

    def GetListOfBorderSurfaces(self) -> TObjArray:
        return self._borders

    def AddProperty(self, name: str, value: float) -> bool:
        """A constant a property may refer to: the first value it is given."""
        if str(name) in self._constants:
            self.Warning("AddProperty", 'Property "%s" already exists with value %g', name,
                         self._constants[str(name)])  # fmt: skip
            return False
        self._constants[str(name)] = float(value)
        return True

    def GetNproperties(self) -> int:
        return len(self._constants)

    def GetProperty(self, which: Any, *into: Any) -> float:
        """``GetProperty(name[, error])``, or ``GetProperty(i, name[, error])`` of the ``i``-th
        by name, whose name it puts into ``name``."""
        named = isinstance(which, str) or not into
        name: Any = str(which) if named else dict(enumerate(sorted(self._constants))).get(which)
        error = into[0 if named else 1 :]
        if error and error[0] is not None:
            store(error[0], name not in self._constants)
        if not named and name is not None:
            _put(into[0], name)
        return self._constants.get(name, 0.0)
