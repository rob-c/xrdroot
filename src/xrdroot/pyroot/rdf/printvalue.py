"""``ROOT.cling``: what the interpreter says of a value a macro prints.

ROOT specialises ``cling::printValue`` for the two holders of a data source it has -
``ROOT/RDataFrame.hxx`` and ``ROOT/RDataSource.hxx`` - and a test that prints a frame
reads that sentence: ``cling::printValue(&df)``. What it says of a frame is the data
source's own ``AsString()``, or, for a frame with no data source at all, how many
entries it will make; of a data source it is that ``AsString()`` too. Measured on ROOT
6.40.04, where ``RCsvDS::GetLabel()`` is ``RCsv`` and its ``AsString()`` is
``CSV data source`` - the sentence names the second, not the first.
"""

from __future__ import annotations

from typing import Any

from ...rdf.patchwork import Patched
from ...rdf.sources import Empty, Joined, Table
from ...rdf.tabular import Columns

__all__ = ["cling"]

#: What ROOT's stock data sources answer ``AsString()`` with, by the name xrdroot gives the
#: source: ROOT tells a source's *label* from what it says of itself, and a chart says the
#: second. Measured on ROOT 6.40.04 for each source named here.
AS_STRING = {
    "TrivialDS": "trivial data source",
    "RCsv": "CSV data source",
}

#: ``TTreeDS``, the data source a frame over a ``TTree`` or a ``TChain`` reads through, and
#: the one an ``RNTuple`` chain reads through: neither is a class of ROOT's, so neither is
#: named by a label of its own.
TREES = "TTree data source"
NTUPLES = "RNTuple data source"


def _source_of(frame: Any) -> Any:
    """The data source a frame is over: what the graph it was made of reads."""
    graph = getattr(getattr(frame, "_inner", frame), "_graph", None)
    return getattr(graph, "source", None)


def _as_string(source: Any) -> str:
    """What ``source`` says of itself, as ROOT's ``RDataSource::AsString()`` does.

    A source a macro declared itself is asked, since that is where ROOT asks: its own
    ``AsString()`` if it declares one, and otherwise the label the base class answers with.
    """
    main = getattr(source, "main", source)
    if isinstance(main, Joined):
        return NTUPLES
    if isinstance(main, (Table, Patched)):
        return TREES
    own = getattr(source, "source", None)
    if own is not None and hasattr(own, "GetLabel"):
        said = getattr(own, "AsString", None)
        return str(said() if callable(said) else own.GetLabel())
    if isinstance(main, Columns):
        return AS_STRING.get(str(getattr(main, "data_source", main.label)), main.label)
    return str(getattr(main, "data_source", ""))


class _Cling:
    """``cling``: the namespace a translated macro's ``cling::printValue`` reaches."""

    @staticmethod
    def printValue(value: Any) -> str:
        """``cling::printValue(value)``: the sentence ROOT's interpreter prints for it."""
        source = _source_of(value)
        if source is None:
            return f"@0x{id(value):x}"
        if isinstance(source, Empty):
            return f"An empty data frame that will create {source.entries} entries\n"
        return f'A data frame associated to the data source "{_as_string(source)}"'


cling = _Cling()
