"""ROOT's trees, as PyROOT scripts and translated macros use them.

``TTree``, ``TNtuple``, ``TNtupleD`` and ``TChain``, their ``TBranch`` and
``TLeaf``, ``TEntryList``, ``TTreeFormula`` - one expression of a tree's
branches, evaluated an entry at a time - ``TTreeReader`` with its values and
arrays, and ``TTreeProcessorMT`` and ``TTreeProcessorMP``, which hand a
function a reader over one piece of a dataset at a time - by ROOT's names,
with ROOT's arguments and what ROOT gives back - over xrdroot's own reader,
writer, ``Draw`` and ``Scan``. A tree is filled through addresses, as in
C++: see :mod:`.addresses` for what stands for a pointer here, and
:mod:`.tree` for how ``Branch`` and ``Fill`` use them.

:func:`wrap` is how ``TFile::Get`` - ``core``'s - hands back a tree it read:
the :class:`xrdroot.TTree` or :class:`xrdroot.Chain` as one of these. The
places ``core`` plugs itself in are in :mod:`._base`.
"""

from __future__ import annotations

from typing import Any

from ._base import hooks as hooks
from .basket import TBasket
from .branches import TBranch, TBranchElement, TBranchObject, TLeaf
from .bulkread import TBulkBranchRead, frombuf
from .cache import TTreeCache, TTreeCacheUnzip, TTreePerfStats
from .chain import TChain
from .core import TClusterIterator
from .entrylist import TEntryList, TEntryListArray, TEventList
from .formula import TTreeFormula
from .friends import RFriendInfo, TChainIndex, TreeUtils, TTreeIndex
from .ntuple import TNtuple, TNtupleD
from .player import TTreePlayer
from .processors import TTreeProcessorMP, TTreeProcessorMT
from .proxies import *  # noqa: F403  # ROOT's branch proxies, each by its own name
from .proxies import __all__ as _proxies
from .reader import TTreeReader, TTreeReaderArray, TTreeReaderValue, _Read
from .readerfast import TTreeReaderFast, TTreeReaderValueFast
from .readspeed import (
    EvalThroughput,
    EvalThroughputMT,
    EvalThroughputST,
    ParseArgs,
    ReadSpeed,
    ReadSpeedRegex,
)
from .selector import TSelector, TSelectorList
from .table import TTreeTableInterface
from .tree import TTree
from .viewer import TTreeViewer
from .viewitems import TTVLVEntry
from .viewrecords import TTVRecord, TTVSession

#: ``ROOT::ReadSpeed``'s free functions, also here: a translated test calls one unqualified
#: inside a method of a class derived from ``testing::Test``, and the translation asks the
#: host for such a name - which is this namespace - rather than the namespace it used.
__all__ = [
    "TTree",
    "TBulkBranchRead",
    "frombuf",
    "TNtuple",
    "TNtupleD",
    "TChain",
    "TBranch",
    "TBranchElement",
    "TBranchObject",
    "TLeaf",
    "TEntryList",
    "TEntryListArray",
    "TEventList",
    "TTreeIndex",
    "TChainIndex",
    "RFriendInfo",
    "TreeUtils",
    "TClusterIterator",
    "TTreeFormula",
    "TTreeReader",
    "TTreeReaderValue",
    "TTreeReaderFast",
    "TTreeReaderValueFast",
    "TTreeReaderArray",
    "TSelector",
    "TSelectorList",
    "TBasket",
    "TTreeViewer",
    "TTVLVEntry",
    "TTVRecord",
    "TTVSession",
    "TTreePlayer",
    "TTreeProcessorMT",
    "TTreeProcessorMP",
    "TTreeCache",
    "TTreeCacheUnzip",
    "TTreePerfStats",
    "TTreeTableInterface",
    "ReadSpeed",
    "ReadSpeedRegex",
    "EvalThroughput",
    "EvalThroughputMT",
    "EvalThroughputST",
    "ParseArgs",
    *_proxies,
]

#: The class each of ROOT's tree classes is read back as.
CLASSES: dict[str, Any] = {"TTree": TTree, "TNtuple": TNtuple, "TNtupleD": TNtupleD}


def wrap(source: Any, classname: str = "TTree", key: Any = None) -> Any:
    """The tree class here over an :class:`xrdroot.TTree` or :class:`xrdroot.Chain` read already.

    ``key`` is the :class:`xrdroot.Key` a tree was read from, which ``Print``
    counts in its totals as ROOT does.
    """
    if classname == "TChain":
        return TChain._from_record(source)
    if hasattr(source, "spans"):
        made = TChain(source.name)
        made._source = source
        made._files = [(name, source.name) for name in source.files]
        return made
    made = CLASSES.get(classname, TTree)._over(source, classname)
    made._tree_key = key
    return made


#: ``ROOT::Internal``'s and ``ROOT::Experimental``'s reader names, for the namespaces that
#: gather them: the experimental reader is ROOT 7's, and the class a value reader shares -
#: ``TTreeReaderValueBase`` - is the one ``kSetupMatch`` belongs to.
INTERNAL: dict[str, Any] = {"TTreeReaderValueBase": _Read, "TTreeReaderFast": TTreeReaderFast,
                            "TTreeReaderValueFast": TTreeReaderValueFast}  # fmt: skip
