"""Physical nodes and parallel worlds one call at a time: what is said, kept and refused.

The messages are those ROOT 6.40.04 wrote on standard error for the same calls; where rays
go once volumes are aligned is compared with ROOT in ``test_pyroot_geom_navigation.py``.
"""

from __future__ import annotations

from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from geomsupport import geometry_session  # noqa: F401
from pyrootsupport import expect
from xrdroot.errors import UnsupportedFeatureError

CHIP = "/TOP_1/shelf_1/chip_1"


def shelves(closed: bool = True) -> Any:
    """Two like shelves above each other in a hall, each with two chips side by side."""
    geom = ROOT.TGeoManager("g", "g")
    medium = ROOT.TGeoMedium("air", 1, ROOT.TGeoMaterial("air", 0, 0, 0))
    top = geom.MakeBox("TOP", medium, 50, 50, 50)
    shelf = geom.MakeBox("shelf", medium, 20, 20, 10)
    chip = geom.MakeBox("chip", medium, 5, 5, 1)
    geom.SetTopVolume(top)
    for number, side in ((1, -10), (2, 10)):
        shelf.AddNode(chip, number, ROOT.TGeoTranslation(side, 0, 0))
        top.AddNode(shelf, number, ROOT.TGeoTranslation(0, 0, 2 * side))
    if closed:
        geom.CloseGeometry()
    return geom


def errors(capsys: Any) -> list[str]:
    """The lines of standard error that are not only information."""
    return [line for line in capsys.readouterr().err.splitlines() if not line.startswith("Info")]


def with_world(geom: Any) -> Any:
    """A parallel world in use, of one chip that has been moved."""
    geom.MakePhysicalNode(CHIP).Align(ROOT.TGeoTranslation(-10, 0, 15))
    world = geom.CreateParallelWorld("chips")
    world.AddNode(CHIP)
    geom.SetUseParallelWorldNav(True)
    return world


def test_one_chip_is_moved_and_not_its_like_on_the_other_shelf() -> None:
    geom = shelves()
    node = geom.MakePhysicalNode(CHIP)
    assert node.Align(ROOT.TGeoTranslation(0, 0, 5))
    assert (geom.FindNode(0, 0, -15).GetName(), geom.GetPath()) == ("chip_1", CHIP)
    assert geom.FindNode(-10, 0, -20).GetName() == "shelf_1"
    assert geom.FindNode(-10, 0, 20).GetName() == "chip_1"
    expect((node.IsAligned(), True), (node.GetOriginalMatrix().GetTranslation().tolist(),
           [-10, 0, 0]), (node.GetMatrix().GetTranslation().tolist(), [0, 0, -15]))  # fmt: skip


def test_a_node_may_be_given_another_shape_where_it_is() -> None:
    geom = shelves()
    node = geom.MakePhysicalNode(CHIP)
    assert node.Align(None, ROOT.TGeoBBox(1, 1, 1))
    assert node.GetShape().GetDX() == 1
    assert geom.FindNode(-13, 0, -20).GetName() == "shelf_1"
    assert geom.FindNode(-13, 0, 20).GetName() == "chip_1"


def test_the_nodes_along_a_path_are_given_by_their_level() -> None:
    geom = shelves()
    node = geom.MakePhysicalNode(CHIP)
    expect((node.GetLevel(), 2), (node.GetNode(0).GetName(), "TOP_1"),
           (node.GetNode(3), None), (node.GetVolume(3), None), (node.GetShape(3), None),
           (node.GetMatrix(3), None), (node.GetMother().GetName(), "shelf_1"),
           (node.GetMother(3), None), (node.GetVolume(1).GetName(), "shelf"))  # fmt: skip
    geom.CdTop()
    node.cd()
    assert geom.GetPath() == CHIP
    shelves()
    node.cd()  # of another geometry than this one
    assert ROOT.gGeoManager.GetPath() == "/TOP_1"


