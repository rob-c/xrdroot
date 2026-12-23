"""``Vary`` and ``RDF.Experimental.VariationsFor`` as a ROOT program calls them.

The keys, values, names and refusals are ROOT 6.40.04's: its own ``dataframe_vary.cxx``
states most of them, and the rest were printed by ROOT for the same frames.
"""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot import create
from xrdroot.pycint.runtime import f32
from xrdroot.tree import Jagged

VariationsFor = ROOT.RDF.Experimental.VariationsFor


def _frame():
    return ROOT.RDataFrame(10).Define("x", "1").Define("y", "42")


@pytest.fixture(scope="module")
def declared():
    """C++ functions of one entry, as a macro gives ``Vary``: ROOT's ``RVec`` of a value for
    each tag, and its ``RVec`` of those for several columns."""
    ROOT.gInterpreter.Declare(
        "ROOT::RVecI vary_fixed() { return {-1, 2}; }\n"
        "ROOT::RVecI vary_shifted(int x) { return {x - 1, x + 1}; }\n"
        "ROOT::RVec<ROOT::RVecI> vary_both(int x, int y) {"
        " return {{x - 1, x + 1}, {y - 1, y + 1}}; }\n"
        "float vary_sample(unsigned int slot, const ROOT::RDF::RSampleInfo &id) {"
        " return 0.5f; }\n"
        "int vary_scalar(int x) { return x; }\n"
    )
    return ROOT


def test_a_string_of_cpp_varies_a_column_by_number_or_by_name():
    """ROOT's ``JittedVary``: the tags are numbered when only their count is given."""
    sums = VariationsFor(_frame().Vary("x", "ROOT::RVecI{-1*x, 2*x}", 2).Sum("x"))
    keys = sums.GetKeys()
    assert isinstance(keys, ROOT.std.vector["std::string"])
    assert list(keys) == ["nominal", "x:0", "x:1"]
    assert (sums["nominal"], sums["x:0"], sums["x:1"]) == (10, -10, 20)
    named = _frame().Vary("x", "ROOT::RVecI{-1*x, 2*x}", ["down", "up"], "scale")
    sums = VariationsFor(named.Sum("x"))
    assert list(sums.GetKeys()) == ["nominal", "scale:down", "scale:up"]
    assert (sums["scale:down"], sums["scale:up"]) == (-10, 20)
    assert len(sums) == 3 and "scale:up" in sums and "scale:0" not in sums
    assert repr(sums) == "<RResultMap of nominal, scale:down, scale:up>"


def test_a_string_that_is_only_braces_is_given_the_columns_type():
    """ROOT's short-hand: ``{...}`` is an ``RVec`` of the column's type, and of several
    columns an ``RVec`` of those."""
    sums = VariationsFor(_frame().Vary("x", "{-1*x, 2*x}", ["down", "up"]).Sum("x"))
    assert (sums["nominal"], sums["x:down"], sums["x:up"]) == (10, -10, 20)
    both = _frame().Vary(["x", "y"], "{{-1*x, 2*x}, {y - 1, y + 1}}", ["lo", "hi"], "xy")
    sums = VariationsFor(both.Define("d", "x * 100 + y").Sum("d"))
    assert list(sums.GetKeys()) == ["nominal", "xy:hi", "xy:lo"]
    assert (sums["nominal"], sums["xy:lo"], sums["xy:hi"]) == (1420, -590, 2430)


def test_the_arguments_may_be_named_as_roots_are():
    varied = _frame().Vary(
        colName="x", expression="ROOT::RVecI{0, 2}", variationTags=["down", "up"],
        variationName="named",
    )  # fmt: skip
    assert list(VariationsFor(varied.Sum("x")).GetKeys()) == ["nominal", "named:down", "named:up"]
    counted = _frame().Vary(colNames=["x"], expression="ROOT::RVecI{0, 2}", nVariations=2)
    assert list(VariationsFor(counted.Sum("x")).GetKeys()) == ["nominal", "x:0", "x:1"]


def test_a_macros_function_is_checked_against_the_columns_type(declared):
    """``RequireVariationsHaveConsistentType``: ROOT compiles one answer of a ``Vary``
    function into the type of the column it varies, so an ``RVecI`` cannot vary a ``float``
    column. A translation of this kit's own says nothing beside the function yet, so the
    type is read off the value its body builds - ``ROOT.RVecI{-1, 2}`` is an
    ``RVec<int>`` - and a column that a ``Define`` declared a ``float`` is refused.
    """
    def one_float():
        return f32(1.0)

    one_float.__module__ = "__cint__"  # a macro's lambda, as its translation defines one
    frame = ROOT.RDataFrame(10).Define("x", one_float)
    with pytest.raises(RuntimeError) as told:
        frame.Vary("x", declared.vary_fixed, [], 2)
    assert str(told.value) == (
        'Varied values for column "x" have a different type (int) than the nominal value (float).'
    )
    frame.close()


