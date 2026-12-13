"""TMVA multivariate analysis engine backed by standalone ``pytmva``."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pytmva import (
    EXPERIMENTAL as EXPERIMENTAL,
)
from pytmva import (
    Config,
    CrossValidation,
    DataLoader,
    Factory,
    GeneticAlgorithm,
    GeneticFitter,
    IFitterTarget,
    Interval,
    MethodCategory,
    MethodCuts,
    PyMethodBase,
    Python_Executable,
    Reader,
    Tools,
    Types,
    gConfig,
    gTools,
    pyapi,
)
from pytmva import hooks as _pt_hooks
from pytmva import log as _pt_log

from .. import plugins as _plugins
from ..errors import ROOTError, UnsupportedFeatureError
from ..file import open_root as _open_root
from ..formula import compile_formula as _compile_formula
from ..formula import functions as _formula_functions
from ..formula import ops as _formula_ops
from ..writer import ObjString as _ObjString
from ..writer import create as _create
from ..wtree import spec_of as _spec_of
from ..wupdate import update as _update


class TMVAError(ROOTError, _pt_log.TMVAError):
    """What TMVA's ``kFATAL`` throws: the message it printed last."""


class TMVAUnsupported(TMVAError, _pt_log.TMVAUnsupported, UnsupportedFeatureError):
    """A ``kFATAL`` of xrdroot's own: something TMVA does that xrdroot does not."""


_pt_log.use_error_types(TMVAError, TMVAUnsupported, ROOTError)
_pt_hooks.use_plugin_require(_plugins.require)
_pt_hooks.use_io_hooks(
    open_root=_open_root,
    create=_create,
    update=_update,
    spec_of=_spec_of,
    obj_string=_ObjString,
)
_pt_hooks.use_formula_hooks(
    compile_formula=_compile_formula,
    casts=_formula_functions.CASTS,
    cast=_formula_ops.cast,
)



def use_foam_writer(writer: Callable[[str, list[Any]], None]) -> None:
    """Have the engine keep foams as ``writer`` does, rather than as a tree of cells each: what
    :mod:`xrdroot.pyroot.tmvafoams` does, which can number the objects a ``TRef`` points at."""
    _pt_hooks.use_io_hooks(write_foams=writer)


def use_random(provider: Callable[[], Any]) -> None:
    """Have the engine draw from the generator ``provider`` gives wherever TMVA draws from
    ``gRandom``, which a script may have seeded or replaced since."""
    _pt_hooks.use_random(provider)


__all__ = [
    "Config",
    "CrossValidation",
    "DataLoader",
    "Factory",
    "GeneticAlgorithm",
    "GeneticFitter",
    "IFitterTarget",
    "Interval",
    "MethodCategory",
    "MethodCuts",
    "PyMethodBase",
    "Python_Executable",
    "Reader",
    "TMVAError",
    "Tools",
    "Types",
    "gConfig",
    "gTools",
    "pyapi",
    "use_foam_writer",
    "use_random",
]
