"""C++ standard-library behaviour shared by engines and translated programs, over :mod:`pycxx.std`.

ROOT namespaces and adapters stay in the callers, so these facilities can be used
without loading the interpreter or the analysis engines.

The library itself is the `pycxx.std` project - containers with value semantics,
streams, `printf`, filesystem, chrono, cmath - and every module here is a wrapper
that re-exports the names it had, so `from xrdroot.cppstd.containers import std`
and a translated program's `ROOT.std` are the same objects.
"""

from __future__ import annotations

from . import (
    arith,
    bitset,
    buffers,
    cells,
    cformat,
    chrono,
    cmath,
    containers,
    cstdio,
    filesystem,
    istreams,
    objects,
    printf,
    random,
    references,
    span,
    stdlib,
    streams,
    strings,
    threads,
    typenames,
    unistd,
    units,
    valuecopy,
    vectorassign,
    vectorvalue,
)

__all__ = [
    "arith",
    "bitset",
    "buffers",
    "cells",
    "cformat",
    "chrono",
    "cmath",
    "containers",
    "cstdio",
    "filesystem",
    "istreams",
    "objects",
    "printf",
    "random",
    "references",
    "span",
    "stdlib",
    "streams",
    "strings",
    "threads",
    "typenames",
    "unistd",
    "units",
    "valuecopy",
    "vectorassign",
    "vectorvalue",
]
