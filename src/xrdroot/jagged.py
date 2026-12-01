"""Rows and entry selections shared by column readers and numerical analysis.

The same NumPy-backed values serve tree I/O, histogram formulas and library
conversion. Keeping their shape and selection rules here lets those consumers
share one representation without importing the file reader.

The class is :mod:`pyformula.jagged`'s - one representation, so a row of a
branch read here is the row a formula loops over - and what is here is the two
conversions into the columnar libraries, which are this library's to install
because they are what its ``awkward`` and ``arrow`` extras pay for and what
say which ``pip install`` is missing.
"""

from __future__ import annotations

from typing import Any

from pyformula.jagged import (  # noqa: F401 - every name the engine module has
    CONVERTERS,
    Jagged,
    _bounds,
    _converted,
    concatenate,
    convert_with,
    scattered,
    take,
)

__all__ = ["Jagged", "concatenate", "scattered", "take"]


def _awkward(rows: Jagged) -> Any:
    """The rows as an Awkward Array, through the library that knows the pip extra."""
    from .library import awkward_list

    return awkward_list(rows)


def _arrow(rows: Jagged) -> Any:
    """The rows as an Arrow list array, through the library that knows the pip extra."""
    from .library import arrow_list

    return arrow_list(rows)


convert_with("awkward", _awkward)
convert_with("arrow", _arrow)
