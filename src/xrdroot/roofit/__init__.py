"""RooFit engine over NumPy, backed by standalone ``pyroofit``."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import pyhist as _pyhist
from pyformula import functions as _pf_functions
from pyroofit import _defaults as _pr_defaults
from pyroofit import _numerics as _pr_numerics
from pyroofit import _random as _pr_random
from pyroofit import errors as _pr_errors
from pyroofit import hooks as _pr_hooks
from pyroofit import showing as _pr_showing
from pyroofit.fitting import hfnative as _pr_hfnative

from .. import library as _library
from .. import plugins as _plugins
from .. import stdio as _stdio
from ..cppstd.containers import std as _std
from ..cppstd.objects import CppInvalidArgument as _CppInvalidArgument
from ..cppstd.objects import CppRuntimeError as _CppRuntimeError
from ..errors import FormatError, UnsupportedFeatureError
from ..fit import defaults as _fit_defaults
from ..formula import functions as _formula_functions
from ..graph import Graph as _Graph
from ..numerics import rootfinder as _rootfinder
from ..random import TRandom3 as _TRandom3
from ..rootobject import as_proxy as _as_proxy


def _writer(name: str) -> Any:
    """Resolve a ROOT file-writer helper lazily so RooFit imports never pull in ``writer``."""

    def _call(*args: Any, **kwargs: Any) -> Any:
        from .. import writer, wupdate

        target = wupdate.update if name == "update" else getattr(writer, name)
        return target(*args, **kwargs)

    return _call


_pf_functions.FUNCTIONS.update(cast("Any", _formula_functions.FUNCTIONS))
_pr_errors.use_error_types(FormatError, UnsupportedFeatureError)
_pr_errors.use_cpp_error_types(_CppInvalidArgument, _CppRuntimeError)
_pr_hooks.use_plugin_hooks(_plugins.lookup, _plugins.require)
_pr_hooks.use_stdio(_stdio)
_pr_showing.show_with(_as_proxy)
_pr_hooks.use_graph_cls(_Graph)
_pr_hooks.use_module_loader(_library._module)
_pr_hooks.use_numbers(_std.vector("double"))
_pr_hooks.use_writer_hooks(
    wbuffer=_writer("WBuffer"),
    create=_writer("create"),
    update=_writer("update"),
    info_entry=_writer("info_entry"),
    object_payload=_writer("object_payload"),
)
_pr_defaults.DEFAULTS = _fit_defaults.DEFAULTS
_pr_random.use_random_cls(_TRandom3)
_pr_numerics.use_rootfinder_module(_rootfinder)
_pr_hfnative.allow_package(Path(_pyhist.__file__).parent)
_pr_hfnative.allow_package(Path(__file__).parents[1])
