"""A geometry made in memory, written to a ROOT file, and made again from one.

``geowritten.C`` makes one of everything a geometry may hold - every solid, each kind of matrix,
isotopes, a mixture by atoms and one by numbers, an assembly, overlapping nodes, optical
surfaces and what they refer to - and ROOT 6.40.04 wrote it to ``geowritten-6.40.root``. The same
macro run here has to write a file that says the same, member by member.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from geomsupport import DATA, geometry_session  # noqa: F401
from xrdroot.cint import run
from xrdroot.cli.diff import Tolerance, compare
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.geom import shaperead, shapewrite

#: What ROOT wrote, and the macro it was asked to with.
WRITTEN, MACRO = DATA / "geowritten-6.40.root", DATA / "geowritten.C"

#: What is worked out of sines and square roots is rounded by each machine's own library.
CLOSE = Tolerance(1e-9, 1e-9, "ROOT", "xrdroot")


def _differences(target: Path) -> list[str]:
    with xrdroot.open_root(str(WRITTEN)) as roots, xrdroot.open_root(str(target)) as ours:
        return [str(one) for one in compare(roots, ours, CLOSE)]


def _read(path: Any = WRITTEN) -> Any:
    ROOT.TGeoManager.SetVerboseLevel(0)
    return ROOT.TGeoManager.Import(str(path))


def test_one_of_everything_is_written_as_root_writes_it(tmp_path: Path) -> None:
    run(MACRO, (str(tmp_path / "made.root"),))
    assert _differences(tmp_path / "made.root") == []


def test_what_is_read_from_a_file_is_all_there_to_be_written_again(tmp_path: Path) -> None:
    """Made anew from what was read, and not copied: only the two matrices that finding the way
    about it registered, as ROOT's does on reading one, are more than there were."""
    geometry = _read()
    geometry._recorded = None
    extra = geometry.GetListOfMatrices()
    assert [extra.RemoveAt(extra.GetEntries() - 1).GetName() for _ in "12"] == ["", "Identity"]
    geometry.Export(str(tmp_path / "again.root"))
    assert _differences(tmp_path / "again.root") == []


def _world(shape: Any = None) -> tuple[Any, Any]:
    """A geometry of one volume, with a tube in it - or a ``shape`` - and its top volume."""
    ROOT.TGeoManager.SetVerboseLevel(0)
    manager = ROOT.TGeoManager("world", "small")
    medium = ROOT.TGeoMedium("m", 1, ROOT.TGeoMaterial("m", 1, 1, 1))
    top = manager.MakeBox("TOP", medium, 10, 10, 10)
    manager.SetTopVolume(top)
    top.AddNode(ROOT.TGeoVolume("IN", shape or ROOT.TGeoTube(1, 2, 3), medium), 1)
    return manager, top


def test_nothing_is_written_of_what_a_file_would_not_give_back(tmp_path: Path) -> None:
    """Each is refused by its name, before there is a file."""
    target = str(tmp_path / "none.root")
    manager, top = _world(shaperead.TGeoImportedShape("half", "TGeoHalfSpace", {}))
    with pytest.raises(UnsupportedFeatureError, match=r"holds a TGeo\w+, 'half'.*as GDML"):
        manager.Export(target)
    manager, top = _world(ROOT.TGeoCompositeShape("alone", "A"))
    with pytest.raises(UnsupportedFeatureError, match=r"'alone' joins no two shapes"):
        manager.Export(target)
    manager, top = _world()
    top.SetFinder(ROOT.TGeoPatternX(top, 2))
    with pytest.raises(UnsupportedFeatureError, match=r"'TOP' is divided by a TGeoPatternX"):
        manager.Export(target)
    assert not (tmp_path / "none.root").exists()


def test_a_geometry_not_closed_is_written_with_no_slices_or_count_of_nodes(tmp_path: Path) -> None:
    manager, _ = _world()
    manager.Export(str(tmp_path / "open.root"), "", "")
    with xrdroot.open_root(str(tmp_path / "open.root")) as held:
        members = held["world"]
    assert members["fNNodes"] == 0 and not members["fStreamVoxels"]
    assert members["fMasterVolume"]["fVoxels"] is None


def test_the_number_of_a_shape_is_the_room_there_was_for_it() -> None:
    """The list is twice the size each time it fills, and a shape has the size it found."""
    assert [shapewrite.shape_id(at) for at in (0, 255, 256, 257, 513)] == [
        256, 256, 256, 512, 1024]


def test_a_facet_looks_away_from_its_first_two_sides_that_turn() -> None:
    """Corners in a line say nothing of it, and one of nothing else looks nowhere."""
    bent = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0], [2, 2, 0]], dtype=float)
    assert shapewrite._facing(bent).tolist() == [0, 0, 1]
    assert shapewrite._facing(bent[:3]).tolist() == [0, 0, 0]


