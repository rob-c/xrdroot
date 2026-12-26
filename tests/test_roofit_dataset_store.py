"""A standalone RooDataSet in a ROOT file, its store, and RooFit's string variables.

ROOT 6.40's ``RooDataSet.ReadDataSetWithErrors626`` reads
``dataSet_with_errors_6_26_10.root``, a file ROOT 6.26 wrote with symmetric and
asymmetric errors. Its values and errors are the ones ROOT's own test reads back,
and the store is a ``RooVectorDataStore``, as ROOT's dynamic cast asks. The
translated cases check ROOT's ``new`` marker, a string-variable dataset and the
dataset's copy constructor, as ``RooDataSet.RooStringVarStorage`` does.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from xrdroot import open_root
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime import heap_object
from xrdroot.roofit.data.store import RooAbsDataStore, RooVectorDataStore
from xrdroot.roofit.variables import RooStringVar

#: ROOT 6.26 wrote this file beside ``testRooDataSet.cxx``; 6.40 reads it with the
#: retired ``RooAbsArg`` version 8 layout.
FIXTURE = Path(__file__).parent / "data" / "dataSet_with_errors_6_26_10.root"


def _entry(data: Any, index: int) -> tuple[float, float, float, float, float]:
    """One event's values and errors, read before the next event replaces the set."""
    event = data.get(index)
    return (
        event["x"].getVal(),
        event["x"].getError(),
        event["y"].getVal(),
        event["y"].getAsymErrorLo(),
        event["y"].getAsymErrorHi(),
    )


def test_a_standalone_dataset_root_wrote_reads_its_values_errors_and_store() -> None:
    with open_root(str(FIXTURE)) as source:
        data = source["data"]
        assert data.numEntries() == 2
        assert _entry(data, 0) == (5.0, 2.0, 9.0, -4.0, 3.0)
        assert _entry(data, 1) == (7.0, 3.0, 4.0, -2.0, 1.0)
        assert isinstance(data.store(), RooVectorDataStore)
        assert isinstance(data.store(), RooAbsDataStore)
        view: Any = data.store()
        assert (view.ClassName(), view.GetName(), view.GetTitle()) == (
            "RooVectorDataStore",
            "data",
            "data",
        )


def test_the_roofit_shims_export_the_store_and_string_variable_classes() -> None:
    assert RooAbsDataStore().ClassName() == "RooAbsDataStore"
    assert RooVectorDataStore().ClassName() == "RooVectorDataStore"
    string = RooStringVar("str", "title", "value")
    assert (string.getVal(), string.isFundamental()) == ("value", True)


def test_a_translated_new_dataset_is_on_the_heap_and_a_stack_one_is_not(capsys: Any) -> None:
    run_source(
        """
        void probe() {
          auto setp = new RooDataSet();
          RooDataSet setStack;
          printf("%d %d\\n", setp->IsOnHeap(), setStack.IsOnHeap());
        }
        """,
        "probe.C",
    )
    assert capsys.readouterr().out == "1 0\n"


def test_a_string_variable_stores_events_and_its_dataset_copies_them(capsys: Any) -> None:
    run_source(
        """
        void probe() {
          RooStringVar str("str", "test string", "");
          RooDataSet data("data", "data", str);
          data.convertToTreeStore();
          data.add(str = "str1");
          data.add(str = "str2");
          RooDataSet copy(data);
          printf("%s %s %s %s\\n", data.get(0)->getStringValue("str"),
                 data.get(1)->getStringValue("str"), copy.get(0)->getStringValue("str"),
                 copy.get(1)->getStringValue("str"));
        }
        """,
        "probe.C",
    )
    assert capsys.readouterr().out == "str1 str2 str1 str2\n"


def test_the_heap_marker_marks_a_value_with_a_dict_and_leaves_others_alone() -> None:
    marked = SimpleNamespace()
    assert heap_object(marked) is marked
    assert getattr(marked, "_cxx_on_heap", False) is True
    assert heap_object(3) == 3
