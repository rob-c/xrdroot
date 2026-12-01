"""Columns handed to the rest of scientific Python, as :mod:`pyntuple` does it.

The conversion lives in :mod:`pyntuple.convert`, beneath this library, so a
standalone reader hands columns to pandas, Awkward, Arrow, Polars and PyTorch
exactly the way this library's trees and RNTuples do; this module is the door
to it, and adds nothing of its own.
"""

from __future__ import annotations

from pyntuple.convert import (
    LIBRARIES,
    arrow_list,
    awkward_list,
    convert,
)
from pyntuple.convert import _module as _module
from pyntuple.jagged import Jagged

__all__ = ["Jagged", "LIBRARIES", "convert", "awkward_list", "arrow_list"]
