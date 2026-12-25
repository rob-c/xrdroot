"""``CheckOverlaps``: where two placed shapes share space, and where a daughter leaves its mother.

Every figure here is ROOT 6.40.04's own, taken from a run of the same geometry: which of a pair
is reported, the distance recorded as ``ovlp``, the name and title it is given, and the order a
list of them comes back in. ROOT samples the surface it draws a shape with, so the check is as
exact as the tessellation is and no more.
"""

from __future__ import annotations

from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from geomsupport import geometry_session  # noqa: F401
from pyrootsupport import expect

#: The tolerance ROOT's own GDML test checks a geometry at.
FINE = 0.001


def _scene(*boxes: tuple[str, tuple[float, float, float], tuple[float, float, float]],
           half: float = 20.0) -> Any:  # fmt: skip
    """A closed geometry whose top box holds one box per ``(name, half lengths, where)``."""
    manager = ROOT.TGeoManager("top", "overlap test")
    medium = ROOT.TGeoMedium("Vacuum", 1, ROOT.TGeoMaterial("Vacuum", 0.0, 0.0, 0.0))
    top = manager.MakeBox("top", medium, half, half, half)
    for at, (name, lengths, where) in enumerate(boxes, 1):
        top.AddNode(manager.MakeBox(name, medium, *lengths), at, ROOT.TGeoTranslation(*where))
    manager.SetTopVolume(top)
    manager.CloseGeometry()
    return manager


def test_two_boxes_that_cross_share_half_a_centimetre() -> None:
    """ROOT answers one overlap here, at the depth the two are into one another: the thin box's
    half thickness through the wide one's mid-plane."""
    geometry = _scene(("flat", (10.0, 0.5, 0.5), (0.0, 0.0, 0.0)),
                      ("upright", (1.0, 10.0, 1.0), (0.0, 0.0, 0.0)))  # fmt: skip
    geometry.CheckOverlaps(FINE)
    found = list(geometry.GetListOfOverlaps())
    expect((len(found), 1))
    overlap = found[0]
    expect((overlap.GetName(), "ov00000"),
           (overlap.GetTitle(), "top/flat_1 overlapping top/upright_2"),
           (overlap.GetOverlap(), 0.5),
           (overlap.IsOverlap(), True), (overlap.IsExtrusion(), False),
           (overlap.GetFirstVolume().GetName(), "flat"),
           (overlap.GetSecondVolume().GetName(), "upright"))  # fmt: skip


def test_two_boxes_that_only_touch_are_not_reported() -> None:
    """Sampling the drawn surface answers nothing about two solids that meet at a face: every
    point of either is on the other's wall, and ROOT's own run of this answers no overlap."""
    geometry = _scene(("here", (2.0, 2.0, 2.0), (0.0, 0.0, 0.0)),
                      ("next", (2.0, 2.0, 2.0), (3.0, 0.0, 0.0)))  # fmt: skip
    geometry.CheckOverlaps(FINE)
    expect((geometry.GetListOfOverlaps().GetEntries(), 0))


def test_a_box_wholly_inside_another_extends_into_it_by_its_own_half_length() -> None:
    geometry = _scene(("outer", (2.0, 2.0, 2.0), (0.0, 0.0, 0.0)),
                      ("inner", (1.0, 1.0, 1.0), (0.0, 0.0, 0.0)))  # fmt: skip
    geometry.CheckOverlaps(FINE)
    found = list(geometry.GetListOfOverlaps())
    expect((len(found), 1), (found[0].GetOverlap(), 1.0))


def test_a_daughter_past_its_mothers_wall_is_reported_as_an_extrusion() -> None:
    """The daughter reaches a centimetre beyond the mother's wall, and ROOT measures the reach
    from the wall to the furthest point of the daughter that is out."""
    geometry = _scene(("reacher", (2.0, 2.0, 2.0), (9.0, 0.0, 0.0)), half=10.0)
    geometry.CheckOverlaps(FINE)
    found = list(geometry.GetListOfOverlaps())
    expect((len(found), 1))
    overlap = found[0]
    expect((overlap.GetTitle(), "top extruded by: top/reacher_1"),
           (overlap.GetOverlap(), 1.0),
           (overlap.IsExtrusion(), True), (overlap.IsOverlap(), False),
           (overlap.GetFirstVolume().GetName(), "top"),
           (overlap.GetSecondVolume().GetName(), "reacher"))  # fmt: skip


