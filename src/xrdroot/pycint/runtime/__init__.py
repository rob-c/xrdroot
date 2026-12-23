"""What a translated macro runs on: ``from xrdroot.pycint.runtime import *``.

Every translation in the ROOT dialect starts with that one import. It brings
everything plain C++'s runtime has (:mod:`xrdroot.pycxx.runtime`) - cells,
``printf``, ``cout``, ``<cmath>``, C's arithmetic - with ROOT's meanings of
the helpers where ROOT's objects mean more (:mod:`.adapters`), ``ROOT`` (ROOT's
names, looked up in :mod:`xrdroot.pyroot`), ROOT's ``Printf`` family, the draws of a loop
that keeps the last of them, or the first it likes (:mod:`.drawing`), the fills of a loop
that can wait until it is done (:mod:`.gathered`), the
``std::atomic`` whose reads share the interpreter with the thread being waited
for (:mod:`.spinning`), and the batch fill of an ntuple's column a translated
loop tries first. Loading it also readies GoogleTest for ROOT's unit tests
(:mod:`.diags`).
"""

from __future__ import annotations

from typing import Any

# The two stars both carry `delete`: the standard's returns None, the adapter's - ROOT's -
# returns bool, and the adapter's star, coming second, wins the name, as ROOT means.
from ...pycxx.runtime import *  # noqa: F403
from ...pycxx.runtime import LIBRARY as _LIBRARY
from . import diags as _diags  # noqa: F401  - ROOT's unit tests' GoogleTest, readied
from .adapters import *  # type: ignore[assignment]  # noqa: F403
from .adapters import __all__ as _adapters
from .drawing import last_drawn, redrawn
from .gathered import gathered
from .printing import print_value
from .root import ROOT, RootProxy, variable_address
from .spinning import atomic  # over the runtime's: a spin on one must share the GIL


def __getattr__(name: str) -> Any:
    """``fill_ntuple_histogram``, ``fill_reader_histogram``, ``fill_reader_array_histograms``,
    ``fill_ntuple_bulk`` and ``sum_view_entries``, imported when asked for.

    Only a translated program that fills an ntuple histogram needs it, and that program has
    already imported the runtime's ROOT; ``xrdroot build dictionary`` emits the name as text and
    never calls it, so it used to import pyroot, the trees and roofit's fitting for nothing.
    """
    if name in ("fill_ntuple_bulk", "sum_view_entries", "fill_ntuple_histogram",
                "fill_reader_histogram"):  # fmt: skip
        from . import ntuplefill

        return getattr(ntuplefill, name)
    if name in ("fill_tree_counted", "masked_and", "masked_not", "masked_or"):
        from . import treefill

        return getattr(treefill, name)
    if name == "fill_reader_array_histograms":
        from .arrayfill import fill_reader_array_histograms

        return fill_reader_array_histograms
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "ROOT",
    "print_value",
    "atomic",
    "fill_ntuple_histogram",  # noqa: F405 - defined by __getattr__ above, not imported here
    "fill_reader_histogram",  # noqa: F405 - defined by __getattr__ above, not imported here
    "fill_reader_array_histograms",  # noqa: F405 - defined by __getattr__ above, not imported
    "gathered",
    "last_drawn",
    "redrawn",
    "print_value",
    "fill_ntuple_bulk",  # noqa: F405 - defined by __getattr__ above, not imported here
    "sum_view_entries",  # noqa: F405 - defined by __getattr__ above, not imported here
    "fill_tree_counted",  # noqa: F405 - defined by __getattr__ above, not imported here
    "masked_and",  # noqa: F405 - defined by __getattr__ above, not imported here
    "masked_not",  # noqa: F405 - defined by __getattr__ above, not imported here
    "masked_or",  # noqa: F405 - defined by __getattr__ above, not imported here
    "RootProxy",
    "variable_address",
    *dict.fromkeys([*_LIBRARY, *_adapters]),
]
