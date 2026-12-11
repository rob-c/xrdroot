"""ROOT's ``RDataFrame`` backed by standalone ``pyrdf.engine``."""

from __future__ import annotations

from typing import Any

from pyrdf.engine import (
    CutFlowReport,
    CutInfo,
    DisableImplicitMT,
    Display,
    EnableImplicitMT,
    GetThreadPoolSize,
    IsImplicitMTEnabled,
    RDataFrame,
    Result,
    ResultMap,
    RNode,
    RunGraphs,
    SampleInfo,
    variations_for,
    vecops,
)
from pyrdf.engine import hooks as _rdf_hooks

from .. import file as _file
from .. import plugins as _plugins
from .. import remote as _remote
from .. import stdio as _stdio
from .. import tree as _tree
from ..chain import Chain as _Chain
from ..chain import _expanded as _expand_chain
from ..errors import UnsupportedFeatureError
from ..formula import errors as _formula_errors
from ..formula import functions as _formula_functions
from ..formula import select as _formula_select


class _XrdUnvariable(_rdf_hooks.Unvariable, UnsupportedFeatureError):
    """Host-typed ``Unvariable`` inheriting both ``pyrdf`` and ``xrdroot`` bases."""


class _XrdUnknownColumns(_rdf_hooks.UnknownColumns, _formula_errors.FormulaError):
    """Host-typed ``UnknownColumns`` inheriting both ``pyrdf`` and ``xrdroot`` bases."""


def _create(*args: Any, **kwargs: Any) -> Any:
    from ..writer import create

    return create(*args, **kwargs)


def _update(*args: Any, **kwargs: Any) -> Any:
    from ..wupdate import update

    return update(*args, **kwargs)


def _tree_spec_of(*args: Any, **kwargs: Any) -> Any:
    from ..wtree import spec_of

    return spec_of(*args, **kwargs)


def _vector_branch(*args: Any, **kwargs: Any) -> Any:
    from ..wbranch import Vector

    return Vector(*args, **kwargs)


_rdf_hooks.use_error_types(
    unsupported_error_type=UnsupportedFeatureError,
    formula_error_type=_formula_errors.FormulaError,
    unvariable_error_type=_XrdUnvariable,
    unknown_columns_error_type=_XrdUnknownColumns,
)
_rdf_hooks.use_plugin_lookup(_plugins.lookup)
_rdf_hooks.use_stdio(_stdio.printf)
_rdf_hooks.use_formula_hooks(
    functions=_formula_functions.FUNCTIONS,
    casts=_formula_functions.CASTS,
)
_rdf_hooks.use_io_hooks(
    open_root=_file.open_root,
    create=_create,
    update=_update,
    tree_spec_of=_tree_spec_of,
    vector_branch=_vector_branch,
    ttree_cls=_tree.TTree,
    chain_cls=_Chain,
    root_file_cls=_file.ROOTFile,
    expand_chain=_expand_chain,
    tree_names_cls=_formula_select.TreeNames,
)
_rdf_hooks.use_remote_hooks(
    pattern=_remote.REMOTE,
    fetch=_remote.fetch,
)
_rdf_hooks.use_worker_bootstrap("xrdroot.rdf")

__all__ = [
    "CutFlowReport",
    "CutInfo",
    "DisableImplicitMT",
    "Display",
    "EnableImplicitMT",
    "GetThreadPoolSize",
    "IsImplicitMTEnabled",
    "RDataFrame",
    "RNode",
    "Result",
    "ResultMap",
    "RunGraphs",
    "SampleInfo",
    "variations_for",
    "vecops",
]