def test_the_worst_extrusion_is_named_first() -> None:
    """Two daughters out by different reaches: ROOT sorts the list by ``TGeoOverlap::Compare``,
    so the one that reaches farthest is ``ov00000`` and the names follow the order found."""
    geometry = _scene(("closer", (2.0, 2.0, 2.0), (9.0, 0.0, 0.0)),
                      ("farther", (2.0, 2.0, 2.0), (-10.5, 0.0, 0.0)), half=10.0)  # fmt: skip
    geometry.CheckOverlaps(FINE)
    expect(([(one.GetName(), one.GetTitle(), one.GetOverlap())
             for one in geometry.GetListOfOverlaps()],
            [("ov00000", "top extruded by: top/farther_2", 2.5),
             ("ov00001", "top extruded by: top/closer_1", 1.0)]))  # fmt: skip


def test_a_daughter_of_a_composite_mother_is_not_sampled() -> None:
    """ROOT sizes the buffer it samples a shape into from ``GetMeshNumbers``, which a composite
    answers with none, so a candidate with a composite on either side is dropped unasked - the
    daughter here is out of the composite's box and still not reported. The same daughter under a
    plain box mother is, which is what says the composite is why."""
    medium = ROOT.TGeoMedium("Vacuum", 1, ROOT.TGeoMaterial("Vacuum", 0.0, 0.0, 0.0))
    piece = ROOT.TGeoBBox("piece", 10.0, 10.0, 10.0)
    made = ROOT.TGeoCompositeShape("made", ROOT.TGeoUnion(piece, piece))
    manager = ROOT.TGeoManager("top", "composite mother")
    mother = ROOT.TGeoVolume("top", made, medium)
    mother.AddNode(ROOT.TGeoVolume("reacher", ROOT.TGeoBBox("reacher", 2.0, 2.0, 2.0), medium),
                   1, ROOT.TGeoTranslation(9.0, 0.0, 0.0))  # fmt: skip
    manager.SetTopVolume(mother)
    manager.CloseGeometry()
    manager.CheckOverlaps(FINE)
    expect((manager.GetListOfOverlaps().GetEntries(), 0))

    plain = _scene(("reacher", (2.0, 2.0, 2.0), (9.0, 0.0, 0.0)), half=10.0)
    plain.CheckOverlaps(FINE)
    expect((plain.GetListOfOverlaps().GetEntries(), 1))


def test_the_number_of_points_a_shape_is_sampled_at_is_the_checkers_own() -> None:
    """With every point but the tessellation's own vertices dropped, the thin box crossing the
    wide one is not seen: its corners are all outside the other, and only the points ROOT spreads
    along the edges are within. The count is what makes the difference, so it is the check's."""
    geometry = _scene(("flat", (10.0, 0.5, 0.5), (0.0, 0.0, 0.0)),
                      ("upright", (1.0, 10.0, 1.0), (0.0, 0.0, 0.0)))  # fmt: skip
    checker = geometry.GetGeomChecker()
    expect((checker.GetNmeshPoints(), 1000))
    checker.SetNmeshPoints(0)
    geometry.CheckOverlaps(FINE)
    expect((geometry.GetListOfOverlaps().GetEntries(), 0))
    checker.SetNmeshPoints(1000)
    geometry.CheckOverlaps(FINE)
    expect((geometry.GetListOfOverlaps().GetEntries(), 1))


def test_a_check_clears_what_the_last_one_found() -> None:
    """ROOT throws the list away rather than emptying it, so a caller holding the old one keeps
    the old answers and the geometry answers a list of its own."""
    geometry = _scene(("reacher", (2.0, 2.0, 2.0), (9.0, 0.0, 0.0)), half=10.0)
    held = geometry.GetListOfOverlaps()
    geometry.CheckOverlaps(FINE)
    expect((held.GetEntries(), 0), (geometry.GetListOfOverlaps().GetEntries(), 1))
    geometry.CheckOverlaps(FINE)
    expect((held.GetEntries(), 0), (geometry.GetListOfOverlaps().GetEntries(), 1))
    assert geometry.GetListOfOverlaps() is not held


def test_a_node_checks_the_volume_it_is_placed_in() -> None:
    """A caller asks a node, as ROOT's own test does, and the geometry keeps the answer."""
    geometry = _scene(("flat", (10.0, 0.5, 0.5), (0.0, 0.0, 0.0)),
                      ("upright", (1.0, 10.0, 1.0), (0.0, 0.0, 0.0)))  # fmt: skip
    geometry.GetTopNode().CheckOverlaps(FINE)
    expect((geometry.GetListOfOverlaps().GetEntries(), 1))
    expect((geometry.IsCheckingOverlaps(), False))


