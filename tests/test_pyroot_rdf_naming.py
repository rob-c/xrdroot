"""A column's name that ROOT refuses, in ROOT's words.

Every sentence asserted is the ``std::runtime_error`` ROOT 6.40.04 throws for the same
call on a tree of one branch ``x`` - or, where it says so, on entries with no data - read
from the oracle. Where ROOT takes what xrdroot refuses, the frame's own sentence stands.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.cppstd.containers import std
from xrdroot.formula.errors import FormulaError
from xrdroot.pyroot.rdf import naming
from xrdroot.rdf import RDataFrame
from xrdroot.rdf.values import UnknownColumns

DEFINED = "A column with that name has already been Define'd. Use Redefine to force redefinition."
IN_DATA = (
    "A column with that name is already present in the input data source. Use Redefine to "
    "force redefinition."
)


@pytest.fixture
def frame(tmp_path: Any) -> Any:
    """A tree of one branch ``x``, a column ``y`` made of it, and ``z``, an alias of ``y``."""
    path = tmp_path / "main.root"
    with xrdroot.create(path) as out:
        out["m"] = {"x": np.arange(5, dtype=np.uint64)}
    made = ROOT.RDataFrame("m", str(path)).Define("y", "x + 1").Alias("z", "y")
    yield made
    made.close()


def _refused(call: Any, *arguments: Any) -> str:
    with pytest.raises(RuntimeError) as told:
        call(*arguments)
    return str(told.value)


def test_a_new_column_of_a_taken_name_is_refused_in_roots_words(frame: Any) -> None:
    aliased = (
        'An alias with that name, pointing to column "y", already exists in this branch of '
        "the computation graph."
    )
    sampled = "RDataFrame::DefinePerSample"
    assert {
        (where, name): _refused(getattr(frame, where), name, *rest)
        for where, name, rest in [
            ("Define", "x", ["1"]), ("Define", "y", ["2"]), ("Define", "z", ["2"]),
            ("Define", "rdfentry_", ["1"]), ("Define", std.string("rdfslot_"), ["1"]),
            ("DefinePerSample", "x", ["1"]), ("DefinePerSample", "y", ["1"]),
            ("Alias", "x", ["x"]), ("Alias", "y", ["x"]), ("Alias", "z", ["x"]),
        ]
    } == {
        ("Define", "x"): f'RDataFrame::Define: cannot define column "x". {IN_DATA}',
        ("Define", "y"): f'RDataFrame::Define: cannot define column "y". {DEFINED}',
        ("Define", "z"): f'RDataFrame::Define: cannot define column "z". {aliased}',
        ("Define", "rdfentry_"): f'RDataFrame::Define: cannot define column "rdfentry_". {DEFINED}',
        ("Define", "rdfslot_"): f'RDataFrame::Define: cannot define column "rdfslot_". {DEFINED}',
        ("DefinePerSample", "x"): f'{sampled}: cannot define column "x". {IN_DATA}',
        ("DefinePerSample", "y"): f'{sampled}: cannot define column "y". {DEFINED}',
        ("Alias", "x"): f'RDataFrame::Alias: cannot define column "x". {IN_DATA}',
        ("Alias", "y"): f'RDataFrame::Alias: cannot define column "y". {DEFINED}',
        ("Alias", "z"): f'RDataFrame::Alias: cannot define column "z". {aliased}',
    }  # fmt: skip
    assert frame.Define("w", "x * 2").Sum("w").GetValue() == 20  # a name that is free


def test_a_name_that_is_no_cxx_variables_is_refused_in_roots_words(frame: Any) -> None:
    """To ``Define`` it is a column that cannot be defined and to every other method a
    variation: ROOT's slip, and so the sentence a program reads."""
    ending = "Not a valid C++ variable name."
    assert _refused(frame.Define, "a.b", "1") == (
        f'RDataFrame::Define: cannot define column "a.b". {ending}'
    )
    assert _refused(frame.Define, "", "1") == (
        f'RDataFrame::Define: cannot define column "". {ending}'
    )
    assert _refused(frame.DefinePerSample, "1x", "1") == (
        f'RDataFrame::DefinePerSample: cannot define variation "1x". {ending}'
    )
    assert _refused(frame.Alias, "1x", "x") == (
        f'RDataFrame::Alias: cannot define variation "1x". {ending}'
    )
    # a column's name is a string, and only an expression that reads a keyword is refused:
    # ROOT takes ``Define("int", "1")`` (its own ``dataframe_cache`` gtest says so)
    assert frame.Define("int", "1").Sum("int").GetValue() == 5
    with pytest.raises(ValueError, match="which is not a C\\+\\+ name"):
        frame.Define(3, "1")  # no name at all


