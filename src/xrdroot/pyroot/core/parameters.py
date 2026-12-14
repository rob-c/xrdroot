"""``TParameter<T>``: one number with a name, which a file or a tree's ``UserInfo`` keeps.

What a file says of it, and how two become one, are :mod:`xrdroot.parameters`'.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...parameters import IS_CONST, MODES, NUMBERS, merge_numbers
from .objects import Indent, TObject
from .records import HEAP_BITS, MEMBERS, tobject_members
from .wrapping import register_members

__all__ = ["TParameter"]

#: The other names of those numbers, Python's ``float`` being C++'s ``double`` only as a value:
#: ``TParameter(float)`` is ``TParameter<float>`` to PyROOT.
SPELLINGS = {
    "Double_t": "double", "Float_t": "float", "Int_t": "int", "Long_t": "long",
    "long long": "Long64_t", "Bool_t": "bool",
}  # fmt: skip

class TParameter(TObject):
    """``TParameter<T>``: a number, its name, and how it is merged with others of the name."""

    CLASS_TITLE = ""
    kMultiply, kMax, kMin, kFirst, kLast = MODES.values()
    kIsConst = IS_CONST

    #: The number the template is of: ``double`` where nothing says.
    NUMBER = "double"
    _name: str
    _val: Any
    #: The instances of the template made so far, by their number.
    _instances: dict[str, type[TParameter]] = {}  # noqa: RUF012

    def __class_getitem__(cls, number: Any) -> type[TParameter]:
        """``TParameter<int>``: the class of that number, the same one each time."""
        named = number if isinstance(number, str) else getattr(number, "__name__", str(number))
        named = SPELLINGS.get(named, named)
        if named not in NUMBERS:
            raise UnsupportedFeatureError(
                f"TParameter<{named}> is not supported: ROOT can keep a TParameter of a double, "
                f"a float, an int, a long, a Long64_t or a bool in a file; use one of those"
            )
        if named not in TParameter._instances:
            made = type(f"TParameter<{named}>", (TParameter,), {"NUMBER": named})
            TParameter._instances[named] = made
        return TParameter._instances[named]

    def __new__(cls, *args: Any) -> Any:
        """``ROOT.TParameter("double")`` is the class, as PyROOT has it, which then makes one."""
        if cls is not TParameter:
            return super().__new__(cls)
        if len(args) != 1:
            raise TypeError("TParameter is a template: make one by TParameter['double'](name, val)")
        return cls.__class_getitem__(args[0])

    def __init__(self, name: Any = "", val: Any = 0, mergemode: Any = "") -> None:
        super().__init__()
        if isinstance(name, TParameter):  # C++'s copy
            self._name, self._val = name._name, name._val
            self._store_bits(name._bitword())
            return
        self._name = str(name)
        self.SetVal(val)
        self.SetMergeMode(mergemode)
        self.SetBit(self.kIsConst)

    def ClassName(self) -> str:
        return f"TParameter<{self.NUMBER}>"

    def GetName(self) -> str:
        return self._name

    def GetVal(self) -> Any:
        return self._val.item()

    def SetVal(self, val: Any) -> None:
        self._val = np.asarray(val).astype(NUMBERS[self.NUMBER][0])[()]

    def IsConst(self) -> bool:
        """Has every number merged into this one been the same?"""
        return self.TestBit(self.kIsConst)

    def SetMergeMode(self, mergemode: Any = "+") -> None:
        """How merging makes one number of two, by its letter; any other letter adds them."""
        letter = chr(mergemode) if isinstance(mergemode, int) else str(mergemode)
        for bit in MODES.values():
            self.ResetBit(bit)
        if letter in MODES:
            self.SetBit(MODES[letter])

    def Hash(self) -> int:
        from .strings import TString

        return int(TString(self._name).Hash())

    def IsSortable(self) -> bool:
        return True

    def Compare(self, obj: Any) -> int:
        """By name, as ``strcmp`` has it."""
        ours, theirs = self._name, str(obj.GetName())
        return (ours > theirs) - (ours < theirs)

    def _shown(self) -> str:
        """The number as ``std::cout`` prints it: six figures of a double, 1 for true."""
        number = f"{self._val:g}" if isinstance(self._val, np.floating) else str(int(self._val))
        return f"{self.ClassName()}\t{self._name} = {number}"

    def ls(self, option: Any = "") -> None:
        print(f"{Indent.text()}OBJ: {self._shown()}")

    def Print(self, option: Any = "") -> None:
        print(f"{Indent.text()}{self._shown()}")

    def Merge(self, collection: Any) -> int:
        """Make one number of this and each of ``collection``'s of its own class, in order; how
        many there were."""
        merged = 0
        for other in collection:
            if not isinstance(other, type(self)):
                continue
            self._val, bits = merge_numbers(self._val, other._val, self._bitword())
            self._store_bits(bits)
            merged += 1
        return merged


def _members(obj: Any, writer: Any) -> dict[str, Any]:
    return {"TObject": tobject_members(obj, writer), "fName": obj.GetName(), "fVal": obj.GetVal()}


def _from(number: str) -> Callable[[Any], Any]:
    """What makes a ``TParameter<number>`` again of the members a file has."""

    def made(members: Any) -> Any:
        found = TParameter.__class_getitem__(number)(members["fName"], members["fVal"])
        kept = members.get("TObject", members)
        found.SetUniqueID(int(kept.get("fUniqueID", 0)))
        found._store_bits(int(kept.get("fBits", 0)) & ~HEAP_BITS)
        return found

    return made


for _number in NUMBERS:
    MEMBERS[f"TParameter<{_number}>"] = _members
    register_members(f"TParameter<{_number}>", _from(_number))