def test_only_the_first_top_volume_is_the_geometrys_own() -> None:
    manager, top = _world()
    inner = manager.GetVolume("IN")
    manager.SetTopVolume(inner)
    manager.SetTopVolume(inner)
    assert (manager.GetTopVolume(), manager.GetMasterVolume()) == (inner, top)
    assert (top.GetTitle(), inner.GetTitle()) == ("", "Top volume")


def test_a_geometry_of_one_volume_keeps_the_count_its_top_was_set_with() -> None:
    manager = ROOT.TGeoManager("one", "volume")
    top = manager.MakeBox("TOP", None, 1, 1, 1)
    manager.SetTopVolume(top)
    manager.CloseGeometry()
    top.SetTransparency(50)  # of no medium, which is what keeps it
    assert (top.GetRefCount(), top.GetTransparency()) == (1, 0)


def test_a_copy_of_a_matrix_is_called_what_it_is_called_but_listed_nowhere() -> None:
    stretched = ROOT.TGeoScale("stretched", 1, 2, 3)
    stretched.RegisterYourself()
    again = ROOT.TGeoScale(stretched)
    assert (again.GetName(), again.IsRegistered()) == ("stretched", False)
    assert again.parts()[1].tolist() == [1, 2, 3]


def test_facets_are_taken_for_closed_only_when_they_are_looked_at() -> None:
    facets = ROOT.TGeoTessellated("flat", 1)
    facets.AddFacet((0, 0, 0), (1, 0, 0), (0, 1, 0))
    facets.CloseShape(False)
    assert not facets.IsClosedBody()


def test_a_vertex_is_three_numbers_that_add_and_stretch() -> None:
    vertex = ROOT.Geom.Vertex_t
    one, other = vertex(1, 2, 3), vertex(2)
    other[2] = 4
    assert (other.x(), other.y(), other.z(), other[2]) == (2, 2, 4, 4)
    assert one + other == vertex(3, 4, 7) and one - other == vertex(-1, 0, -1)
    assert one * 2 == 2 * one == vertex(2, 4, 6) and one / 2 == vertex(0.5, 1, 1.5)
    assert -one == vertex(-1, -2, -3) and one != (1, 2, 3)
    assert vertex.Dot(one, other) == 18 and vertex.Cross(one, other) == vertex(2, 2, -2)
    assert (vertex(one) == one, vertex().Mag2(), vertex(3, 0, 4).Mag()) == (True, 0, 5)
    assert len({one, vertex(1, 2, 3), vertex()}) == 2
    other.Set(0, 3, 4)
    other.Normalize()
    assert other.fVec == pytest.approx([0, 0.6, 0.8])


def test_what_cannot_be_sliced_is_written_as_root_writes_it(tmp_path: Path) -> None:
    """Two daughters that each fill their mother have no slices; a flat mother has empty ones."""
    manager, top = _world()
    inner, medium = manager.GetVolume("IN"), manager.GetMedium("m")
    for name, depth in (("FULL", 3), ("FLAT", 0)):
        made = manager.MakeBox(name, medium, 2, 2, depth)
        for number in (1, 2):
            made.AddNode(inner, number)
        top.AddNode(made, 1)
    manager.CloseGeometry()
    manager.Export(str(tmp_path / "same.root"))
    with xrdroot.open_root(str(tmp_path / "same.root")) as held:
        volumes = {one["TNamed"]["fName"]: one for one in held["world"]["fVolumes"]}
    sliced = {name: bool(one["TNamed"]["fBits"] & (1 << 20)) for name, one in volumes.items()}
    assert sliced == {"TOP": True, "IN": False, "FULL": True, "FLAT": True}
    assert volumes["FULL"]["fVoxels"] is None
    flat = volumes["FLAT"]["fVoxels"]
    assert (flat["fNboxes"], flat["fIbx"], list(flat["fPriority"])) == (12, 0, [0, 0, 0])


def test_a_matrix_for_the_whole_of_an_expression_is_said_to_place_nothing(
    capfd: pytest.CaptureFixture[str],
) -> None:
    for name in "AB":
        ROOT.TGeoBBox(name, 1, 1, 1)
    ROOT.TGeoTranslation("t", 5, 0, 0).RegisterYourself()
    shape = ROOT.TGeoCompositeShape("x", "A+(B+A):t")
    assert shape.GetDX() == 1 and shape.GetTitle() == "A+(B+A):t"
    assert ("Warning in <TGeoCompositeShape::MakeNode>: no geometrical transformation allowed at "
            "this level") in capfd.readouterr().err