def test_what_cannot_be_aligned_is_told_as_root_tells_it(capsys: Any) -> None:
    geom = shelves()
    assert geom.MakePhysicalNode("/TOP_1/none_1") is None
    node = geom.MakePhysicalNode(CHIP)
    assert not node.Align()
    assert not node.Align(ROOT.gGeoIdentity)
    geom.LockGeometry()
    assert (geom.IsLocked(), node.Align(ROOT.TGeoTranslation(1, 1, 1))) == (True, False)
    geom.UnlockGeometry()
    assert errors(capsys) == [
        "Error in <TGeoManager::MakePhysicalNode>: path: /TOP_1/none_1 not valid",
        "Error in <TGeoPhysicalNode::Align>: Cannot align using gGeoIdentity. Use some default "
        "matrix constructor to represent identities.",
        "Error in <TGeoPhysicalNode::Align>: Not performed. Geometry in LOCKED mode !",
    ]


def test_a_node_taken_out_of_its_mother_cannot_be_aligned(capsys: Any) -> None:
    geom = shelves()
    node = geom.MakePhysicalNode(CHIP)
    shelf = geom.GetVolume("shelf")
    shelf.RemoveNode(shelf.GetNode(0))
    assert not node.Align(ROOT.TGeoTranslation(1, 1, 1))
    assert errors(capsys) == [
        f"Error in <TGeoNavigator::cd>: Path {CHIP} not valid",
        "Error in <TGeoPhysicalNode::SetPath>: wrong path -> maybe RestoreMasterVolume",
        f"Error in <TGeoPhysicalNode::Align>: {CHIP} cannot align node chip_1",
    ]
    assert geom.FindNode(-10, 0, -20).GetName() == "shelf_1"


def test_a_physical_node_of_no_place_says_so(capsys: Any) -> None:
    shelves()
    nowhere = ROOT.TGeoPhysicalNode("")
    ROOT.TGeoPhysicalNode("/TOP_1/none_1")
    assert errors(capsys) == [
        "Error in <TGeoPhysicalNode::ctor>: path not valid",
        "Error in <TGeoNavigator::cd>: Path /TOP_1/none_1 not valid",
        "Error in <TGeoPhysicalNode::SetPath>: wrong path -> maybe RestoreMasterVolume",
    ]
    assert (nowhere.GetNode(), nowhere.GetLevel()) == (None, 0)


@pytest.mark.parametrize(
    ("path", "more", "said"),
    [(CHIP, (None, True), "asked to check for overlaps"),
     ("/TOP_1", (), "cannot move /TOP_1, which has no mother")],
)  # fmt: skip
def test_an_alignment_to_be_checked_or_of_the_top_is_refused(path: str, more: Any,
                                                            said: str) -> None:  # fmt: skip
    node = shelves().MakePhysicalNode(path)
    with pytest.raises(UnsupportedFeatureError, match=said):
        node.Align(ROOT.TGeoTranslation(1, 1, 1), *more)


def test_the_geometry_is_locked_once_its_physical_nodes_are_refreshed() -> None:
    geom = shelves()
    geom.MakePhysicalNode(CHIP)
    geom.RefreshPhysicalNodes(False)
    assert not geom.IsLocked()
    geom.RefreshPhysicalNodes()
    assert geom.IsLocked()
    geom.ClearPhysicalNodes()
    assert geom.GetListOfPhysicalNodes().GetEntries() == 0


def test_a_matrix_changed_after_the_geometry_was_searched_moves_what_it_places() -> None:
    """But not before the navigator, if it is in what is moved, has gone out of it."""
    geom = shelves(closed=False)
    moved = ROOT.TGeoTranslation("moved", 0, 0, 0)
    moved.RegisterYourself()
    medium = geom.GetVolume("chip").GetMedium()
    geom.GetTopVolume().AddNode(geom.MakeBox("extra", medium, 2, 2, 2), 1, moved)
    assert geom.FindNode(0, 0, 0).GetName() == "extra_1"
    moved.SetDx(30)
    assert geom.FindNode(0, 0, 0).GetName() == "extra_1"
    assert geom.FindNode(30, 0, 0).GetName() == "TOP_1"
    assert geom.FindNode(0, 0, 0).GetName() == "TOP_1"
    assert geom.FindNode(30, 0, 0).GetName() == "extra_1"