def test_a_check_says_what_it_is_doing_while_it_does_it(
    capsys: pytest.CaptureFixture[str],
) -> None:
    geometry = _scene(("reacher", (2.0, 2.0, 2.0), (9.0, 0.0, 0.0)), half=10.0)
    capsys.readouterr()
    geometry.CheckOverlaps(FINE)
    said = capsys.readouterr().err
    assert (
        "Info in <TGeoNode::CheckOverlaps>: Checking overlaps for top and daughters within" in said
    )
    assert "--- found 1 candidates in " in said
    assert "Number of illegal overlaps/extrusions : 1 found in " in said


def test_the_deprecated_s_option_only_says_that_it_is(capsys: pytest.CaptureFixture[str]) -> None:
    """ROOT keeps ``CheckOverlaps(ovlp, "s")`` from checking anything and tells the caller which
    method to use instead."""
    geometry = _scene(("reacher", (2.0, 2.0, 2.0), (9.0, 0.0, 0.0)), half=10.0)
    capsys.readouterr()
    geometry.CheckOverlaps(FINE, "s")
    said = capsys.readouterr().err
    assert "Option 's' deprecated. Use CheckOverlapsBySampling() instead." in said
    expect((geometry.GetListOfOverlaps().GetEntries(), 0))


def test_printing_the_overlaps_writes_roofs_own_line(capsys: pytest.CaptureFixture[str]) -> None:
    geometry = _scene(("reacher", (2.0, 2.0, 2.0), (9.0, 0.0, 0.0)), half=10.0)
    geometry.CheckOverlaps(FINE)
    capsys.readouterr()
    geometry.PrintOverlaps()
    expect((capsys.readouterr().out, " = Overlap ov00000: top extruded by: top/reacher_1 ovlp=1\n"))


def test_a_geometry_with_no_top_volume_refuses_to_check(capsys: pytest.CaptureFixture[str]) -> None:
    manager = ROOT.TGeoManager("empty", "nothing in it")
    capsys.readouterr()
    manager.CheckOverlaps(FINE)
    assert "Error in <TGeoManager::CheckOverlaps>: Top node not set" in capsys.readouterr().err
    expect((manager.GetListOfOverlaps().GetEntries(), 0))


def test_the_checker_is_made_when_first_asked_for() -> None:
    manager = _scene(("reacher", (2.0, 2.0, 2.0), (9.0, 0.0, 0.0)), half=10.0)
    first = manager.GetGeomChecker()
    assert manager.GetGeomChecker() is first


def test_an_overlap_record_can_be_told_what_it_is_of() -> None:
    """Every accessor ROOT's header declares, and the flag pair it keeps in two bits."""
    first = ROOT.TGeoVolume("one", ROOT.TGeoBBox("one", 1.0, 1.0, 1.0))
    second = ROOT.TGeoVolume("two", ROOT.TGeoBBox("two", 2.0, 2.0, 2.0))
    overlap = ROOT.TGeoOverlap("ov", first, second, ROOT.TGeoTranslation(1.0, 2.0, 3.0), None,
                               False, 0.25)  # fmt: skip
    expect((overlap.GetName(), ""), (overlap.GetTitle(), "ov"),
           (overlap.GetFirstVolume(), first), (overlap.GetSecondVolume(), second),
           (overlap.GetOverlap(), 0.25), (overlap.IsExtrusion(), True),
           (overlap.GetFirstMatrix().GetTranslation()[0], 1.0),
           (overlap.GetSecondMatrix().GetTranslation()[0], 0.0))  # fmt: skip
    other = ROOT.TGeoVolume("three", ROOT.TGeoBBox("three", 3.0, 3.0, 3.0))
    overlap.SetSecondVolume(other)
    overlap.SetSecondMatrix(ROOT.TGeoTranslation(0.0, 4.0, 0.0))
    overlap.SetOverlap(1.5)
    overlap.SetIsOverlap(True)
    expect((overlap.GetSecondVolume(), other), (overlap.GetOverlap(), 1.5),
           (overlap.IsOverlap(), True), (overlap.IsExtrusion(), False),
           (overlap.GetSecondMatrix().GetTranslation()[1], 4.0))  # fmt: skip
    overlap.SetIsExtrusion()
    expect((overlap.IsExtrusion(), True), (overlap.IsOverlap(), False))
    overlap.SetFirstVolume(other)
    overlap.SetFirstMatrix(ROOT.TGeoTranslation(0.0, 0.0, 5.0))
    expect((overlap.GetFirstVolume(), other),
           (overlap.GetFirstMatrix().GetTranslation()[2], 5.0))  # fmt: skip


