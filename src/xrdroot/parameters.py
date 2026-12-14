"""``TParameter<T>``: one number with a name, as a file keeps it and ``hadd`` merges it.

What makes it more than a ``TNamed`` is merging. How the numbers of two files become one is
said when the parameter is made, and kept in its object's bits: they are added unless one of
:data:`MODES` is set - multiplied, the largest, the smallest, the first or the last. Another
bit says whether every number merged so far was the same.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import numpy as np

from .winfo import INFOS
from .writer import Record

__all__ = ["IS_CONST", "MODES", "NUMBERS", "merge_numbers", "merge_parameters", "number_of"]

#: Each number ROOT has a dictionary of the template for: the NumPy type that counts as it does,
#: and what a file says of it - the class's checksum, and the member's type and size.
NUMBERS: dict[str, tuple[Any, int, int, int]] = {
    "double": (np.float64, 1968899544, 8, 8),
    "float": (np.float32, 1396280242, 5, 4),
    "int": (np.int32, 4270151672, 3, 4),
    "long": (np.int64, 2441802020, 4, 8),
    "Long64_t": (np.int64, 3647805264, 16, 8),
    "bool": (np.bool_, 3329780652, 18, 1),
}
#: ``TParameter::EStatusBits``, by the letter ``SetMergeMode`` takes; adding has none.
MODES = {"*": 1 << 16, "M": 1 << 17, "m": 1 << 18, "f": 1 << 19, "l": 1 << 20}
#: ``TParameter::kIsConst``: every number merged so far was the same.
IS_CONST = 1 << 21
#: What each of those does with the number held and the next.
COMBINED: dict[str, Callable[[Any, Any], Any]] = {
    "*": np.multiply,
    "M": lambda ours, theirs: theirs if theirs > ours else ours,
    "m": lambda ours, theirs: theirs if theirs < ours else ours,
    "f": lambda ours, _theirs: ours,
    "l": lambda _ours, theirs: theirs,
}

for _number, (_dtype, _checksum, _type, _size) in NUMBERS.items():
    INFOS.setdefault(f"TParameter<{_number}>", (_checksum, 2, (
        ("TStreamerBase", "TObject", "Basic ROOT object", 66, 0, 0, 0,
         (0, -1877229523, 0, 0, 0), "BASE", (1,)),
        ("TStreamerString", "fName", "", 65, 24, 0, 0, (0,) * 5, "TString", ()),
        ("TStreamerBasicType", "fVal", "", _type, _size, 0, 0, (0,) * 5, _number, ()),
    )))  # fmt: skip


def number_of(classname: str) -> str | None:
    """The number ``TParameter<number>`` is of, or ``None`` of any other class."""
    number = classname.removeprefix("TParameter<").removesuffix(">")
    return number if number in NUMBERS and number != classname else None


def merge_numbers(ours: Any, theirs: Any, bits: int) -> tuple[Any, int]:
    """One number of two of the same NumPy type, as ``bits`` say, and the bits after it.

    A bool's sum is an or and its product an and; a whole number wraps, as C++'s does.
    """
    kept = bits if ours == theirs else bits & ~IS_CONST
    how = next((COMBINED[letter] for letter, bit in MODES.items() if bits & bit), np.add)
    with np.errstate(over="ignore"):
        return type(ours)(how(ours, theirs)), kept


def merge_parameters(first: Record, other: Record) -> Record:
    """``TParameter::Merge`` of two read from files."""
    dtype = NUMBERS[str(number_of(first.classname))][0]
    held: Mapping[str, Any] = first.members["TObject"]
    ours, theirs = (dtype(one.members["fVal"]) for one in (first, other))
    value, bits = merge_numbers(ours, theirs, int(held["fBits"]))
    members = {**first.members, "TObject": {**held, "fBits": bits}, "fVal": value.item()}
    return Record(first.classname, members)