def test_a_column_to_replace_is_to_be_there_and_no_alias(frame: Any) -> None:
    assert _refused(frame.Redefine, "nope", "1") == (
        'RDataFrame::Redefine: cannot redefine or vary column "nope". No column with that '
        "name was found in the dataset. Use Define to create a new column."
    )
    assert _refused(frame.Redefine, "z", "1") == (
        'RDataFrame::Redefine: cannot redefine or vary column "z". An alias with that name, '
        'pointing to column "y", already exists. Aliases cannot be Redefined or Varied.'
    )
    assert frame.Redefine("x", "x + 10").Sum("x").GetValue() == 60
    with pytest.raises(ValueError, match="this frame has none called 'rdfentry_'"):
        frame.Redefine("rdfentry_", "1")  # ROOT's own: the frame's to refuse
    assert naming.NOT_THERE.format("Vary", "q").startswith("RDataFrame::Vary: cannot redefine")


def test_an_unknown_column_is_named_as_root_names_it(frame: Any, tmp_path: Any) -> None:
    assert _refused(frame.Sum, "nope") == 'Unknown column: "nope"'
    assert _refused(frame.Take["ULong64_t"], "gone") == 'Unknown column: "gone"'
    assert _refused(frame.Alias, "w", "nope") == 'Unknown column: "nope"'
    assert _refused(frame.Snapshot, "t", str(tmp_path / "out.root"), ["gone"]) == (
        'Unknown column: "gone"'
    )
    model = ("h", "h", 2, 0.0, 1.0, 2, 0.0, 1.0)
    assert _refused(frame.Histo2D, model, "nope", "nada") == 'Unknown columns: "nada", "nope"'
    assert _refused(frame.Histo1D, ("h", "h", 2, 0.0, 1.0), "x", "fr.w") == (
        'Unknown column: "fr.w"'
    )
    with pytest.raises(TypeError):
        frame.Alias("w")  # no column named: the frame's to refuse
    assert frame.Alias("w", "x").Sum("w").GetValue() == 10


def test_every_unknown_name_of_a_call_is_refused_together_and_an_expression_alone() -> None:
    frame = RDataFrame(3).Define("x", "1.0")
    with pytest.raises(UnknownColumns) as told:
        frame.Histo2D(("h", "h", 2, 0.0, 1.0, 2, 0.0, 1.0), "nope", "nada")
    assert told.value.names == ["nada", "nope"] and told.value.name == "nada"
    assert isinstance(told.value, FormulaError) and str(told.value).startswith(
        "'nope' in 'nope' is not a column of this frame"
    )
    with pytest.raises(FormulaError, match="'nope' in 'nope \\+ 1' is not a column") as other:
        frame.Sum("nope + 1")  # an expression is wrong as an expression is
    assert not isinstance(other.value, UnknownColumns)
    assert frame.Sum("x + 1").GetValue() == 6.0


