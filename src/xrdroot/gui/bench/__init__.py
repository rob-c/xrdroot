"""The workbench without a window, backed by standalone ``pydatabrowse.bench``."""

from __future__ import annotations

from pydatabrowse import errors as _pb_errors
from pydatabrowse import hooks as _pb_hooks
from pydatabrowse import qtbridge as _pb_qt
from pydatabrowse.bench import (
    CANCELLED,
    DONE,
    LANES,
    PROGRESS,
    READY,
    REFUSED,
    VERBS,
    Cancel,
    Delivery,
    Done,
    Event,
    FileRow,
    InlineService,
    Loop,
    ProcessService,
    Progress,
    Request,
    Service,
    Snapshot,
    Toggles,
    Verb,
    carried,
)

from ...errors import ROOTError, UnsupportedFeatureError
from ...file import open_root as _open_root
from ...formula import compile_formula as _compile_formula
from ...formula import functions as _formula_functions
from ...formula.select import TreeNames as _TreeNames
from ...formula.together import evaluate_together as _evaluate_together
from ...function import Function as _FitFunction
from ...function import shapes as _fit_shapes
from ...graph import Graph as _Graph
from ...graph2d import GRAPHS2D as _GRAPHS2D
from ...graph2d import Graph2D as _Graph2D
from ...graph2d import members as _graph2d_members
from ...jagged import Jagged as _Jagged
from ...objects import TREE_CLASSES as _TREE_CLASSES
from ...stacks import MultiGraph as _MultiGraph
from ...stacks import Stack as _Stack
from ...transport import parse as _parse_url
from ...tree import Group as _Group
from ...treedraw import ESTIMATE as _ESTIMATE
from ...treedraw import DrawnHistogram as _DrawnHistogram
from ...treedraw import DrawnProfile as _DrawnProfile
from ...treedraw import Filling as _Filling
from ...treedraw import axes_for as _axes_for
from ...treedraw import is_integer as _is_integer
from ...treedraw import plan as _plan
from ...treeview import TTreeViewer as _TTreeViewer
from ...viewmacro import macro_text as _macro_text
from ...writer import create as _create
from ..browser import qt as _qt_helper
from ..window import qt_modules as _qt_modules

_pb_errors.use_error_types(ROOTError, UnsupportedFeatureError)
_pb_qt.use_qt_backend(_qt_modules, _qt_helper)
_pb_hooks.use_url_parser(_parse_url)
_pb_hooks.use_child_bootstrap("xrdroot.gui.bench")
_pb_hooks.use_backend(
    open_root=_open_root,
    create=_create,
    macro_text=_macro_text,
    compile_formula=_compile_formula,
    evaluate_together=_evaluate_together,
    TreeNames=_TreeNames,
    FUNCTIONS=_formula_functions.FUNCTIONS,
    FormulaFunction=_formula_functions.Function,
    TMATH=_formula_functions.TMATH,
    FitFunction=_FitFunction,
    fit_shapes=_fit_shapes,
    Graph=_Graph,
    Graph2D=_Graph2D,
    GRAPHS2D=_GRAPHS2D,
    graph2d_members=_graph2d_members,
    Stack=_Stack,
    MultiGraph=_MultiGraph,
    Group=_Group,
    TREE_CLASSES=_TREE_CLASSES,
    TTreeViewer=_TTreeViewer,
    ESTIMATE=_ESTIMATE,
    DrawnHistogram=_DrawnHistogram,
    DrawnProfile=_DrawnProfile,
    Filling=_Filling,
    axes_for=_axes_for,
    is_integer=_is_integer,
    plan=_plan,
    Jagged=_Jagged,
)

__all__ = [
    "CANCELLED", "DONE", "LANES", "PROGRESS", "READY", "REFUSED", "VERBS",
    "Cancel", "Delivery", "Done", "Event", "FileRow", "InlineService",
    "Loop", "ProcessService", "Progress", "Request", "Service", "Snapshot",
    "Toggles", "Verb", "carried",
]  # fmt: skip