def test_an_overlap_record_keeps_the_placement_it_was_found_at() -> None:
    """ROOT copies the matrix into the record, so moving the volume afterwards does not move the
    answer a caller was given."""
    moved = ROOT.TGeoTranslation(1.0, 0.0, 0.0)
    overlap = ROOT.TGeoOverlap("ov", None, None, moved, None, True, 0.5)
    moved.SetTranslation(9.0, 0.0, 0.0)
    expect((overlap.GetFirstMatrix().GetTranslation()[0], 1.0))


def test_an_overlap_record_keeps_the_points_it_was_found_at() -> None:
    """The points found, not one per sample: ROOT's own run of this geometry keeps 26 of them,
    its buffer doubling making its ``GetN`` answer 32 where ``Size`` answers 26 - so the hundred
    ``ComputeOverlap`` will record is a cap, not a fill."""
    geometry = _scene(("flat", (10.0, 0.5, 0.5), (0.0, 0.0, 0.0)),
                      ("upright", (1.0, 10.0, 1.0), (0.0, 0.0, 0.0)))  # fmt: skip
    geometry.CheckOverlaps(FINE)
    marker = next(iter(geometry.GetListOfOverlaps())).GetPolyMarker()
    expect((marker.GetN(), 26), (marker.GetMarkerColor(), 2), (marker.GetMarkerStyle(), 6))
    drawn = marker.GetP().reshape(-1, 3)
    expect((len(drawn), 26),
           (float(drawn[:, 0].min()), pytest.approx(-0.952381)),
           (float(drawn[:, 0].max()), pytest.approx(0.952381)),
           (float(drawn[:, 1].min()), -0.5), (float(drawn[:, 1].max()), 0.5),
           (float(drawn[:, 2].min()), -0.5), (float(drawn[:, 2].max()), 0.5))  # fmt: skip


def test_overlaps_are_compared_by_kind_and_then_by_depth() -> None:
    """ROOT's ``Compare`` puts every extrusion before every overlap, and within a kind the one
    that reaches farther first: a list sorted with it starts with the worst of the geometry."""

    def made(is_overlap: bool, by: float) -> Any:
        return ROOT.TGeoOverlap("", None, None, None, None, is_overlap, by)

    extrusion, overlap = made(False, 0.5), made(True, 0.5)
    deeper, shallower = made(True, 2.0), made(True, 0.5)
    expect((extrusion.Compare(overlap), -1), (overlap.Compare(extrusion), 1),
           (deeper.Compare(shallower), -1), (shallower.Compare(deeper), 1),
           (shallower.Compare(made(True, 0.5)), 1),
           (extrusion.Compare(made(False, 9.0)), 1))  # fmt: skip


def test_a_shape_says_whether_it_holds_a_point_and_how_far_its_surface_is() -> None:
    """ROOT answers ``Safety`` as a signed distance: positive on the side the second argument
    names - inside for ``kTRUE``, outside for ``kFALSE`` - and negative when the point is on the
    other, so a caller learns it was wrong about the point."""
    geometry = _scene(half=10.0)
    box = geometry.MakeBox("box", ROOT.TGeoMedium("Air", 2, ROOT.TGeoMaterial("Air", 14.0, 7.0,
                                                                              0.0012)),
                           2.0, 2.0, 2.0).GetShape()  # fmt: skip
    expect((box.Contains([1.0, 1.0, 1.0]), True), (box.Contains([3.0, 0.0, 0.0]), False),
           (box.Safety([0.0, 0.0, 0.0], True), 2.0),
           (box.Safety([1.0, 1.0, 1.0], True), 1.0),
           (box.Safety([3.0, 0.0, 0.0], False), 1.0),
           (box.Safety([3.0, 0.0, 0.0], True), -1.0),
           (box.Safety(0.0, 0.0, 0.0), 2.0), (box.Safety(0.0, 0.0, 0.0, False), -2.0))  # fmt: skip


