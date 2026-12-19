"""ROOT's ``RDataFrame`` backed by standalone ``pyrdf.engine``."""

from __future__ import annotations

from typing import Any
from weakref import WeakSet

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
from ..wbranch import Vector as _Vector
from ..writer import create as _create
from ..wtree import spec_of as _tree_spec_of
from ..wupdate import update as _update


def _schema(table: Any) -> Any:
    """Read a chain's column names from its first available tree."""
    return table.tree(table._first()) if isinstance(table, _Chain) else table


#: A frame can request its column names repeatedly. Read each tree's streamers just once.
_REGISTERED: WeakSet[_tree.TTree] = WeakSet()


class _TreeColumns(_formula_select.TreeNames):
    """A frame can address split leaves by their full path as well as their stored name."""

    def __init__(self, source: Any) -> None:
        super().__init__(source)
        schema = _schema(source)
        note = _plugins.lookup_loaded("rdf.streamers")
        if note is not None and isinstance(schema, _tree.TTree) and schema not in _REGISTERED:
            note(schema)
            _REGISTERED.add(schema)
        paths = getattr(schema, "qualified", {})
        seen = set(self.names)
        self.names.extend(name for name in paths if name not in seen)


class _XrdUnvariable(_rdf_hooks.Unvariable, UnsupportedFeatureError):
    """Host-typed ``Unvariable`` inheriting both ``pyrdf`` and ``xrdroot`` bases."""


class _XrdUnknownColumns(_rdf_hooks.UnknownColumns, _formula_errors.FormulaError):
    """Host-typed ``UnknownColumns`` inheriting both ``pyrdf`` and ``xrdroot`` bases."""


_rdf_hooks.use_error_types(
    unsupported_error_type=UnsupportedFeatureError,
    formula_error_type=_formula_errors.FormulaError,
    unvariable_error_type=_XrdUnvariable,
    unknown_columns_error_type=_XrdUnknownColumns,
)
_rdf_hooks.use_plugin_lookup(_plugins.lookup)
use_stdio = _rdf_hooks.use_stdio
use_stdio(_stdio.printf)
_rdf_hooks.use_formula_hooks(
    functions=_formula_functions.FUNCTIONS,
    casts=_formula_functions.CASTS,
)
_rdf_hooks.use_io_hooks(
    open_root=_file.open_root,
    create=_create,
    update=_update,
    tree_spec_of=_tree_spec_of,
    vector_branch=_Vector,
    ttree_cls=_tree.TTree,
    chain_cls=_Chain,
    root_file_cls=_file.ROOTFile,
    expand_chain=_expand_chain,
    tree_names_cls=_TreeColumns,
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