def test_a_macros_function_is_called_for_each_entry(declared):
    """ROOT's ``SimpleSum`` and ``VaryTakingInputColumns``: a function of no column is
    called once an entry all the same."""
    fixed = _frame().Vary("x", declared.vary_fixed, [], 2)
    sums = VariationsFor(fixed.Sum("x"))
    assert (sums["nominal"], sums["x:0"], sums["x:1"]) == (10, -10, 20)
    shifted = _frame().Vary("x", declared.vary_shifted, ["x"], ["down", "up"])
    sums = VariationsFor(shifted.Sum("x"))
    assert (sums["nominal"], sums["x:down"], sums["x:up"]) == (10, 0, 20)


def test_a_macros_function_of_several_columns_gives_a_vector_for_each(declared):
    both = _frame().Vary(["x", "y"], declared.vary_both, ["x", "y"], ["lo", "hi"], "xy")
    sums = VariationsFor(both.Define("d", "x * 100 + y").Sum("d"))
    assert (sums["nominal"], sums["xy:lo"], sums["xy:hi"]) == (1420, 410, 2430)


def test_a_python_function_is_given_whole_batches():
    def doubled(x):
        return Jagged(np.stack([x - 1, x * 2], axis=1).ravel(), np.arange(len(x) + 1) * 2)

    sums = VariationsFor(_frame().Vary("x", doubled, ["x"], ["down", "up"]).Sum("x"))
    assert (sums["nominal"], sums["x:down"], sums["x:up"]) == (10, 0, 20)

    def fixed():
        return [0, 3]

    one = ROOT.RDataFrame(1).Define("x", "1").Vary("x", fixed, [], 2)
    assert VariationsFor(one.Sum("x"))["x:1"] == 3


def test_the_map_is_iterated_as_pairs_of_a_key_and_a_pointer():
    varied = _frame().Vary("x", "ROOT::RVecI{-1*x, 2*x}", ["down", "up"])
    found = {pair.first: pair.second.GetValue() for pair in VariationsFor(varied.Sum("x"))}
    assert found == {"nominal": 10, "x:down": -10, "x:up": 20}
    assert dict(VariationsFor(varied.Mean("x")))["x:up"].GetValue() == 2.0
    with pytest.raises(RuntimeError) as told:
        VariationsFor(varied.Sum("x"))["x:left"]
    assert str(told.value) == 'RResultMap: no result with key "x:left".'


def test_a_varied_named_result_is_named_after_the_nominal_and_its_key():
    """ROOT copies the nominal result and calls a ``TNamed`` copy ``NAME_variation_tag``."""
    varied = _frame().Vary("x", "ROOT::RVecI{x - 1, x + 1}", ["m", "k"], "a")
    histograms = VariationsFor(varied.Histo1D(("MyName", "MyTitle", 10, -10.0, 10.0), "x"))
    names = [histograms[key].GetName() for key in ("nominal", "a:m", "a:k", "a:m")]
    assert names == ["MyName", "MyName_a_m", "MyName_a_k", "MyName_a_m"]
    assert histograms["a:m"].GetDirectory() is None
    assert [histograms[key].GetMean() for key in ("nominal", "a:m", "a:k")] == [1.0, 0.0, 2.0]
    graphs = VariationsFor(varied.Graph("x", "y"))
    assert (graphs["nominal"].GetName(), graphs["a:m"].GetName()) == ("y_vs_x", "y_vs_x_a_m")
    again = VariationsFor(varied.Histo1D(("Again", "", 10, -10.0, 10.0), "x"))
    assert [(pair.first, pair.second.GetName()) for pair in again] == [
        ("nominal", "Again"), ("a:k", "Again_a_k"), ("a:m", "Again_a_m"),
    ]  # fmt: skip


def test_take_of_a_varied_column_is_a_vector_in_each_universe():
    varied = ROOT.RDataFrame(3).Define("x", "1").Vary("x", "ROOT::RVecI{0, 2}", ["down", "up"])
    taken = VariationsFor(varied.Take["int"]("x"))
    assert list(taken["x:up"]) == [2, 2, 2] and list(taken["nominal"]) == [1, 1, 1]
    assert isinstance(taken["x:down"], ROOT.std.vector["int"])


