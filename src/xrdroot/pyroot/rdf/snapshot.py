"""``ROOT.RDF.RSnapshotOptions``: how ``Snapshot`` writes, as ROOT's options say it.

ROOT passes ``Snapshot`` a struct of options as its fourth argument; this is
that struct, and :func:`keywords_of` the keywords xrdroot's own ``Snapshot``
takes for it: the mode, laziness, entries per cluster, the compression
algorithm and whether the output is a ``TTree`` or an RNTuple.
"""

from __future__ import annotations

from typing import Any

__all__ = ["RSnapshotOptions", "ESnapshotOutputFormat", "keywords_of"]

#: ``ROOT::RCompressionSetting::EAlgorithm``'s algorithms, by number, as xrdroot names them.
ALGORITHMS = {1: "zlib", 2: "lzma", 4: "lz4", 5: "zstd"}


class ESnapshotOutputFormat:
    """``ROOT::RDF::ESnapshotOutputFormat``: what ``Snapshot`` writes."""

    kDefault = 0
    kTTree = 1
    kRNTuple = 2


class RSnapshotOptions:
    """``ROOT::RDF::RSnapshotOptions``, with ROOT's members and their defaults."""

    def __init__(
        self,
        mode: str = "RECREATE",
        comprAlgo: int = 0,
        comprLevel: int = 1,
        autoFlush: int = 0,
        splitLevel: int = 99,
        lazy: bool = False,
        overwriteIfExists: bool = False,
        vector2RVec: bool = True,
        basketSize: int = -1,
        outputFormat: int = ESnapshotOutputFormat.kDefault,
        approxZippedClusterSize: int = 128 * 1024 * 1024,
        maxUnzippedClusterSize: int = 1280 * 1024 * 1024,
        initUnzippedPageSize: int = 256,
        maxUnzippedPageSize: int = 1024 * 1024,
        enablePageChecksums: bool = True,
        enableSamePageMerging: bool = True,
    ) -> None:
        self.fMode = mode
        self.fCompressionAlgorithm = comprAlgo
        self.fCompressionLevel = comprLevel
        self.fAutoFlush = autoFlush
        self.fSplitLevel = splitLevel
        self.fLazy = lazy
        self.fOverwriteIfExists = overwriteIfExists
        self.fVector2RVec = vector2RVec
        self.fBasketSize = basketSize
        self.fOutputFormat = outputFormat
        self.fIncludeVariations = False
        self.fApproxZippedClusterSize = approxZippedClusterSize
        self.fMaxUnzippedClusterSize = maxUnzippedClusterSize
        self.fInitialUnzippedPageSize = initUnzippedPageSize
        self.fMaxUnzippedPageSize = maxUnzippedPageSize
        self.fEnablePageChecksums = enablePageChecksums
        self.fEnableSamePageMerging = enableSamePageMerging

    def __repr__(self) -> str:
        return f"<ROOT.RDF.RSnapshotOptions mode={self.fMode!r} lazy={self.fLazy}>"


def rvec_branch(code: str) -> Any:
    """The payload is a numeric vector, but its class name survives a round trip."""
    from ...wbranch import CXX, Vector

    return Vector(code, f"ROOT::VecOps::RVec<{CXX[code]}>")


def keywords_of(options: Any) -> dict[str, Any]:
    """What ``options`` asks of xrdroot's ``Snapshot``, as its keywords; nothing for none."""
    if options is None:
        return {}
    found: dict[str, Any] = {
        "mode": str(options.fMode).upper(),
        "lazy": bool(options.fLazy),
        "auto_flush": int(options.fAutoFlush),
        "rntuple": int(options.fOutputFormat) == ESnapshotOutputFormat.kRNTuple,
        "include_variations": bool(options.fIncludeVariations),
    }
    if int(options.fCompressionLevel) == 0:
        found["compression"] = None
    elif int(options.fCompressionAlgorithm) in ALGORITHMS:
        found["compression"] = ALGORITHMS[int(options.fCompressionAlgorithm)]
    return found


def storage_options(options: RSnapshotOptions, given: dict[str, Any]) -> None:
    """Keep explicit writer keywords and freeze the settings before a lazy action runs."""
    given.setdefault("overwrite", bool(options.fOverwriteIfExists))
    if int(options.fCompressionAlgorithm) in ALGORITHMS:
        given.setdefault("level", int(options.fCompressionLevel))
    if not given["rntuple"]:
        return
    if "compression" not in given:
        given["compression"] = "zstd"
        given.setdefault("level", 5)
    checksums = bool(options.fEnablePageChecksums)
    given.setdefault("ntuple_options", {
        "cluster_size": min(int(options.fApproxZippedClusterSize),
                            int(options.fMaxUnzippedClusterSize)),
        "page_size": int(options.fMaxUnzippedPageSize),
        "page_checksums": checksums,
        "merge_pages": checksums and bool(options.fEnableSamePageMerging),
    })