def test_a_curved_shape_is_as_exact_as_the_tessellation_it_is_drawn_with() -> None:
    """The wall of a tube is drawn as chords, so a point on the true wall is a facet's sagitta
    inside the drawn one - ROOT's analytic ``TGeoTube`` answers 1 here, and 0.9877 is the chord
    of a twenty-segment circle. The end cap is exact either way."""
    geometry = _scene(half=10.0)
    tube = geometry.MakeTube("tube", ROOT.TGeoMedium("Air", 3, ROOT.TGeoMaterial("Air", 14.0, 7.0,
                                                                                 0.0012)),
                             1.0, 3.0, 2.0).GetShape()  # fmt: skip
    expect((tube.Contains([2.0, 0.0, 0.0]), True), (tube.Contains([0.0, 0.0, 0.0]), False),
           (tube.Safety([2.0, 0.0, 0.0], True), pytest.approx(1.0, rel=2e-2)),
           (tube.Safety([0.0, 0.0, 0.0], False), pytest.approx(1.0, rel=2e-2)),
           (tube.Safety([2.0, 0.0, 2.5], True), -0.5))  # fmt: skip


def test_a_composite_answers_for_the_expression_its_parts_are_in() -> None:
    """A union holds either part, a subtraction the first and not the second; and what ``Safety``
    answers is the expression's, asked of both parts at once - a part's own surface may be no
    edge of the solid, so ROOT combines the two answers and says 0 rather than guess a sign for a
    point the caller was wrong about. A point exactly on a face is the tessellation's to decide,
    so only points off one are pinned here."""
    left = ROOT.TGeoBBox("left", 1.0, 1.0, 1.0)
    right = ROOT.TGeoBBox("right", 1.0, 1.0, 1.0)
    away = ROOT.TGeoTranslation(3.0, 0.0, 0.0)
    joined = ROOT.TGeoCompositeShape("joined", ROOT.TGeoUnion(left, right, None, away))
    expect((joined.Contains([0.0, 0.0, 0.0]), True), (joined.Contains([3.0, 0.0, 0.0]), True),
           (joined.Contains([9.0, 0.0, 0.0]), False),
           (joined.Safety([0.0, 0.0, 0.0], True), 1.0),
           (joined.Safety([3.0, 0.0, 0.0], True), 1.0),
           (joined.Safety([9.0, 0.0, 0.0], False), 5.0),
           (joined.Safety([9.0, 0.0, 0.0], True), 0.0))  # fmt: skip
    cut = ROOT.TGeoCompositeShape("cut", ROOT.TGeoSubtraction(left, right, None, away))
    expect((cut.Contains([0.0, 0.0, 0.0]), True), (cut.Contains([3.0, 0.0, 0.0]), False),
           (cut.Safety([0.0, 0.0, 0.0], True), 1.0),
           (cut.Safety([3.0, 0.0, 0.0], True), 0.0))  # fmt: skip
    bare = ROOT.TGeoCompositeShape()  # ROOT's default constructor: no expression, no parts
    expect((bare.Contains([0.0, 0.0, 0.0]), False),
           (bare.Safety([0.0, 0.0, 0.0], True), float("-inf")))  # fmt: skip


def test_each_operator_combines_its_two_parts_safety_its_own_way() -> None:
    """The three operators over a pair of boxes that really do overlap - half-1 at the origin and
    half-2 at 1.5 - at the points ROOT 6.40.04 was asked about. A part's own surface may be no
    edge of the solid, so the operator is what decides: a union of two parts that both hold the
    point is as safe as the nearer surface, a subtraction that has cut it away is as deep as the
    cutter, and an intersection outside one part is as far as that part's own surface."""
    left = ROOT.TGeoBBox("left", 1.0, 1.0, 1.0)
    right = ROOT.TGeoBBox("right", 2.0, 1.0, 1.0)
    away = ROOT.TGeoTranslation(1.5, 0.0, 0.0)
    joined = ROOT.TGeoCompositeShape("joined", ROOT.TGeoUnion(left, right, None, away))
    expect((joined.Contains([0.75, 0.0, 0.0]), True),
           (joined.Safety([0.75, 0.0, 0.0], True), 0.25),
           (joined.Safety([0.75, 0.0, 0.0], False), 0.0),
           (joined.Contains([0.0, 0.0, 0.0]), True),
           (joined.Safety([0.0, 0.0, 0.0], True), 0.5),
           (joined.Safety([9.0, 0.0, 0.0], False), 5.5))  # fmt: skip
    both = ROOT.TGeoCompositeShape("both", ROOT.TGeoIntersection(left, right, None, away))
    expect((both.Contains([0.75, 0.0, 0.0]), True),
           (both.Safety([0.75, 0.0, 0.0], True), 0.25),
           (both.Safety([0.75, 0.0, 0.0], False), 0.0),
           (both.Contains([3.0, 0.0, 0.0]), False),
           (both.Safety([3.0, 0.0, 0.0], False), 2.0),
           (both.Contains([-0.75, 0.0, 0.0]), False),
           (both.Safety([-0.75, 0.0, 0.0], False), 0.25),
           (both.Safety([9.0, 0.0, 0.0], False), 8.0))  # fmt: skip
    cut = ROOT.TGeoCompositeShape("cut", ROOT.TGeoSubtraction(left, right, None, away))
    expect((cut.Contains([0.75, 0.0, 0.0]), False),
           (cut.Safety([0.75, 0.0, 0.0], False), 1.0),
           (cut.Contains([-0.75, 0.0, 0.0]), True),
           (cut.Safety([-0.75, 0.0, 0.0], True), 0.25),
           (cut.Safety([3.0, 0.0, 0.0], False), 2.0),
           (cut.Safety([9.0, 0.0, 0.0], False), 8.0))  # fmt: skip