def test_get_variations_describes_each_vary_as_root_does():
    one = _frame().Vary("x", "ROOT::RVecI{0, 2}", 2)
    assert one.GetVariations().AsString() == "Variations {x:0, x:1} affect column x\n"
    both = one.Vary(["x", "y"], "ROOT::RVec<ROOT::RVecI>{{-1, 1}, {9, 11}}", 2, "xy")
    described = both.GetVariations()
    assert str(described) == described.AsString() == (
        "Variations {x:0, x:1} affect column x\n"
        "Variations {xy:0, xy:1} affect columns {x, y}\n"
    )  # fmt: skip
    assert _frame().GetVariations().AsString() == ""


def test_get_variations_prints_what_it_says(capsys):
    _frame().Vary("x", "ROOT::RVecI{0, 2}", 2).GetVariations().Print()
    assert capsys.readouterr().out == "Variations {x:0, x:1} affect column x\n"


def test_vary_refuses_in_roots_words_what_root_refuses():
    frame = _frame().Alias("also", "x")
    with pytest.raises(RuntimeError) as told:
        frame.Vary("z", "ROOT::RVecI{-1, 2}", 2)
    assert str(told.value) == (
        'RDataFrame::Vary: cannot redefine or vary column "z". No column with that name was '
        "found in the dataset. Use Define to create a new column."
    )
    with pytest.raises(RuntimeError) as told:
        frame.Vary(["x", "also"], "ROOT::RVec<ROOT::RVecI>{{0}, {0}}", 1, "xyvariation")
    assert str(told.value) == (
        'RDataFrame::Vary: cannot redefine or vary column "also". An alias with that name, '
        'pointing to column "x", already exists. Aliases cannot be Redefined or Varied.'
    )
    with pytest.raises(RuntimeError) as told:
        frame.Vary(["x", "x"], "ROOT::RVec<ROOT::RVecI>{{0}, {0}}", 1, "broken")
    assert str(told.value) == "A column name was passed to the same Vary invocation multiple times."


def _ntuple_frame(path, row):
    """A frame over an RNTuple of one float column called ``x``: a data source declares its
    columns' types, which is the only place they are known without a translation to say them.
    """
    with create(str(path)) as out:
        ntuple = out.rntuple("ntuple", {"x": "float"})
        ntuple.fill(**row)
    return ROOT.RDF.FromRNTuple("ntuple", str(path))


def test_a_functions_values_must_be_of_the_columns_type(tmp_path):
    """ROOT compiles one answer of a ``Vary`` function into the column's own type, and its
    translation says what the function answers with; a ``float`` column cannot be varied by
    an ``RVecI``."""
    def varied_int():
        return ROOT.RVecI([-1, 2])

    varied_int.__cxx_returns__ = "ROOT::RVecI"  # what a translation writes beside it
    frame = _ntuple_frame(tmp_path / "one.root", {"x": 1.0})
    with pytest.raises(RuntimeError) as told:
        frame.Vary("x", varied_int, [], 2)
    assert str(told.value) == (
        'Varied values for column "x" have a different type (int) than the nominal value (float).'
    )

    def varied_text():
        return ROOT.RVec["string"](["a"])

    varied_text.__cxx_returns__ = "ROOT::RVec<std::string>"
    with pytest.raises(RuntimeError) as told:
        frame.Vary("x", varied_text, [], 2)
    assert str(told.value) == (
        'Varied values for column "x" have a different type (std::string) than the nominal '
        "value (float)."
    )
    frame.close()


def test_a_function_of_the_columns_type_is_varied(tmp_path):
    def varied_float():
        return ROOT.RVecF([-1.0, 2.0])

    varied_float.__cxx_returns__ = "ROOT::RVec<Float_t>"
    frame = _ntuple_frame(tmp_path / "two.root", {"x": 1.0})
    varied = frame.Vary("x", varied_float, [], 2)
    sums = VariationsFor(varied.Sum("x"))
    assert sums["x:0"] == pytest.approx(-1.0)
    assert sums["x:1"] == pytest.approx(2.0)
    varied.close()
    frame.close()


def test_columns_of_a_different_type_cannot_be_varied_together():
    """ROOT varies columns of one type at a time: its function is given one value for each
    of them, so a ``float`` and an ``int`` cannot share one answer."""
    frame = ROOT.RDataFrame(10).Define("x", "1.f").Define("y", "42")
    with pytest.raises(RuntimeError) as told:
        frame.Vary(["x", "y"], "ROOT::RVec<ROOT::RVecF>{{0.f}, {0.f}}", 1, "broken")
    assert str(told.value) == "Cannot simultaneously vary multiple columns of different types."


