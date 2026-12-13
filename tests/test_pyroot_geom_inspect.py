"""What a ``TGeo`` solid says of itself, and one left a size by its mother, beside ROOT 6.40.04.

``data/geominspect.C`` asks ``InspectShape`` of every solid there is, and ``data/runtimeshapes.C``
closes a geometry of solids with sizes below zero; the ``.txt`` and ``.err`` are ROOT's answers.
"""

from __future__ import annotations

from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from geomsupport import DATA, geometry_session  # noqa: F401 - a fixture every test here uses
from pyrootsupport import expect
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycint import run


def test_every_solid_describes_itself_as_root_does(capsys: Any) -> None:
    run(DATA / "geominspect.C")
    assert capsys.readouterr().out == (DATA / "geominspect.txt").read_text()


def test_solids_left_a_size_take_their_mothers_where_root_finds_one(capsys: Any) -> None:
    run(DATA / "runtimeshapes.C")
    printed = capsys.readouterr()
    assert printed.out == (DATA / "runtimeshapes.txt").read_text()
    assert printed.err == (DATA / "runtimeshapes.err").read_text()


def test_an_assembly_says_how_many_daughters_it_has_and_a_faceted_solid_its_box(
    capsys: Any,
) -> None:
    assembly = ROOT.TGeoVolumeAssembly("pair")
    assembly.InspectShape()
    faceted = ROOT.TGeoTessellated("tess", 1)
    faceted.AddFacet((0, 0, 0), (2, 0, 0), (0, 2, 2))
    faceted.InspectShape()
    said = capsys.readouterr().out
    assert "    Volume assembly pair with 0 nodes\n Bounding box:\n" in said
    assert said.splitlines()[-5:] == [
        "*** Shape tess: TGeoBBox ***", "    dX =     1.00000", "    dY =     1.00000",
        "    dZ =     1.00000", "    origin: x=    1.00000 y=    1.00000 z=    1.00000",
    ]  # fmt: skip


def test_a_solid_with_all_its_sizes_needs_none_of_its_mothers() -> None:
    assert ROOT.TGeoBBox(1, 2, 3).GetMakeRuntimeShape(ROOT.TGeoBBox(4, 5, 6)) is None


def test_a_hyperboloid_takes_its_length_and_a_tube_nothing_from_a_box_it_has_no_bore_in() -> None:
    box = ROOT.TGeoBBox(4, 5, 6)
    hype = ROOT.TGeoHype("h", 1, 10, 3, 20, -1).GetMakeRuntimeShape(box)
    expect((hype.GetName(), "h"), (hype._values, [1.0, 10.0, 3.0, 20.0, 6.0]))
    assert ROOT.TGeoTube(-1, 2, 3).GetMakeRuntimeShape(box) is None
    cone = ROOT.TGeoCone(6, 1, 2, 3, 4)
    expect((ROOT.TGeoTube(-1, 2, -3).GetMakeRuntimeShape(cone)._values, [0.0, 2.0, 6.0]))
    assert ROOT.TGeoTube(1, -2, 3).GetMakeRuntimeShape(cone) is None


def test_an_elliptic_tube_is_given_its_mothers_other_axis_as_root_gives_it() -> None:
    mother = ROOT.TGeoEltu(3, 4, 5)
    fitted = ROOT.TGeoEltu(1, -2, -1).GetMakeRuntimeShape(mother)
    expect((fitted._values, [4.0, -2.0, 5.0]))
    expect((ROOT.TGeoEltu(1, -2, 1).GetMakeRuntimeShape(mother)._values, [4.0, -2.0, 1.0]))


def test_a_solid_whose_mother_is_of_a_kind_not_read_here_is_refused() -> None:
    with pytest.raises(UnsupportedFeatureError, match="negative size, to be taken from its mother"):
        ROOT.TGeoBBox(-1, 2, 3).GetMakeRuntimeShape(ROOT.TGeoTube(0, 4, 5))


def test_a_volume_of_another_shape_has_the_looks_and_the_daughters_of_the_first() -> None:
    first = ROOT.TGeoVolume("v", ROOT.TGeoBBox(1, 2, 3))
    expect((first.GetNodes(), None))
    first.SetLineColor(4)
    first.AddNodeOverlap(ROOT.TGeoVolume("in", ROOT.TGeoBBox(1, 1, 1)), 7)
    made = first.MakeCopyVolume(ROOT.TGeoBBox(4, 5, 6))
    node = made.GetNodes().At(0)
    expect((made.GetName(), "v"), (made.GetLineColor(), 4), (made.GetShape().GetDX(), 4.0),
           (node.GetName(), "in_7"), (node.IsOverlapping(), True),
           (node.GetMotherVolume() is made, True))  # fmt: skip