def test_an_assembly_daughter_is_dropped_before_it_is_sampled(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """An assembly's shape is whatever its own daughters take up, not a surface ROOT can sample:
    the daughters inside one are still walked into, but the pair an assembly makes with what it
    sits in is dropped unasked."""
    manager = ROOT.TGeoManager("top", "overlap test")
    medium = ROOT.TGeoMedium("Vacuum", 1, ROOT.TGeoMaterial("Vacuum", 0.0, 0.0, 0.0))
    top = manager.MakeBox("top", medium, 20.0, 20.0, 20.0)
    assembly = ROOT.TGeoVolumeAssembly("assembly")
    assembly.AddNode(manager.MakeBox("part", medium, 1.0, 1.0, 1.0), 1)
    top.AddNode(assembly, 1)
    manager.SetTopVolume(top)
    manager.CloseGeometry()
    expect((manager.CheckOverlaps(FINE), None), (manager.GetListOfOverlaps().GetEntries(), 0))
    assert "--- found 2 candidates in " in capsys.readouterr().err


def test_a_volume_placed_twice_is_walked_once(capsys: pytest.CaptureFixture[str]) -> None:
    """The same volume at two placements is one shape to ask about, not two: its own daughter is
    sampled once, and the count in the message says so."""
    manager = ROOT.TGeoManager("top", "overlap test")
    medium = ROOT.TGeoMedium("Vacuum", 1, ROOT.TGeoMaterial("Vacuum", 0.0, 0.0, 0.0))
    top = manager.MakeBox("top", medium, 20.0, 20.0, 20.0)
    twice = manager.MakeBox("twice", medium, 1.0, 1.0, 1.0)
    twice.AddNode(manager.MakeBox("bit", medium, 0.2, 0.2, 0.2), 1)
    top.AddNode(twice, 1)
    top.AddNode(twice, 2, ROOT.TGeoTranslation(5.0, 0.0, 0.0))
    manager.SetTopVolume(top)
    manager.CloseGeometry()
    expect((manager.CheckOverlaps(FINE), None), (manager.GetListOfOverlaps().GetEntries(), 0))
    assert "--- found 3 candidates in " in capsys.readouterr().err


def test_a_geometry_whose_top_has_no_shape_has_nothing_to_sample() -> None:
    """A volume with no shape of its own - the one case ``_pairs`` cannot ask a question about -
    leaves the check with no candidate at all rather than failing."""
    manager = ROOT.TGeoManager("bare", "overlap test")
    manager.SetTopVolume(ROOT.TGeoVolume("bare"))
    manager.CloseGeometry()
    expect((manager.CheckOverlaps(FINE), None), (manager.GetListOfOverlaps().GetEntries(), 0))


def test_printing_no_overlap_writes_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    """``PrintOverlaps`` on a manager that has found none says nothing at all."""
    _scene(half=10.0).PrintOverlaps()
    assert capsys.readouterr().out == ""


def test_a_shape_samples_its_own_points_once_for_each_count() -> None:
    """A check asks a shape for its sample at one count and finds it again for the next candidate
    it is in: the sample is kept with the surface, and the count is part of the key."""
    geometry = _scene(half=10.0)
    box = geometry.GetTopNode().GetVolume().GetShape()
    once, again, more = box._sampled(12), box._sampled(12), box._sampled(24)
    assert once is again
    expect((len(once) - len(more), -12), (len(box._sampled(0)), 8))
