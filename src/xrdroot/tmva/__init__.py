"""TMVA multivariate analysis engine backed by standalone ``pytmva``."""

from __future__ import annotations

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
from ..formula import compile_formula as _compile_formula
from ..formula import functions as _formula_functions
from ..formula import ops as _formula_ops


class TMVAError(ROOTError, _pt_log.TMVAError):
    """What TMVA's ``kFATAL`` throws: the message it printed last."""


class TMVAUnsupported(TMVAError, _pt_log.TMVAUnsupported, UnsupportedFeatureError):
    """A ``kFATAL`` of xrdroot's own: something TMVA does that xrdroot does not."""


def _open_root(*args: Any, **kwargs: Any) -> Any:
    from ..file import open_root

    return open_root(*args, **kwargs)


def _create(*args: Any, **kwargs: Any) -> Any:
    from ..writer import create

    return create(*args, **kwargs)


def _update(*args: Any, **kwargs: Any) -> Any:
    from ..wupdate import update

    return update(*args, **kwargs)


def _spec_of(*args: Any, **kwargs: Any) -> Any:
    from ..wtree import spec_of

    return spec_of(*args, **kwargs)


def _obj_string(*args: Any, **kwargs: Any) -> Any:
    from ..writer import ObjString

    return ObjString(*args, **kwargs)


_pt_log.use_error_types(TMVAError, TMVAUnsupported, ROOTError)
_pt_hooks.use_plugin_require(_plugins.require)
_pt_hooks.use_io_hooks(
    open_root=_open_root,
    create=_create,
    update=_update,
    spec_of=_spec_of,
    obj_string=_obj_string,
)
_pt_hooks.use_formula_hooks(
    compile_formula=_compile_formula,
    casts=_formula_functions.CASTS,
    cast=_formula_ops.cast,
)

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
]
