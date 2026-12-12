"""A geometry read from a file is placed where ROOT places it, and looks as ROOT's does.

``mkplaced.C`` had ROOT place one box by each kind of matrix - a translation, a
rotation, both, a general matrix - divide a tube in phi and a slab in z, colour
and hide volumes and make a material transparent, then write the geometry and
where its own walk put every node in the world. These read the file back and
compare each node's world matrix with ROOT's, to the nine places ROOT printed.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from geomsupport import DATA, geometry_session  # noqa: F401
from xrdroot.buffer import Named
from xrdroot.pyroot.geom import managerread
from xrdroot.pyroot.geom.painting import walk

#: The geometry ROOT wrote, and where ROOT's ``TGeoIterator`` put each node.
PLACED, WHERE = DATA / "geom-placed-6.40.root", DATA / "geom-placed-6.40.txt"

#: ROOT printed its matrices to nine places.
PRINTED = 1e-8


def _imported() -> Any:
    ROOT.TGeoManager.SetVerboseLevel(0)
    return ROOT.TGeoManager.Import(str(PLACED))


def _roots_world() -> dict[str, tuple[int, Any, Any]]:
    found = {}
    for line in WHERE.read_text().splitlines():
        parts = line.split()
        numbers = np.array(parts[2:], dtype=float)
        found[parts[0]] = (int(parts[1]), numbers[:9].reshape(3, 3), numbers[9:])
    return found


def test_every_node_is_placed_in_the_world_where_root_places_it() -> None:
    top = _imported().GetTopVolume()
    roots = _roots_world()
    seen = []
    for node, matrix, _level, path in walk(top):
        name = "/".join(["TOP", *(each.GetName() for each in path)])
        number, rotation, translation = roots[name]
        seen.append(name)
        assert node.GetNumber() == number, name
        assert np.allclose(matrix.rotation, rotation, atol=PRINTED), name
        assert np.allclose(matrix.translation, translation, atol=PRINTED), name
    assert sorted(seen) == sorted(roots)


def test_a_volume_keeps_the_colours_line_and_visibility_the_file_gave_it() -> None:
    geometry = _imported()
    box, hidden = geometry.GetVolume("BOX"), geometry.GetVolume("HIDDEN")
    assert (box.GetLineColor(), box.GetLineStyle(), box.GetLineWidth()) == (ROOT.kRed, 2, 3)
    assert box.GetFillColor() == ROOT.kBlue
    assert box.IsVisible() and box.IsVisDaughters()
    assert not hidden.IsVisible()


def test_a_materials_transparency_is_read_from_the_fill_style_root_keeps_it_in() -> None:
    geometry = _imported()
    assert geometry.GetMaterial("Glass").GetTransparency() == 50
    assert geometry.GetVolume("SLAB").GetTransparency() == 50
    assert geometry.GetMaterial("Iron").GetTransparency() == 0


def test_a_divided_volume_keeps_the_pattern_it_is_divided_by() -> None:
    geometry = _imported()
    phi, z = geometry.GetVolume("TUBE").GetFinder(), geometry.GetVolume("SLAB").GetFinder()
    assert (phi.ClassName(), phi.GetNdiv(), phi.GetStart(), phi.GetStep()) == (
        "TGeoPatternCylPhi", 6, 0.0, 60.0)
    assert (z.ClassName(), z.GetNdiv(), z.GetStart(), z.GetStep()) == ("TGeoPatternZ", 4, -20.0,
                                                                       10.0)
    assert geometry.GetVolume("BOX").GetFinder() is None


def test_the_patterns_a_file_names_are_classes_so_root_has_nothing_to_warn_of(
    capsys: pytest.CaptureFixture[str],
) -> None:
    _imported()
    assert "no dictionary" not in capsys.readouterr().err
    assert issubclass(ROOT.TGeoPatternSphTheta, ROOT.TGeoPatternFinder)
    assert issubclass(ROOT.TGeoNodeOffset, ROOT.TGeoNode)
    assert issubclass(ROOT.TGeoVolumeMulti, ROOT.TGeoVolume)


def test_a_geometry_got_from_its_file_by_name_is_a_geometry() -> None:
    reading = ROOT.TFile.Open(str(PLACED))
    got = reading.Get("placed")
    assert isinstance(got, ROOT.TGeoManager)
    assert got.GetTopVolume().GetName() == "TOP"
    assert ROOT.gGeoManager.GetName() == "placed"  # made the current geometry
    reading.Close()


def test_importing_a_geometry_already_got_from_its_file_keeps_its_bytes_to_write() -> None:
    geometry = _imported()
    assert geometry._from_record
    assert geometry.GetVolume("TUBE").GetNdaughters() == 6


@pytest.mark.parametrize(("kind", "index", "expected"), [
    ("TGeoPatternX", 1, (15.0, 0.0, 0.0)),
    ("TGeoPatternY", 0, (0.0, 5.0, 0.0)),
    ("TGeoPatternZ", 2, (0.0, 0.0, 25.0)),
    ("TGeoPatternParaY", 0, (1.0, 5.0, 0.0)),
    ("TGeoPatternTrapZ", 0, (1.5, 2.5, 5.0)),
])  # fmt: skip
def test_a_slice_along_an_axis_is_moved_to_its_middle_and_slanted_with_its_shape(
    kind: str, index: int, expected: tuple[float, float, float]
) -> None:
    _imported()
    finder = Named({"TGeoPatternFinder": {"fStart": 0.0, "fStep": 10.0}, "fTxy": 0.2,
                    "fTxz": 0.3, "fTyz": 0.5}, kind)  # fmt: skip
    placed = managerread._division(finder, index)._xrd
    assert np.allclose(placed.translation, expected)
    assert np.allclose(placed.rotation, np.eye(3))


def test_a_slice_in_radius_or_polar_angle_stays_where_its_mother_is() -> None:
    _imported()
    for kind in ("TGeoPatternCylR", "TGeoPatternSphTheta", "TGeoPatternHoneycomb"):
        placed = managerread._division(Named({"fStart": 1.0, "fStep": 2.0}, kind), 3)._xrd
        assert np.allclose(placed.translation, 0.0) and np.allclose(placed.rotation, np.eye(3))


def test_a_slice_in_azimuth_is_turned_to_the_middle_of_its_range() -> None:
    _imported()
    finder = Named({"TGeoPatternFinder": {"fStart": 10.0, "fStep": 20.0}}, "TGeoPatternSphPhi")
    turned = managerread._division(finder, 1)._xrd.rotation  # 10 + 20 + 10 = 40 degrees
    angle = np.radians(40.0)
    assert np.allclose(turned[:2, :2], [[np.cos(angle), -np.sin(angle)],
                                        [np.sin(angle), np.cos(angle)]])  # fmt: skip


def test_a_node_with_neither_matrix_nor_pattern_sits_at_its_mothers_centre() -> None:
    found = managerread.Found()
    assert managerread._placement({"TGeoNode": {"fNumber": 4}}, found) is None
    assert managerread._placement("not a record", found) is None
    assert found(Named({}, "TGeoIdentity"), managerread._matrix) is None
    assert found("not a record", managerread._matrix) is None


def test_a_matrix_of_only_a_rotation_or_only_a_translation_is_made_of_it() -> None:
    _imported()
    found = managerread.Found()
    rotated = found(Named({"fRotationMatrix": [0, -1, 0, 1, 0, 0, 0, 0, 1]}, "TGeoRotation"),
                    managerread._matrix)._xrd  # fmt: skip
    assert np.allclose(rotated.rotation, [[0, -1, 0], [1, 0, 0], [0, 0, 1]])
    assert np.allclose(rotated.translation, 0.0)
    moved = found(Named({"fTranslation": [1.0, 2.0, 3.0]}, "TGeoTranslation"),
                  managerread._matrix)._xrd  # fmt: skip
    assert np.allclose(moved.translation, [1, 2, 3]) and np.allclose(moved.rotation, np.eye(3))


def test_a_nodes_copy_number_is_its_place_in_the_list_when_the_file_gives_none() -> None:
    assert managerread._copy_number({"TGeoNode": {"fNumber": 7}}, 2) == 7
    assert managerread._copy_number({"TGeoNode": "odd"}, 2) == 2
    assert managerread._copy_number("not a record", 3) == 3


def test_a_volume_of_no_looks_in_its_file_takes_roots_defaults() -> None:
    _imported()
    volume = ROOT.TGeoVolume("PLAIN", ROOT.TGeoBBox("plain", 1, 1, 1))
    volume.SetLineColor(5)
    managerread._dressed(volume, {})
    assert (volume.GetLineColor(), volume.GetFillColor()) == (1, 19)
    assert volume.IsVisible() and volume.IsVisDaughters()
    managerread._dressed(volume, {"TGeoAtt": {"fGeoAtt": managerread.VIS_THIS}})
    assert volume.IsVisible() and not volume.IsVisDaughters()


def test_the_depth_drawn_is_the_deepest_within_the_node_limit_once_depths_stop_adding() -> None:
    """``TGeoPainter::CountVisibleNodes``: 6 nodes at depth 1, 14 at 2, 14 at 3 and 4 - two
    depths adding nothing - so 4; and ROOT's own painter draws ALEPH 10 deep, 5,526 nodes."""
    from xrdroot.pyroot.geom.painting import placements, visible_depth

    geometry = _imported()
    top = geometry.GetTopVolume()
    assert geometry.GetMaxVisNodes() == 10000
    assert visible_depth(top) == 4 and len(placements(top)) == 14
    geometry.SetMaxVisNodes(10)  # 14 at depth 2 is too many
    assert visible_depth(top) == 1 and len(placements(top)) == 6
    assert placements(top, 0) == []  # ROOT's painter paints nothing at depth 0