def test_columns_of_collections_of_a_different_type_cannot_be_varied_together(tmp_path):
    """ROOT's ``IncompatibleColumnTypes``: a ``float`` collection and an ``int`` one are two
    types, whatever a collection of each is worth."""
    path = tmp_path / "collections.root"
    with create(str(path)) as out:
        ntuple = out.rntuple("ntuple", {"v": "ROOT::VecOps::RVec<float>",
                                       "w": "ROOT::VecOps::RVec<int>"})  # fmt: skip
        ntuple.fill(v=[1.0], w=[1])
    frame = ROOT.RDF.FromRNTuple("ntuple", str(path))
    with pytest.raises(RuntimeError) as told:
        frame.Vary(["v", "w"], "ROOT::RVec<ROOT::RVecF>{{1.f}, {1.f}}", 1, "broken")
    assert str(told.value) == "Cannot simultaneously vary multiple columns of different types."
    frame.close()


def test_a_string_that_makes_no_collection_is_refused_in_roots_words():
    not_rvec = "Jitted Vary expressions must return an RVec object. The following expression "
    with pytest.raises(RuntimeError) as told:
        _frame().Vary("x", "0", 2)
    assert str(told.value) == not_rvec + "return type is 'int' instead:\n0"
    with pytest.raises(RuntimeError) as told:
        _frame().Vary(["x", "y"], "", 1, "broken")
    assert str(told.value) == not_rvec + "return type is 'void' instead:\n"


def test_what_only_xrdroot_can_be_asked_is_refused_in_its_own_words(declared):
    """C++ has no call that names no tags, and compiles no function that returns a number
    where an ``RVec`` is wanted, so ROOT has no words for either."""
    with pytest.raises(ValueError, match="needs the tags of its variations"):
        _frame().Vary("x", "ROOT::RVecI{-1, 2}")
    scalar = _frame().Vary("x", declared.vary_scalar, ["x"], 2)
    with pytest.raises(TypeError, match="must return an RVec holding a value for each tag"):
        VariationsFor(scalar.Sum("x"))["x:0"]


def test_a_varied_column_is_not_redefined():
    varied = _frame().Vary("x", "ROOT::RVecI{x - 1, x + 1}", 2)
    with pytest.raises(RuntimeError) as told:
        varied.Redefine("x", "25")
    assert str(told.value) == (
        'RDataFrame::Redefine: cannot redefine column "x". The column depends on one or more '
        "systematic variations and re-defining varied columns is not supported."
    )
    assert varied.Redefine("y", "25").Sum("y").GetValue() == 250
    with pytest.raises(RuntimeError) as told:  # as ROOT refuses a column that is not there
        varied.Redefine("nowhere", "25")
    assert str(told.value) == (
        'RDataFrame::Redefine: cannot redefine or vary column "nowhere". No column with that '
        "name was found in the dataset. Use Define to create a new column."
    )
    with pytest.raises(TypeError):
        varied.Redefine()


class _Filled:
    """An object for ``Fill`` that cannot be emptied, so cannot be copied for a variation."""

    def __init__(self):
        self.seen = 0

    def Fill(self, value):
        self.seen += 1


def test_a_result_that_cannot_be_made_again_is_refused_in_roots_words():
    varied = _frame().Vary("x", "ROOT::RVecI{x - 1, x + 1}", 2)
    with pytest.raises(RuntimeError) as told:
        VariationsFor(varied.Display(["x"]))
    assert str(told.value) == (
        "The MakeNew method is not implemented for this action helper (Display). "
        "Cannot Vary its result."
    )
    with pytest.raises(RuntimeError) as told:
        VariationsFor(varied.Fill(_Filled(), ["x"]))
    assert str(told.value) == (
        "A systematic variation was requested for a custom Fill action, but the type of the "
        "object to be filled does not implement a Reset method, so we cannot safely "
        "re-initialize variations of the result. Aborting."
    )
    # Nothing varies ``y``, so nothing has to be made again for it.
    assert list(VariationsFor(varied.Display(["y"])).GetKeys()) == ["nominal"]


def test_a_macros_per_sample_function_is_given_the_slot_and_the_sample(declared):
    """ROOT's ``VaryDefinePerSampleDownstreamVariedAction``, whose weight is a per-sample
    value times a varied column."""
    frame = ROOT.RDataFrame(4).Define("scale", "2.").DefinePerSample("xs", declared.vary_sample)
    varied = frame.Vary("scale", "ROOT::RVecD{scale * 1.5, scale * 0.5}", ["up", "down"])
    sums = VariationsFor(varied.Define("weight", "scale * xs").Sum("weight"))
    assert (sums["nominal"], sums["scale:up"], sums["scale:down"]) == (4.0, 6.0, 2.0)
    plain = ROOT.RDataFrame(4).DefinePerSample("one", lambda sample: 1.0)
    assert plain.Sum("one").GetValue() == 4.0
    with pytest.raises(TypeError):
        ROOT.RDataFrame(4).DefinePerSample("alone")