def test_a_parallel_world_that_cannot_be_used_is_told_as_root_tells_it(capsys: Any) -> None:
    geom = shelves(closed=False)
    geom.SetUseParallelWorldNav(True)
    world = geom.CreateParallelWorld("chips")
    geom.SetUseParallelWorldNav(True)
    geom.CloseGeometry()
    world.AddNode("/TOP_1/none_1")
    geom.SetUseParallelWorldNav(True)
    assert errors(capsys) == [
        "Error in <TGeoManager::SetUseParallelWorldNav>: No parallel world geometry defined. Use "
        "CreateParallelWorld.",
        "Error in <TGeoManager::SetUseParallelWorldNav>: The geometry must be closed first",
        "Error in <TGeoParallelWorld::AddNode>: Path /TOP_1/none_1 not valid.",
        "Cannot add to parallel world!",
        "Error in <TGeoParallelWorld::CloseGeometry>: List of paths is empty",
    ]
    assert not geom.IsParallelWorldNav()


def test_a_chip_moved_out_of_its_shelf_is_found_by_the_parallel_world() -> None:
    geom = shelves()
    world = with_world(geom)
    expect((geom.GetParallelWorld(), world), (world.GetGeometry(), geom),
           (geom.IsParallelWorldNav(), True), (world.CloseGeometry(), True),
           (geom.FindNode(-10, 0, -5).GetName(), "chip_1"),
           (world.FindNode([-10, 0, -5]).GetName(), CHIP),
           (world.FindNode([0, 0, 0]), None))  # fmt: skip
    geom.SetUseParallelWorldNav(False)
    assert geom.FindNode(-10, 0, -5).GetName() == "chip_1"  # where the navigator still is
    geom.CdTop()
    assert geom.FindNode(-10, 0, -5).GetName() == "TOP_1"


def test_volumes_are_declared_to_be_reached_into_by_name_or_one_by_one(capsys: Any) -> None:
    geom = shelves()
    world = geom.CreateParallelWorld("chips")
    assert world.PrintDetectedOverlaps() == 0
    world.AddOverlap(geom.GetVolume("TOP"), False)
    assert not world.IsUsingOverlaps()
    world.AddOverlap("shelf")
    assert (world.IsUsingOverlaps(), world.PrintDetectedOverlaps()) == (True, 2)
    world.ResetOverlaps()
    assert world.PrintDetectedOverlaps() == 0
    assert capsys.readouterr().out.count("volume: shelf at index: 2") == 1


def test_a_world_closed_too_soon_or_added_to_too_late_ends_the_program() -> None:
    geom = shelves(closed=False)
    world = geom.CreateParallelWorld("chips")
    for call in (world.CloseGeometry, lambda: world.FindNode([0, 0, 0])):
        with pytest.raises(SystemExit):
            call()
    geom.CloseGeometry()
    with_world(geom)
    with pytest.raises(SystemExit):
        geom.GetParallelWorld().AddNode(CHIP)


def test_aligning_after_the_world_was_closed_wants_it_refreshed_first() -> None:
    geom = shelves()
    world = with_world(geom)
    geom.MakePhysicalNode("/TOP_1/shelf_2").Align(ROOT.TGeoTranslation(0, 0, 30))
    for call in (lambda: geom.FindNode(0, 0, 0), lambda: world.FindNode([0, 0, 0])):
        with pytest.raises(UnsupportedFeatureError, match="call TGeoManager::RefreshPhysicalNod"):
            call()
    geom.RefreshPhysicalNodes()
    assert geom.FindNode(-10, 0, -5).GetName() == "chip_1"


def test_a_parallel_world_is_not_gone_about_with_from_another_top_volume() -> None:
    geom = shelves()
    with_world(geom)
    geom.SetTopVolume(geom.GetVolume("shelf"))
    with pytest.raises(UnsupportedFeatureError, match="nodes of another top volume than shelf"):
        geom.FindNode(0, 0, 0)


def test_a_parallel_world_is_searched_by_slices_alone() -> None:
    world = shelves().CreateParallelWorld("chips")
    modes = world.AccelerationMode
    world.SetAccelerationMode(modes.kVoxelFinder)
    assert world.GetAccelerationMode() == modes.kVoxelFinder
    with pytest.raises(UnsupportedFeatureError, match="keep kVoxelFinder"):
        world.SetAccelerationMode(modes.kBVH)


def test_a_geometry_with_physical_nodes_is_not_written_without_them() -> None:
    geom = shelves()
    geom.MakePhysicalNode(CHIP)
    with pytest.raises(UnsupportedFeatureError, match="which would leave them out"):
        geom.Export("aligned.root")