def test_a_visible_level_set_turns_the_automatic_depth_off_and_zero_turns_it_on(
    capsys: pytest.CaptureFixture[str],
) -> None:
    from xrdroot.pyroot.geom.painting import visible_depth

    geometry = _imported()
    top = geometry.GetTopVolume()
    ROOT.TGeoManager.SetVerboseLevel(1)
    geometry.SetVisLevel(2)
    assert (geometry.GetMaxVisNodes(), visible_depth(top)) == (0, 2)
    geometry.SetVisLevel(0)  # back on: ROOT's default number of nodes
    said = capsys.readouterr().err
    assert "Automatic visible depth disabled" in said
    assert "Automatic visible depth for 10000 visible nodes" in said
    assert geometry.GetMaxVisNodes() == 10000
    top.Draw()  # drawn: the depth it was drawn to is the geometry's now
    geometry.SetMaxVisNodes(10)
    assert geometry.GetVisLevel() == 1
    geometry.SetVisOption(2)  # only the volume itself: the level set is the level
    assert visible_depth(top) == geometry.GetVisLevel()


def test_a_tree_deeper_than_roots_search_is_drawn_to_its_last_depth() -> None:
    """Every volume shown, each level adding one: the search runs its nineteen depths."""
    from xrdroot.pyroot.geom.painting import visible_depth

    ROOT.TGeoManager.SetVerboseLevel(0)
    geometry = ROOT.TGeoManager("deep", "a chain")
    medium = ROOT.TGeoMedium("m", 1, ROOT.TGeoMaterial("m", 1, 1, 1))
    mother = geometry.MakeBox("L0", medium, 100, 100, 100)
    geometry.SetTopVolume(mother)
    for level in range(1, 25):
        inner = geometry.MakeBox(f"L{level}", medium, 100 - 3 * level, 100, 100)
        mother.AddNode(inner, 1)
        mother = inner
    geometry.CloseGeometry()
    geometry.SetVisOption(0)  # every visible volume to the depth, not only the leaves
    assert visible_depth(geometry.GetTopVolume()) == 19
    geometry.SetMaxVisNodes(0)  # no automatic depth: no report of one
    assert geometry.GetMaxVisNodes() == 0
