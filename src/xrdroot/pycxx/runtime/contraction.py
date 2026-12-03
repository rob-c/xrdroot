"""``a * b + c`` as the translation calls it: fused where the machine's compiler fuses it."""

from __future__ import annotations

from ...cppstd.contraction import fmuladd, fmuladdf

__all__ = ["fmuladd", "fmuladdf"]