def warn_format(frame: Any, options: Any, given: dict[str, Any]) -> None:
    """Tell callers which file format and tuning options the writer will use."""
    from ..core.messages import Warning

    if given.get("rntuple"):
        defaults = RSnapshotOptions()
        for name in ("fAutoFlush", "fSplitLevel", "fBasketSize"):
            if getattr(options, name, None) not in (None, getattr(defaults, name)):
                Warning("Snapshot", f"The TTree-specific {name} option in RSnapshotOptions has "
                        "been set, but the output format is set to RNTuple, so this option won't "
                        "have any effect. Use the fNTupleWriteOptions option available in "
                        "RSnapshotOptions to configure the output RNTuple. Alternatively, change "
                        "fOutputFormat to snapshot to TTree instead.")
    elif (getattr(options, "fOutputFormat", 0) == ESnapshotOutputFormat.kDefault
          and getattr(frame._graph.source, "data_source", "") == "RNTupleDS"):
        Warning("Snapshot", "The default Snapshot output data format is TTree, but the input "
                "data format is RNTuple. If you want to Snapshot to RNTuple or suppress this "
                "warning, set the appropriate fOutputFormat option in RSnapshotOptions. Note "
                "that this current default behaviour might change in the future.")


def watch_lazy(result: Any, given: dict[str, Any]) -> None:
    """Copies of a result share a booking, so watch the booking itself."""
    import weakref

    if given.get("lazy"):
        booking = result._inner
        finaliser = weakref.finalize(booking, _warn_untriggered, booking._written)
        finaliser.atexit = False


def _warn_untriggered(written: Any) -> None:
    """The last reference to a lazy snapshot can disappear before any event loop runs."""
    from ..core.messages import Warning

    if not written.IsReady():
        Warning("Snapshot", "A lazy Snapshot action was booked but never triggered.")


def tree_fields(frame: Any, columns: Any, options: dict[str, Any]) -> Any:
    """Keep a tree's streamer layouts and the count leaves needed by selected arrays."""
    from ...rdf import _schema
    from ...tree import TTree
    from .frame import _source_branch

    tree = _schema(getattr(frame._graph.source, "table", None))
    if not options.get("rntuple") or not isinstance(tree, TTree):
        return columns
    names = frame._names(columns, None, "Snapshot")
    if columns is None:
        names = _whole_branches(frame, tree, names)
    fields = options.setdefault("ntuple_fields", {})
    selected = set(names)
    written = []
    for name in names:
        branch = _source_branch(frame._graph, frame._columns.get(name))
        if branch is not None:
            count = _tree_field(branch, name, fields, "vector_factory" in options)
            if count and count not in selected:
                written.append(count)
                selected.add(count)
        written.append(name)
    return written


def _whole_branches(frame: Any, tree: Any, names: list[str]) -> list[str]:
    """Prefer a complete split record over its individually readable member columns."""
    from ...tree import Group
    from ..ntuple.importer import _children

    selected = set(names)
    for record in tree.records:
        branch = tree.branches.get(record.name)
        if not isinstance(branch, Group) or record.classname not in branch._source.streamers():
            continue
        if frame._made(record.name):
            continue
        members = _children(record)
        selected.difference_update(
            name for name, child in tree.branches.items()
            if id(child.record) in members and not frame._made(name)
        )
        selected.add(record.name)
    return [name for name in frame._in_order() if name in selected]


def _tree_field(branch: Any, name: str, fields: dict[str, Any], rvec: bool) -> str | None:
    from ...rntuple.writer import CXX, CollectionSpec
    from ..ntuple.importer import _record

    if branch.typename in ("dict", "list") or str(branch.typename).startswith("list[list["):
        layout = _record(branch)
        spec = layout.spec()
        if layout.depth and rvec:
            item = layout._replace(depth=layout.depth - 1).typename
            spec = CollectionSpec(f"ROOT::VecOps::RVec<{item}>", spec.item)
        fields[name] = spec, layout.entries
    elif branch.is_jagged and branch.typename in CXX:
        count = branch.leaf.count
        container = "ROOT::VecOps::RVec" if rvec or count else "std::vector"
        item = CXX[branch.typename]
        fields[name] = CollectionSpec(f"{container}<{item}>", item), None
        if count:
            return str(count.name)
    return None
