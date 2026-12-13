"""Splines and functions of two and three variables, read from ROOT's files and written back.

``tests/data/splines-6.40.root`` and ``functions-6.40.root`` are what ROOT 6.40.04 wrote from
the ``*_donor.C`` beside each, so a record written here that has the same bytes is ROOT's own.
"""

from __future__ import annotations

import pathlib

import pytest
from pyrootfile import open_file

import xrdroot.pyroot as ROOT
from xrdroot.writer import ObjString, Record, create

DATA = pathlib.Path(__file__).parent / "data"
SPLINES = DATA / "splines-6.40.root"


def records(path: pathlib.Path) -> dict[str, bytes]:
    """What each key of a file holds, uncompressed, by the key's name."""
    with open_file(path) as root_file:
        return {name: root_file.raw(name) for name in root_file.keys()}


@pytest.fixture
def written(tmp_path):
    """The splines of ROOT's file, read and written again by xrdroot."""
    source = ROOT.TFile.Open(str(SPLINES))
    target = ROOT.TFile(str(tmp_path / "again.root"), "RECREATE")
    for name in ("cubic", "quintic", "even"):
        source.Get(name).Write(name)
    target.Close()
    return tmp_path / "again.root"


def test_a_spline_read_from_a_file_is_the_one_that_was_written():
    spline = ROOT.TFile.Open(str(SPLINES)).Get("cubic")
    assert (spline.ClassName(), spline.GetName(), spline.GetTitle()) == (
        "TSpline3", "Spline3", "cubic",
    )  # fmt: skip
    assert (spline.GetLineColor(), spline.GetFillColor(), spline.GetFillStyle()) == (2, 0, 1)
    assert (spline.GetNp(), spline.GetXmin(), spline.GetXmax()) == (4, 0.0, 4.0)
    assert [spline.Eval(x) for x in (0.0, 1.0, 2.5, 4.0)] == [1.0, 3.0, 2.0, 5.0]


def test_a_spline_is_written_as_root_writes_it_to_the_byte(written):
    theirs, ours = records(SPLINES), records(written)
    assert {name: ours[name] for name in theirs} == theirs


def test_a_spline_in_an_array_written_whole_is_the_record_root_writes_of_it(tmp_path):
    source, held = ROOT.TFile.Open(str(SPLINES)), ROOT.TObjArray()
    for name in ("cubic", "quintic"):
        held.Add(source.Get(name))
    target = ROOT.TFile(str(tmp_path / "held.root"), "RECREATE")
    held.Write("held", ROOT.TObject.kSingleKey)
    target.Close()
    theirs, whole = records(SPLINES), records(tmp_path / "held.root")["held"]
    places = [whole.index(b"TSpline3\0" + theirs["cubic"]),
              whole.index(b"TSpline5\0" + theirs["quintic"])]  # fmt: skip
    assert places == sorted(places)


def test_an_evenly_spread_spline_keeps_its_spacing_and_its_end_conditions(written):
    spline = ROOT.TFile.Open(str(written)).Get("even")
    assert spline.GetDelta() == 1.0
    assert (spline._spline.conditions, spline._spline.ends) == ((1, 1), (0.5, -1.0))


def test_a_function_of_two_or_three_variables_is_written_and_read_back(tmp_path):
    source = ROOT.TFile.Open(str(DATA / "functions-6.40.root"))
    target = ROOT.TFile(str(tmp_path / "again.root"), "RECREATE")
    for name in ("two", "three"):
        source.Get(name).Write()
    target.Close()
    again = ROOT.TFile.Open(str(tmp_path / "again.root"))
    two, three = again.Get("two"), again.Get("three")
    assert (two.ClassName(), three.ClassName()) == ("TF2", "TF3")
    assert two.Eval(1.5, 0.7) == pytest.approx(1 / 1.5 + 0.2 * 0.49, rel=1e-15)
    assert three.Eval(0.1, 0.2, 0.3) == pytest.approx(0.34, rel=1e-15)
    assert (two.GetYmin(), two.GetYmax(), three.GetZmax()) == (-1.0, 2.0, 3.0)


def test_a_list_of_strings_is_written_with_the_class_of_each(tmp_path):
    """A list read from a file gives its ``TObjString``s as strings, which go back as objects."""
    with create(str(tmp_path / "list.root")) as target:
        target.write("held", Record("TList", [ObjString("one"), ObjString("two")], name="held"))
    read = ROOT.TFile.Open(str(tmp_path / "list.root")).Get("held")
    assert [str(entry.GetString()) for entry in read] == ["one", "two"]