def test_entries_with_no_data_have_no_column_to_be_missing(frame: Any) -> None:
    """ROOT knows no column of an ``EmptyDS`` by any name - not one a ``Define`` made - and
    gives a default only to a column that is there. Of data it asks neither: a later file may
    have the column, so every name is one the data could hold, and a ``Define``'d column has
    a value at every entry, which ROOT's own answers below are (measured on 6.40.04)."""
    empty = ROOT.RDataFrame(2).Define("q", "1")
    assert _refused(empty.FilterAvailable, "rndm") == 'Unknown column: "rndm"'
    assert _refused(empty.FilterMissing, "q") == 'Unknown column: "q"'
    assert _refused(empty.DefaultValueFor["double"], "nothing", 1.5) == (
        'RDataFrame::DefaultValueFor: cannot provide default values for column "nothing". No '
        "column with that name was found in the dataset. Use Define to create a new column."
    )
    assert empty.DefaultValueFor("q", 0).Sum("q").GetValue() == 2.0
    assert frame.FilterAvailable("nothing").Count().GetValue() == 0
    assert frame.FilterMissing("nothing").Count().GetValue() == 5
    for method in (frame.FilterAvailable, frame.FilterMissing):
        with pytest.raises(TypeError):
            method()
    assert frame.DefaultValueFor("nothing", 1.5).Sum("nothing").GetValue() == 7.5
    with pytest.raises(TypeError):
        frame.DefaultValueFor()


def test_the_older_names_of_roots_own_columns_are_refused_as_the_aliases_they_are() -> None:
    """``tdfentry_`` and ``tdfslot_`` are aliases to ROOT, so it says of each what it says
    of any alias."""
    frame = ROOT.RDataFrame(10)
    there = (
        'An alias with that name, pointing to column "rdfentry_", already exists in this '
        "branch of the computation graph."
    )
    assert _refused(frame.Alias, "tdfentry_", "rdfentry_") == (
        f'RDataFrame::Alias: cannot define column "tdfentry_". {there}'
    )
    assert _refused(frame.Define, "tdfentry_", "1") == (
        f'RDataFrame::Define: cannot define column "tdfentry_". {there}'
    )
    assert _refused(frame.Redefine, "tdfentry_", "1") == (
        'RDataFrame::Redefine: cannot redefine or vary column "tdfentry_". An alias with '
        'that name, pointing to column "rdfentry_", already exists. Aliases cannot be '
        "Redefined or Varied."
    )
    assert frame.Max("tdfentry_").GetValue() == 9


def test_a_varied_column_is_replaced_by_no_method_and_each_says_so_in_its_own_words() -> None:
    made = ROOT.RDataFrame(10).Define("x", "1.0")
    varied = made.Vary("x", "ROOT::RVecD{x - 1, x + 1}", ["down", "up"])
    assert _refused(varied.Redefine, "x", "2.0") == (
        'RDataFrame::Redefine: cannot redefine column "x". The column depends on one or more '
        "systematic variations and re-defining varied columns is not supported."
    )
    for where in ("RedefineSlot", "RedefineSlotEntry"):
        assert _refused(getattr(varied, where), "x", lambda slot: 2.0) == (
            f"RDataFrame::{where}: this operation cannot work with columns that depend on "
            "systematic variations."
        )


def test_a_range_is_refused_as_root_refuses_one() -> None:
    """A stride of nothing or an end before the beginning; and then any range at all while
    ROOT's threads are on - of a frame made before they were, too, since ROOT asks whether
    they are on and not how many slots the frame has."""
    frame = ROOT.RDataFrame(10)
    span = "Range: stride must be strictly greater than 0 and end must be greater than begin."
    assert _refused(frame.Range, 5, 2) == span == _refused(frame.Range, 0, 5, 0)
    assert frame.Range(5, 0).Count().GetValue() == 5  # an end of 0 is no end
    assert frame.Range(3, 3).Count().GetValue() == 0
    assert frame.Range(1, 5, 2).Count().GetValue() == 2
    assert frame.Range(0).Count().GetValue() == 10
    with pytest.raises(TypeError):
        frame.Range()  # no numbers at all: the frame's to refuse
    threaded = "Range was called with ImplicitMT enabled, but multi-thread is not supported."
    ROOT.EnableImplicitMT(4)
    try:
        assert _refused(frame.Range, 1, 5, 2) == threaded == _refused(ROOT.RDataFrame(0).Range, 0)
        assert _refused(frame.Range, 5, 2) == span  # asked first, as ROOT asks it
    finally:
        ROOT.DisableImplicitMT()
