"""Regions on two axes: the cut each shape writes, and the count each one holds.

A picture of two expressions takes regions the way a distribution does - shaded shapes with a
name, a region line that writes their cut, and a count that is the number of entries the cut
passes - and the whole of that is arithmetic over arrays: this file checks the spelling of each
cut against the note, the count against the engine's own answer for the same cut, and the promise
that follows the mouse, that asking a second time reads nothing.

The counts are worked out on a plane of nine entries whose positions are written out below, so a
number that changes says which shape changed and not which file the test happened to open.
"""

from __future__ import annotations

import json
import pathlib
import weakref
from typing import Any

import numpy as np
import pytest

from xrdroot import create
from xrdroot.gui.bench import _shapes
from xrdroot.gui.bench.workbench import NO_EXPRESSION, NO_FILE, Box, Marks, Workbench
from xrdroot.pyroot.graphics.cutg import is_inside
from xrdroot.viewsession import MarkedRegion, MarkedShape, Session

#: The nine entries of the hand-checked plane: one on the diagonal, one on the other diagonal.
ACROSS = np.array([0.0, 1.0, 2.0, 3.0, 4.0, 0.5, 1.5, 2.5, 3.5])
UP = np.array([0.0, 1.0, 2.0, 3.0, 4.0, 3.5, 2.5, 1.5, 0.5])

#: The box a drag marks, and what is inside it: (2, 2), (1.5, 2.5) and (2.5, 1.5).
BOX = ((1.5, 3.5), (1.0, 3.0))
BOXED = 3

#: The box an ellipse is drawn in - its corners, as a drag reports them - and what it holds: the
#: two corners of its own diagonal fall outside, and everything within one and a half of (2, 2) in
#: does: (1, 1), (2, 2), (3, 3), (1.5, 2.5) and (2.5, 1.5).
ROUND = ((0.5, 3.5), (0.5, 3.5))
ROUNDED = 5

#: A polygon whose sides fall between the entries, so no point of the plane is on a side: the same
#: five entries the ellipse holds.
SQUARE_X = (0.9, 3.1, 3.1, 0.9)
SQUARE_Y = (0.9, 0.9, 3.1, 3.1)
SQUARED = 5


def _counting(flat: Workbench) -> list[object]:
    """The picture's reads, counted at the viewer's own verb: where a pass over the file shows.

    The counted verb is the class's own function, handed the viewer through a weak reference: a
    recorder left on the viewer that closed over ``viewer.values`` - a bound method - would make
    the viewer refer to itself, and the file under it would close when the collector came round
    instead of when the workbench was dropped.
    """
    reads: list[object] = []
    viewer = flat.viewer
    target = weakref.ref(viewer)
    verb = type(viewer).values

    def recorded(*a: object, **k: object) -> object:
        """The same read, counted."""
        reads.append(a)
        return verb(target(), *a, **k)

    viewer.values = recorded  # type: ignore[method-assign]
    return reads


@pytest.fixture(autouse=True)
def _no_cuts_from_another_test() -> Any:
    """A ``TCutG`` is kept by ``gROOT``, which every test shares: leave none behind either way."""
    from xrdroot.pyroot import gROOT

    specials = gROOT.GetListOfSpecials()
    del specials[:]
    yield
    del specials[:]


@pytest.fixture(scope="module")
def plane(tmp_path_factory: pytest.TempPathFactory) -> pathlib.Path:
    """The hand-checked plane, written once for every test in this module."""
    path = pathlib.Path(tmp_path_factory.mktemp("plane")) / "plane.root"
    with create(str(path)) as held:
        held["t"] = {"x": ACROSS, "y": UP}
    return path


@pytest.fixture
def flat(plane: pathlib.Path) -> Workbench:
    """A workbench with the plane open and drawn as a picture of two expressions."""
    bench = Workbench()
    bench.open(plane)
    bench.activate("plane.root:t")
    bench.show("y:x")
    return bench


def test_a_region_whose_edges_fall_inside_a_bin_counts_entries_and_not_bins(
    tmp_path: pathlib.Path,
) -> None:
    """The count is ``GetEntries`` of the cut, which no sum of the bars can be.

    Four of the six entries lie in one bin, and the region's ends fall inside that bin: a bar-summed
    count would say four and the cut passes two. Both numbers beside them are asked for of ROOT,
    so what is checked is the note's claim and not this window's arithmetic restated.
    """
    path = tmp_path / "inside.root"
    with create(str(path)) as held:
        held["t"] = {"x": np.array([0.4, 1.2, 1.4, 1.6, 1.8, 2.6])}
    bench = Workbench()
    bench.open(path)
    bench.activate("inside.root:t")
    bench.show("x", bins=3, low=0.0, high=3.0)
    bench.add_region(1.3, 1.7)
    assert bench.region_cut == "(1.3 <= x && x < 1.7)"
    assert bench.region_entries() == 2
    assert _cut_count(bench, bench.region_cut) == 2
    bars = bench.plot_data.bars[-1]
    centres = (bars.edges[:-1] + bars.edges[1:]) / 2
    in_the_bin = (centres >= 1.3) & (centres < 1.7)
    assert int(bars.values[in_the_bin].sum()) == 4  # the bins the region touches, not the entries


def _cut_count(bench: Workbench, cut: str) -> int:
    """How many entries ROOT's own ``GetEntries`` says a cut passes on this tree.

    Asked of ROOT's tree and not of the engine's own reader: it is the answer a macro would print,
    ``TCutG`` in gROOT's list of specials and all, so a polygon's name has to resolve the same way
    it would in a ROOT session - which is what makes this a second opinion and not a restatement.
    """
    for made in bench.viewer.session.shapes.values():
        for one in made:
            if one.kind == "polygon":
                _tcutg(one)  # ROOT reads a polygon by the name a TCutG of that name holds
    import xrdroot.pyroot as ROOT

    held = ROOT.TFile.Open(bench.viewer.session.file)
    return int(held.Get(bench.viewer.session.tree).GetEntries(str(cut)))


def _tcutg(one: MarkedShape) -> Any:
    """One shape as ROOT's own graphical cut: a point at a time, its two variables named.

    This is the spelling the exported macro writes, made here so that the count ROOT gives for the
    cut can be compared with the count the window took: the corners are the same numbers and the
    rule is ROOT's, so two implementations of one rule have to answer alike.
    """
    import xrdroot.pyroot as ROOT

    name = _shapes.identifier(one.name)
    cut = ROOT.TCutG(name, len(one.x) + 1)
    for at, (x, y) in enumerate([*zip(one.x, one.y, strict=True), (one.x[0], one.y[0])]):
        cut.SetPoint(at, x, y)
    cut.SetVarX(one.x_expression)
    cut.SetVarY(one.y_expression)
    return cut


class _Names:
    """The least a viewer is: somewhere the names of the plot's polygons are kept."""

    def __init__(self) -> None:
        self.polygons: dict[str, str] = {}


def _shapes_of(bench: Workbench) -> list[str]:
    """The shapes and bands the picture answers to, in the order they were made."""
    return [one.name for one in bench.shapes]


# -- the arithmetic, without a workbench -------------------------------------------------------


def test_a_shape_is_named_for_what_it_is_and_the_next_number_is_free() -> None:
    """``shape 1`` for a rectangle, ``cutg1`` for a polygon: what a reader would say out loud."""
    box = _shapes.made((), _shapes.RECTANGLE, BOX[0], BOX[1], "x", "y")
    assert box.name == "shape 1" and _shapes.next_name((box,), _shapes.RECTANGLE) == "shape 2"
    assert _shapes.next_name((box,), _shapes.POLYGON) == "cutg1"
    assert _shapes.next_name((), _shapes.RECTANGLE, ("shape 1", "band 1")) == "shape 2"


def test_a_polygon_is_called_by_a_name_a_selection_can_write() -> None:
    """A polygon's name is the name of its ``TCutG``: a space becomes an underscore, never a cut."""
    assert _shapes.identifier("low band") == "low_band"
    assert _shapes.identifier("2nd cut") == "cutg2nd_cut"
    assert _shapes.identifier("  ") == "cutg"
    polygon = _shapes.made((), _shapes.POLYGON, SQUARE_X, SQUARE_Y, "x", "y", "a b")
    assert _shapes.cut_of(polygon) == "a_b"


def test_a_rectangle_writes_the_two_ranges_the_note_spells() -> None:
    """``5300 <= mass && mass < 5420 && 0.5 <= time && time < 3``, character for character."""
    box = MarkedShape("shape 1", _shapes.RECTANGLE, "mass", "time", (5300.0, 5420.0), (0.5, 3.0))
    assert _shapes.cut_of(box) == "5300 <= mass && mass < 5420 && 0.5 <= time && time < 3"


def test_an_ellipse_writes_the_quadratic_form_of_its_own_box() -> None:
    """``pow((mass-5360)/60, 2) + pow((time-1.75)/1.25, 2) < 1``: the note's own line."""
    round_one = MarkedShape(
        "shape 2", _shapes.ELLIPSE, "mass", "time", (5300.0, 5420.0), (0.5, 3.0)
    )
    assert _shapes.cut_of(round_one) == (
        "pow((mass-5360)/60, 2) + pow((time-1.75)/1.25, 2) < 1"
    )


def test_a_polygon_writes_its_own_name_and_stands_for_the_crossing_test() -> None:
    """Its cut is the name a selection reads, and its name is bound to the polygon itself."""
    polygon = _shapes.made((), _shapes.POLYGON, SQUARE_X, SQUARE_Y, "mass", "time")
    assert _shapes.cut_of(polygon) == "cutg1"
    assert _shapes.text_of(polygon) == (
        "xrdroot_region(mass, time, 0.9, 0.9, 3.1, 0.9, 3.1, 3.1, 0.9, 3.1)"
    )


def test_the_regions_and_the_shapes_are_one_cut_joined_with_or() -> None:
    """Every term parenthesised, as the region line writes a range of one axis."""
    band = ("mass", MarkedRegion("band 1", 5203.0, 5318.0))
    box = MarkedShape("shape 1", _shapes.RECTANGLE, "mass", "time", (5300., 5420.), (0.5, 3.0))
    polygon = MarkedShape("cutg1", _shapes.POLYGON, "mass", "time", SQUARE_X, SQUARE_Y)
    assert _shapes.region_cut((band,), (box, polygon)) == (
        "(5203 <= mass && mass < 5318) || "
        "(5300 <= mass && mass < 5420 && 0.5 <= time && time < 3) || (cutg1)"
    )
    assert _shapes.region_cut((), ()) == ""


def test_the_expressions_one_read_must_hold_are_the_axes_and_every_region_s_own() -> None:
    """One pass over the file answers for the picture and for what was marked on other columns."""
    pairs = (("mass", MarkedRegion("band 1", 1.0, 2.0)), ("pt", MarkedRegion("band 2", 3.0, 4.0)))
    polygon = MarkedShape("cutg1", _shapes.POLYGON, "mass", "eta", SQUARE_X, SQUARE_Y)
    assert _shapes.needed(("mass", "time"), pairs, (polygon,)) == ("mass", "time", "pt", "eta")


def test_a_region_whose_expression_is_up_the_page_is_a_stripe_across_it() -> None:
    """The band carries the axis it lies on: the same region is a stripe from either side."""
    marked = {
        "mass": [MarkedRegion("band 1", 5203.0, 5318.0)],
        "time": [MarkedRegion("band 2", 0.5, 3.0)],
        "pt": [MarkedRegion("band 3", 10.0, 20.0)],
    }
    bands = _shapes.drawn(("mass", "time"), marked)
    assert [(one.axis, one.label, one.low) for one in bands] == [
        ("x", "band 1", 5203.0), ("y", "band 2", 0.5),
    ]  # fmt: skip
    assert [one.name for one in _shapes.bands_of(("mass", "time"), marked)] == [
        "band 1", "band 2",
    ]  # fmt: skip
    assert [e for e, _ in _shapes.pairs_of(("mass", "time"), marked)] == ["mass", "time", "pt"]


def test_a_shape_that_is_not_a_region_of_two_axes_is_refused_in_a_sentence() -> None:
    """A star is not a region, a polygon of two corners is not a polygon, corners are numbers."""
    with pytest.raises(ValueError, match="not a region a picture of two expressions takes"):
        _shapes.made((), "star", SQUARE_X, SQUARE_Y, "x", "y")
    with pytest.raises(ValueError, match="at least 3 corners"):
        _shapes.made((), _shapes.POLYGON, [0.0, 1.0], [0.0, 1.0], "x", "y")
    with pytest.raises(ValueError, match="at least 2 corners"):
        _shapes.made((), _shapes.RECTANGLE, [0.0], [0.0], "x", "y")
    with pytest.raises(ValueError, match="as many across as up"):
        _shapes.made((), _shapes.POLYGON, [0.0, 1.0], [0.0], "x", "y")
    with pytest.raises(ValueError, match="one of these is not"):
        _shapes.made((), _shapes.RECTANGLE, [0.0, np.nan], [0.0, 1.0], "x", "y")


def test_two_regions_cannot_be_called_the_same_thing() -> None:
    """One list of named regions, bands and shapes alike: a name has to be unique in it."""
    box = _shapes.made((), _shapes.RECTANGLE, BOX[0], BOX[1], "x", "y", "peak")
    with pytest.raises(ValueError, match="a region called 'peak' is already marked"):
        _shapes.made((box,), _shapes.ELLIPSE, ROUND[0], ROUND[1], "x", "y", "peak")
    with pytest.raises(ValueError, match="a region called 'band 1' is already marked"):
        _shapes.made((box,), _shapes.ELLIPSE, ROUND[0], ROUND[1], "x", "y", "band 1",
                     taken=("band 1",))  # fmt: skip
    together = (box, _shapes.made((box,), _shapes.ELLIPSE, ROUND[0], ROUND[1], "x", "y"))
    with pytest.raises(ValueError, match="a region called 'peak' is already marked"):
        _shapes.renamed(together, "shape 1", "peak", ())


def test_a_shape_is_moved_renamed_and_taken_off_by_its_name() -> None:
    """A label is a label: moving renames nothing, and renaming moves nothing."""
    box = _shapes.made((), _shapes.RECTANGLE, BOX[0], BOX[1], "x", "y")
    moved = _shapes.moved((box,), "shape 1", (3.5, 1.5), (3.0, 1.0))
    assert moved[0].x == (1.5, 3.5) and moved[0].y == (1.0, 3.0)
    renamed = _shapes.renamed(moved, "shape 1", " the box ")
    assert renamed[0].name == "the box" and renamed[0].x == box.x
    assert _shapes.renamed(renamed, "the box", "  ")[0].name == "the box"
    assert _shapes.without(renamed, "the box") == ()
    # A polygon's corners are kept in the order they were clicked, which is what closes it.
    polygon = _shapes.made((), _shapes.POLYGON, SQUARE_X, SQUARE_Y, "x", "y")
    dragged = _shapes.moved((polygon,), "cutg1", (2.1, 0.1, 0.1, 2.1), (0.1, 0.1, 2.1, 2.1))
    assert dragged[0].x == (2.1, 0.1, 0.1, 2.1) and dragged[0].y == (0.1, 0.1, 2.1, 2.1)
    with pytest.raises(ValueError, match="no shape called 'shape 1' is marked"):
        _shapes.moved((), "shape 1", BOX[0], BOX[1])
    with pytest.raises(ValueError, match="no shape called 'shape 9' is marked"):
        _shapes.found((box,), "shape 9")


def test_a_shape_is_handed_to_the_pad_as_its_kind_its_corners_and_its_label() -> None:
    """The pad draws what it is given, so a shape is one of its own ``Shape`` records."""
    box = _shapes.made((), _shapes.RECTANGLE, BOX[0], BOX[1], "x", "y")
    drawn = _shapes.shape_of(box)
    assert (drawn.kind, drawn.label) == ("rectangle", "shape 1")
    assert list(drawn.x) == [1.5, 3.5] and list(drawn.y) == [1.0, 3.0]


def test_a_point_on_a_side_is_where_roott_puts_it() -> None:
    """The crossing count is ``TCutG::IsInside``'s, arithmetic and all, corner for corner."""
    rng = np.random.default_rng(11)
    across, up = rng.random(2000) * 10.0, rng.random(2000) * 10.0
    corners = np.array([1.0, 9.0, 7.0, 3.0, 2.0]), np.array([1.0, 2.0, 9.0, 8.0, 1.0])
    mine = _shapes.inside(
        MarkedShape("cutg1", _shapes.POLYGON, "x", "y", tuple(corners[0]), tuple(corners[1])),
        across, up,
    )  # fmt: skip
    assert np.array_equal(mine, is_inside(corners[0], corners[1], across, up))
    # A square with a point on every side and every corner: the edges are ROOT's own rule.
    square_x = np.array([1.0, 5.0, 5.0, 1.0])
    square_y = np.array([1.0, 1.0, 5.0, 5.0])
    square = MarkedShape("cutg2", _shapes.POLYGON, "x", "y", SQUARE_X, SQUARE_Y)
    square = MarkedShape("cutg2", _shapes.POLYGON, "x", "y", tuple(square_x), tuple(square_y))
    grid_x, grid_y = np.meshgrid(np.array([1.0, 3.0, 5.0]), np.array([1.0, 3.0, 5.0]))
    assert np.array_equal(_shapes.inside(square, grid_x, grid_y),
                          is_inside(square_x, square_y, grid_x, grid_y))  # fmt: skip


def test_nothing_outside_a_polygon_s_extent_is_asked_about_it() -> None:
    """The box saves the work of a polygon test on points that cannot be inside it."""
    box = MarkedShape("cutg1", _shapes.POLYGON, "x", "y", SQUARE_X, SQUARE_Y)
    assert not _shapes.inside(box, np.array([50.0]), np.array([50.0])).any()


def test_an_ellipse_of_no_width_holds_nothing_at_all() -> None:
    """A drag that covered no ground is a line, and a line encloses no entry."""
    flat_one = MarkedShape("shape 1", _shapes.ELLIPSE, "x", "y", (2.0, 2.0), (1.0, 3.0))
    assert not _shapes.inside(flat_one, np.array([2.0]), np.array([2.0])).any()


def test_a_mask_of_nothing_marked_is_a_mask_of_no_entries() -> None:
    """A picture with no region on it has nothing to overlay and nothing to project."""
    from xrdroot.gui.bench._columns import Kept

    kept = Kept(("x",), {"x": ACROSS})
    assert _shapes.mask(kept, (), ()).size == 0
    assert _shapes.count(kept, (), ()) == 0


def test_the_count_is_the_fast_road_for_one_axis_and_the_same_answer_by_the_slow() -> None:
    """A band is two binary searches; a shape is a pass of comparisons, and both are exact."""
    from xrdroot.gui.bench._columns import Kept

    kept = Kept(("x", "y"), {"x": ACROSS, "y": UP})
    band = (("x", MarkedRegion("band 1", 1.5, 3.5)),)
    box = MarkedShape("shape 1", _shapes.RECTANGLE, "x", "y", BOX[0], BOX[1])
    assert _shapes.count(kept, band, ()) == 4  # 1.5, 2, 2.5 and 3
    both = int(np.count_nonzero(_shapes.mask(kept, band, (box,))))
    assert _shapes.count(kept, band, (box,)) == both
    assert _shapes.count(kept, (), (box,)) == BOXED
    assert _shapes.count(kept, (band[0], ("y", MarkedRegion("band 2", 0.0, 1.0))), ()) == 6


def test_the_amber_histogram_is_the_entries_inside_binned_as_the_picture_is() -> None:
    """The overlay is a distribution of the same entries, and ``area`` scales it to the whole."""
    from xrdroot.gui.bench._columns import Kept

    kept = Kept(("x", "y"), {"x": ACROSS, "y": UP})
    edges = np.linspace(0.0, 4.5, 10)
    pairs = (("y", MarkedRegion("band 1", 1.0, 3.0)),)
    assert _shapes.overlaid(kept, "x", (), (), edges) is None
    amber = _shapes.overlaid(kept, "x", pairs, (), edges)
    assert amber is not None and amber.style == "regions"
    # The four entries whose y is in [1, 3): (1, 1), (2, 2), (1.5, 2.5) and (2.5, 1.5).
    assert int(amber.values.sum()) == 4
    scaled = _shapes.overlaid(kept, "x", pairs, (), edges, "area")
    assert scaled is not None and int(scaled.values.sum()) == 9  # the whole picture's area
    nothing = Kept(("x", "y"), {"x": np.array([]), "y": np.array([])})
    empty = _shapes.overlaid(nothing, "x", pairs, (), edges, "area")
    assert empty is not None and int(empty.values.sum()) == 0


def test_the_sides_of_a_picture_are_its_own_entries_projected_twice() -> None:
    """The whole above, the part inside the regions filled: ROOT's own two projections."""
    from xrdroot.gui.bench._columns import Kept

    kept = Kept(("x", "y"), {"x": ACROSS, "y": UP})
    box = MarkedShape("shape 1", _shapes.RECTANGLE, "x", "y", BOX[0], BOX[1])
    top, right = _shapes.margins(kept, ("x", "y"), (), (box,), ((0.0, 4.5), (0.0, 4.5)), (9, 9))
    assert [one.style for one in top] == ["data", "regions"]
    assert int(top[0].values.sum()) == ACROSS.size and int(top[1].values.sum()) == BOXED
    assert int(right[0].values.sum()) == UP.size and int(right[1].values.sum()) == BOXED


def test_a_polygon_is_registered_with_the_viewer_under_the_name_its_cut_writes() -> None:
    """A kept cut says ``cutg1``, so the viewer has to know what ``cutg1`` stands for."""

    class Viewer:
        """The one attribute a registration touches."""

        def __init__(self) -> None:
            self.polygons: dict[str, str] = {}

    polygon = _shapes.made((), _shapes.POLYGON, SQUARE_X, SQUARE_Y, "x", "y")
    box = _shapes.made((polygon,), _shapes.RECTANGLE, BOX[0], BOX[1], "x", "y")
    viewer = Viewer()
    _shapes.register(viewer, (box, polygon))
    assert sorted(viewer.polygons) == ["cutg1"]
    assert viewer.polygons["cutg1"] == _shapes.text_of(polygon)
    assert _shapes.REGION in _shapes.FUNCTIONS  # the test one's name is a function now
    _shapes.register(viewer, ())  # and no polygon on the plot means no names at all
    assert viewer.polygons == {}


def test_the_test_a_name_binds_is_the_polygon_and_the_entry_its_own() -> None:
    """Called as a selection calls it: the corners two at a time, then the points."""
    square = MarkedShape("cutg1", _shapes.POLYGON, "x", "y", SQUARE_X, SQUARE_Y)
    _shapes.register(_Names(), (square,))  # the table a viewer is told about, told here alone
    corners = [number for pair in zip(SQUARE_X, SQUARE_Y, strict=True) for number in pair]
    bound = _shapes.FUNCTIONS[_shapes.REGION].apply(ACROSS, UP, *corners)
    assert list(bound) == list(_shapes.inside(square, ACROSS, UP))
    assert int(np.count_nonzero(bound)) == SQUARED


# -- the same rules through the workbench -------------------------------------------------------


def test_a_drag_across_a_heat_map_marks_a_rectangle_and_says_what_it_holds(flat: Workbench) -> None:
    """The shape is the note's rectangle, its count is the cut's, and the picture carries it."""
    box = flat.add_shape("rectangle", BOX[0], BOX[1])
    assert box is not None and box.name == "shape 1"
    assert flat.region_cut == "(1.5 <= x && x < 3.5 && 1 <= y && y < 3)"
    assert flat.region_entries() == BOXED and _cut_count(flat, flat.region_cut) == BOXED
    drawn = flat.plot_data
    assert [(one.kind, one.label) for one in drawn.shapes] == [("rectangle", "shape 1")]


def test_an_ellipse_and_a_polygon_are_regions_of_the_same_picture(flat: Workbench) -> None:
    """Every shape of the note's gesture table, in the order it was made, counted exactly."""
    for kind, corners in ((_shapes.ELLIPSE, ROUND), (_shapes.POLYGON, (SQUARE_X, SQUARE_Y))):
        assert flat.add_shape(kind, *corners) is not None
    assert _shapes_of(flat) == ["shape 1", "cutg1"]
    assert sorted(one.kind for one in flat.shapes) == ["ellipse", "polygon"]
    assert flat.region_entries() >= max(ROUNDED, SQUARED)
    assert flat.region_entries() == _cut_count(flat, flat.region_cut)


def test_a_drag_along_a_scale_marks_a_band_of_that_axis(flat: Workbench) -> None:
    """Across is a region of the expression across, up the page one of the expression up it."""
    across = flat.add_band("x", 1.5, 3.5)
    up = flat.add_band("y", 1.0, 3.0)
    assert across is not None and up is not None
    assert [one.name for one in flat.shapes] == [] and [one.name for one in flat.regions] == [
        "band 1", "band 2",
    ]  # fmt: skip
    assert flat.region_cut == "(1.5 <= x && x < 3.5) || (1 <= y && y < 3)"
    assert flat.region_entries() == _cut_count(flat, flat.region_cut) == 5
    bands = flat.plot_data.bands
    assert [(one.axis, one.low) for one in bands] == [("x", 1.5), ("y", 1.0)]


def test_a_band_is_a_region_of_its_column_and_is_there_when_that_column_is_drawn(
    flat: Workbench,
) -> None:
    """Two side bands marked on ``x`` are the study of ``x``, on any picture that shows it."""
    flat.add_band("x", 1.5, 3.5)
    flat.show("x")
    assert [(one.low, one.high) for one in flat.regions] == [(1.5, 3.5)]
    assert flat.plot_data.bands[0].axis == "x"


def test_a_band_needs_an_axis_that_is_there(flat: Workbench) -> None:
    """A stripe across the page is a region of an expression drawn up it, and there is not one."""
    assert flat.add_band("z", 1.0, 2.0) is None
    assert "'z' is not an axis of a picture" in flat.messages[-1]
    flat.show("x")
    assert flat.add_band("y", 1.0, 2.0) is None
    assert "has no axis up the page" in flat.messages[-1]
    assert flat.add_band("x", 1.0, 2.0) is not None  # a band of the one axis it has


def test_a_shape_needs_a_picture_of_two_expressions(flat: Workbench) -> None:
    """One axis has bands; a shape is a region of two, and nothing else is offered."""
    flat.show("x")
    assert flat.add_shape("rectangle", BOX[0], BOX[1]) is None
    assert "draws one axis and a shape is a region of two" in flat.messages[-1]
    for empty in (Workbench(), Workbench()):
        assert empty.add_shape("rectangle", BOX[0], BOX[1]) is None


def test_a_shape_is_moved_renamed_and_taken_off_through_the_workbench(flat: Workbench) -> None:
    """The verbs a band has, and a shape has them too: moved, renamed, removed, undone."""
    flat.add_shape("rectangle", BOX[0], BOX[1])
    flat.move_shape("shape 1", (0.5, 2.5), (0.5, 2.5))
    assert flat.shapes[0].x == (0.5, 2.5)
    flat.rename_region("shape 1", "corner")
    assert flat.shapes[0].name == "corner"
    flat.remove_region("corner")
    assert flat.shapes == ()
    flat.undo()
    assert [one.name for one in flat.shapes] == ["corner"]
    flat.undo()
    assert [one.name for one in flat.shapes] == ["shape 1"]
    flat.undo()
    assert flat.shapes[0].x == BOX[0]  # the move undone, and the name it had
    flat.redo()
    assert flat.shapes[0].x == (0.5, 2.5)
    flat.clear_regions()
    assert flat.shapes == () and flat.regions == ()
    flat.undo()
    assert [one.name for one in flat.shapes] == ["shape 1"]


def test_a_band_up_the_page_is_moved_renamed_and_taken_off_like_any_other(
    flat: Workbench,
) -> None:
    """A band of the scale beside the frame is a region of the column up the page, not across.

    A picture of two expressions is marked along either scale, and the two drags keep their
    regions in the list of the column each belongs to; the verbs a reader uses are by name and
    do not know which list that is, so a band of the vertical axis is moved, renamed and taken
    off exactly as one of the horizontal axis is.
    """
    flat.add_band("x", 1.5, 3.5)
    flat.add_band("y", 1.0, 3.0)
    flat.move_region("band 2", 2.0, 4.0)
    assert dict(flat.viewer.session.regions) == {
        "x": [MarkedRegion("band 1", 1.5, 3.5)],
        "y": [MarkedRegion("band 2", 2.0, 4.0)],
    }
    flat.rename_region("band 2", "up")
    assert flat.region_cut == "(1.5 <= x && x < 3.5) || (2 <= y && y < 4)"
    assert [one.name for one in flat.regions] == ["band 1", "up"]
    flat.remove_region("up")
    assert flat.region_cut == "(1.5 <= x && x < 3.5)"
    assert flat.region_entries() == _cut_count(flat, flat.region_cut)


def test_a_band_of_either_axis_is_undone_and_redone_like_any_other(flat: Workbench) -> None:
    """One list of named regions, however many columns it is kept under."""
    flat.add_band("x", 1.5, 3.5)
    flat.add_band("y", 1.0, 3.0)
    flat.rename_region("band 2", "up")
    flat.undo()
    assert [one.name for one in flat.regions] == ["band 1", "band 2"]
    flat.redo()
    assert [one.name for one in flat.regions] == ["band 1", "up"]
    # A name that is nowhere answers the axis across, which is the list a refusal names.
    marked = {"x": [MarkedRegion("band 1", 1.5, 3.5)]}
    assert _shapes.expression_of(marked, "band 2", "x") == "x"
    assert _shapes.expression_of(marked, "band 1", "y") == "x"


def test_a_band_of_a_column_this_picture_does_not_draw_can_still_be_taken_off(
    flat: Workbench,
) -> None:
    """The region line names the amber regions too, so the names it shows are names that act."""
    flat.add_band("x", 1.5, 3.5)
    flat.show("y")
    assert flat.regions == ()  # nothing of the picture's own axis is marked
    assert flat.region_entries() == 4  # and the amber overlay is what it is counting
    flat.remove_region("band 1")
    assert flat.viewer.session.regions == {"x": []} and flat.region_entries() == 0


def test_a_drag_across_a_heat_map_marks_a_rectangle_that_is_its_own_selection(
    flat: Workbench,
) -> None:
    """``select_box`` is a rectangle region now, and the box the plot's bar acts on is that one.

    The note's gesture table has a drag inside the frame mark a rectangle, and the plot's own bar
    still offers *Keep only this*, *Zoom* and *Clear* on what it covered: so the drag marks the
    region and the selection beside it is read off the shape, and neither can be a rectangle the
    other does not know about.
    """
    flat.select_box(3.5, 1.5, 3.0, 1.0)
    assert flat.box_selection == Box(1.5, 3.5, 1.0, 3.0)
    assert flat.shapes == (_rectangle("shape 1", 1.5, 3.5, 1.0, 3.0),)
    assert flat.region_cut == "(1.5 <= x && x < 3.5 && 1 <= y && y < 3)"
    assert flat.region_entries() == _cut_count(flat, flat.region_cut)
    assert [one.label for one in flat.plot_data.shapes] == ["shape 1"]
    assert flat.selection is None  # one selection at a time: a rectangle or a range


def test_a_second_drag_moves_the_rectangle_and_cutting_to_it_spends_it(flat: Workbench) -> None:
    """One box at a time: a drag moves that rectangle, and *Cut to this* turns it into a cut."""
    flat.select_box(1.5, 3.5, 1.0, 3.0)
    flat.select_box(0.5, 2.5, 0.5, 2.5)
    assert [one.name for one in flat.shapes] == ["shape 1"]  # moved, and not a second rectangle
    assert flat.box_selection == Box(0.5, 2.5, 0.5, 2.5)
    flat.cut_to_selection()
    assert flat.viewer.cuts[-1].expression == "0.5 <= x && x < 2.5 && 0.5 <= y && y < 2.5"
    assert flat.box_selection is None and flat.shapes == ()  # the drag became a cut
    flat.undo()
    assert [one.name for one in flat.shapes] == ["shape 1"]  # and what it was comes back


def test_clearing_the_box_takes_its_rectangle_off_and_undo_puts_it_back(flat: Workbench) -> None:
    """*Clear* spends the selection, and the rectangle it was goes with it - as a gesture."""
    flat.select_box(1.5, 3.5, 1.0, 3.0)
    flat.clear_selection()
    assert flat.box_selection is None and flat.shapes == () and flat.region_cut == ""
    flat.undo()
    assert flat.box_selection == Box(1.5, 3.5, 1.0, 3.0)
    flat.clear_selection()
    flat.select(1.0, 2.0)  # a range is the other selection, and only one is on the plot
    assert flat.box_selection is None and flat.shapes == ()


def test_a_rectangle_named_on_the_picture_is_the_one_its_box_acts_on(flat: Workbench) -> None:
    """A shape taken off by name takes the selection with it: the box is read off the shape."""
    flat.add_shape("rectangle", BOX[0], BOX[1])
    assert flat.box_selection is None  # a shape is not a selection until a drag makes it one
    flat.select_box(*BOX[0], *BOX[1])
    flat.remove_region("shape 1")
    assert flat.box_selection is None and flat.shapes == ()


def _rectangle(name: str, low_x: float, high_x: float, low_y: float,
               high_y: float) -> MarkedShape:  # fmt: skip
    """One rectangle as the session keeps one."""
    return MarkedShape(name, _shapes.RECTANGLE, "x", "y", (low_x, high_x), (low_y, high_y))


def test_a_shape_that_is_not_marked_cannot_be_moved_or_renamed(flat: Workbench) -> None:
    """A refusal names what is marked, because that is what a reader wants next."""
    flat.add_shape("rectangle", BOX[0], BOX[1])
    flat.move_shape("shape 9", BOX[0], BOX[1])
    assert "no shape called 'shape 9' is marked" in flat.messages[-1]
    flat.rename_region("shape 9", "other")
    assert "no region or shape called 'shape 9' is marked" in flat.messages[-1]
    assert "'shape 1'" in flat.messages[-1]  # and the sentence names the one that is marked
    flat.remove_region("shape 9")
    assert "no region or shape called 'shape 9' is marked" in flat.messages[-1]
    flat.add_band("x", 0.0, 1.0)
    flat.rename_region("band 1", "shape 1")
    assert "a region called 'shape 1' is already marked" in flat.messages[-1]
    assert [one.name for one in flat.regions] == ["band 1"]


def test_a_shape_before_a_file_is_open_is_a_sentence_and_not_a_shape() -> None:
    """Every shape gesture on an empty window says what is missing and marks nothing."""
    workbench = Workbench()
    assert workbench.add_shape("rectangle", BOX[0], BOX[1]) is None
    assert workbench.add_band("x", 1.0, 2.0) is None
    assert workbench.move_shape("shape 1", BOX[0], BOX[1]) is None
    workbench.clear_regions()
    workbench.rename_region("shape 1", "other")
    assert workbench.messages[0] == NO_FILE
    assert workbench.shapes == () and workbench.regions == ()
    assert "no region or shape called 'shape 1' is marked; the ones marked are none yet" in (
        workbench.messages[-1]
    )
    assert workbench.region_entries() == 0 and workbench.set_overlay_scale("area") is None


def test_a_shape_needs_a_column_drawn_before_it_can_be_marked(plane: pathlib.Path) -> None:
    """A tree is current and nothing is drawn: a shape is a region of two of its expressions."""
    bare = Workbench()
    bare.open(plane)
    bare.activate("plane.root:t")
    assert bare.add_shape("rectangle", BOX[0], BOX[1]) is None
    assert bare.add_band("y", 1.0, 2.0) is None
    assert bare.move_shape("shape 1", BOX[0], BOX[1]) is None
    bare.clear_regions()
    assert "draws one axis and a shape is a region of two" in bare.messages[0]
    assert "has no axis up the page" in bare.messages[1]
    assert bare.messages[2:] == [NO_EXPRESSION, NO_EXPRESSION]
    assert bare.regions == () and bare.shapes == ()


def test_clearing_a_picture_with_no_region_on_it_changes_nothing(flat: Workbench) -> None:
    """Escape with nothing marked is not a gesture, so the undo button does not wake up for it."""
    flat.clear_regions()
    assert not flat.can_undo and flat.messages == []
    flat.add_shape("rectangle", BOX[0], BOX[1])
    assert flat.can_undo
    flat.clear_regions()
    assert flat.shapes == () and flat.region_entries() == 0


def test_the_count_of_a_shape_is_the_entries_inside_it_and_never_a_bar_sum(
    flat: Workbench,
) -> None:
    """An edge inside a bin does not round the bin in: the count is the cut's own entries.

    The bars of the picture are drawn on a grid of its own, and a sum of them would count whole
    bins; the note's count is the number of entries the cut passes, which is what the footer says
    after *Keep only these* and what ``GetEntries`` prints in ROOT.
    """
    flat.add_shape("rectangle", BOX[0], BOX[1])
    bars = flat.plot_data.cells
    assert bars is not None
    centres_x = (bars.x_edges[:-1] + bars.x_edges[1:]) / 2
    centres_y = (bars.y_edges[:-1] + bars.y_edges[1:]) / 2
    inside_cells = (
        (centres_x[:, None] >= 1.5) & (centres_x[:, None] < 3.5)
        & (centres_y[None, :] >= 1.0) & (centres_y[None, :] < 3.0)
    )  # fmt: skip
    assert flat.region_entries() == BOXED
    assert int(bars.values[inside_cells].sum()) != BOXED  # a bar sum says something else entirely


def test_asking_the_count_again_or_moving_a_shape_reads_nothing(flat: Workbench) -> None:
    """No pass over the file: the count follows the hand out of what has already been read."""
    flat.add_shape("rectangle", BOX[0], BOX[1])
    reads = _counting(flat)
    counts = [flat.region_entries() for _ in range(3)]
    flat.move_shape("shape 1", (0.5, 2.5), (0.5, 2.5))
    moved = flat.region_entries()
    assert counts == [counts[0]] * 3 and len(reads) == 1
    assert moved != counts[0]
    assert moved == _cut_count(flat, flat.region_cut) == 2  # (1, 1) and (2, 2)


def test_a_changed_chart_costs_the_count_no_pass_over_the_tree(flat: Workbench) -> None:
    """Whatever the picture is drawn as, the regions are counted out of what is already read."""
    flat.add_shape("rectangle", BOX[0], BOX[1])
    assert flat.region_entries() == BOXED
    reads = _counting(flat)
    flat.set_chart("SCAT")
    drawn = len(reads)  # the picture's own pass, which is what drawing a scatter is
    assert [flat.region_entries() for _ in range(2)] == [BOXED] * 2
    assert len(reads) == drawn


def test_a_shape_comes_back_when_its_pair_of_expressions_is_drawn_again(flat: Workbench) -> None:
    """A shape belongs to the pair it was marked on, and neither of them has changed."""
    flat.add_shape("rectangle", BOX[0], BOX[1])
    flat.show("x")
    assert flat.shapes == () and flat.plot_data.shapes == ()
    flat.show("y:x")
    assert [one.name for one in flat.shapes] == ["shape 1"]
    assert [one.label for one in flat.plot_data.shapes] == ["shape 1"]


def test_a_heat_map_with_regions_has_the_two_projections_in_its_margins(flat: Workbench) -> None:
    """The whole as an outline and the part inside the regions filled, above and beside."""
    assert flat.plot_data.margins is None  # nothing marked, nothing to project
    flat.add_shape("rectangle", BOX[0], BOX[1])
    margins = flat.plot_data.margins
    assert margins is not None
    top, right = margins
    assert [one.style for one in top] == ["data", "regions"]
    assert int(top[0].values.sum()) == ACROSS.size
    assert int(top[1].values.sum()) == int(right[1].values.sum()) == BOXED
    assert [one.style for one in right] == ["data", "regions"]


def test_a_strip_s_bins_are_counted_the_way_numpy_counts_them(flat: Workbench) -> None:
    """The fast count is ``np.histogram``'s own answer, edges, ends and empty axis alike.

    A strip is re-counted on every movement of a shape being dragged, so it is counted with the
    bins asked for as a count between two ends - which is numpy's arithmetic path and not its
    sorting one. That is only allowed to be faster, never different: here it is compared with
    ``np.histogram`` itself on values that sit on the edges, outside them, and on a picture whose
    axis spans nothing.
    """
    values = np.array([0.0, 0.5, 1.0, 2.0, 3.0, 4.0, -1.0, np.nan, np.inf])
    evenly = np.linspace(0.0, 4.0, 5)
    assert np.array_equal(_shapes.counts_in(values, evenly),
                          np.histogram(values, bins=evenly)[0].astype(float))  # fmt: skip
    nothing = np.linspace(3.0, 3.0, 9)  # an axis of no width: the bins are the edges themselves
    two = np.array([3.0, 3.0])
    assert np.array_equal(_shapes.counts_in(two, nothing),
                          np.histogram(two, bins=nothing)[0].astype(float))  # fmt: skip


def test_a_profile_is_a_flat_picture_and_has_the_same_two_strips(flat: Workbench) -> None:
    """The means are what a profile draws; a strip beside it is the entries it drew them from."""
    flat.set_chart("PROF")
    assert flat.plot_data.margins is None  # nothing marked, nothing to project
    flat.add_shape("rectangle", BOX[0], BOX[1])
    margins = flat.plot_data.margins
    assert margins is not None
    assert int(margins[0][1].values.sum()) == int(margins[1][1].values.sum()) == BOXED
    assert int(margins[0][0].values.sum()) == ACROSS.size


def test_the_margins_follow_a_shape_that_is_not_marked_yet(flat: Workbench) -> None:
    """A strip is the entries inside the regions *as the hand has them*, and it reads nothing.

    A shape is not marked until the button is let go, so the picture's own margins are still the
    ones it had when the hand went down: a strip drawn from them would stand still while the
    shape it stands for travelled across the frame. ``projections`` is the same two strips over
    the set the drag *would* leave, from the values the picture has already read - so a movement
    of the mouse costs no pass over the file and marks nothing meanwhile.
    """
    flat.add_shape("rectangle", BOX[0], BOX[1])
    marked = flat.plot_data.margins
    assert marked is not None and int(marked[0][1].values.sum()) == BOXED
    wider = _shapes.moved(flat.shapes, "shape 1", (0.5, 3.5), (0.5, 3.5))
    reads = _counting(flat)
    would = flat.projections(shapes=wider)
    assert would is not None
    assert int(would[0][1].values.sum()) == ROUNDED  # the wider box holds two entries more
    assert np.array_equal(would[0][0].edges, marked[0][0].edges)  # on the picture's own grid
    assert reads == []  # and not one pass over the file to answer it
    assert [one.name for one in flat.shapes] == ["shape 1"]  # nothing marked while it is down
    assert tuple(flat.shapes[0].x) == BOX[0]


def test_a_scatter_projects_onto_the_ranges_its_frame_is_drawn_between(flat: Workbench) -> None:
    """A scatter has no binning of its own, so its margins are counted on the frame's grid."""
    flat.set_chart("SCAT")
    flat.add_shape("rectangle", BOX[0], BOX[1])
    margins = flat.plot_data.margins
    assert margins is not None
    assert int(margins[0][1].values.sum()) == BOXED
    assert margins[0][0].edges[0] != margins[0][0].edges[-1]


def test_a_profile_carries_its_shapes_and_its_bands(flat: Workbench) -> None:
    """A profile is a flat picture too: a region marked on it is drawn where it was marked."""
    flat.set_chart("PROF")
    flat.add_shape("rectangle", BOX[0], BOX[1])
    flat.add_band("x", 1.5, 3.5)
    drawn = flat.plot_data
    assert [one.label for one in drawn.shapes] == ["shape 1"]
    assert [(one.axis, one.label) for one in drawn.bands] == [("x", "band 1")]


def test_the_regions_of_another_expression_are_drawn_over_the_picture_in_amber(
    flat: Workbench,
) -> None:
    """Two bands marked on ``y`` and then ``x`` drawn: the background's own shape, one read."""
    flat.add_band("y", 1.0, 3.0)
    reads = _counting(flat)
    drawn = flat.show("x")
    together = [one[0] for one in reads if list(one[0]) == ["x", "y"]]
    assert len(together) == 1  # the picture and the column the regions were marked on, together
    amber = [one for one in drawn.bars if one.style == "regions"]
    assert len(amber) == 1 and int(amber[0].values.sum()) == 4
    assert flat.region_entries() == flat.region_entries() == 4  # still one read, still exact
    assert len([one[0] for one in reads if list(one[0]) == ["x", "y"]]) == 1


def test_the_amber_overlay_can_be_scaled_to_the_area_of_the_whole(flat: Workbench) -> None:
    """*Same area* draws two selections at one size, so their shapes can be compared."""
    flat.add_band("y", 1.0, 3.0)
    flat.show("x")
    assert int(flat.plot_data.bars[-1].values.sum()) == 4
    flat.set_overlay_scale("area")
    assert int(flat.plot_data.bars[-1].values.sum()) == ACROSS.size
    flat.set_overlay_scale("nonsense")
    assert "is not a way of scaling an overlay" in flat.messages[-1]
    assert int(flat.plot_data.bars[-1].values.sum()) == ACROSS.size  # what it was is unchanged


def test_the_line_s_count_cut_and_entries_are_one_reading_of_one_state(flat: Workbench) -> None:
    """``marks()`` is what the line reads: how many regions, what they hold, and their cut."""
    assert flat.marks().count == 0 and flat.marks().cut == ""
    flat.add_band("x", 1.0, 3.0)
    flat.add_shape("rectangle", (1.0, 2.0), (1.0, 3.0))
    marks = flat.marks()
    assert marks.count == 2  # a band of the mass and a shape of the two columns
    assert marks.entries == flat.region_entries()
    assert marks.cut == flat.region_cut
    assert flat.overlay_scale == "entries"


def test_a_polygon_in_the_cut_is_a_name_the_macro_has_to_declare(flat: Workbench) -> None:
    """``(cutg1)`` is a name, so the reading says which of its terms stand for a ``TCutG``."""
    flat.add_band("x", 1.0, 3.0)
    assert flat.marks().declared == ()  # a band is a formula: nothing to declare
    flat.add_shape("polygon", SQUARE_X, SQUARE_Y)
    assert flat.marks().declared == ("cutg1",)
    assert "cutg1" in flat.marks().cut


def test_the_regions_of_an_expression_no_axis_shows_are_named_on_the_line(flat: Workbench) -> None:
    """A reader looking at ``x`` is told that the two regions are two windows of ``y``."""
    assert flat.marked_elsewhere == ()
    flat.add_band("y", 1.0, 3.0)
    flat.add_band("y", 4.0, 5.0)
    assert flat.marked_elsewhere == ()
    flat.show("x")
    assert flat.marked_elsewhere == ("y",)
    assert flat.marks().count == 2


def test_the_bands_of_an_expression_no_axis_shows_are_counted_apart(flat: Workbench) -> None:
    """Two windows of ``y`` are two side bands of ``y``, drawn over a picture of ``x``."""
    flat.show("y:x")  # a band of ``y`` is marked on a picture that has a ``y`` axis
    flat.add_band("y", 1.0, 2.0)
    flat.add_band("y", 3.0, 4.0)
    assert [one.low for one in flat.bands_up] == [1.0, 3.0]
    flat.add_band("x", 5.0, 6.0)
    flat.show("x")  # and drawn over a picture of ``x`` alone they are windows of a column that
    assert flat.bands_up == ()  # is on no axis of it
    assert [one.low for one in flat.bands_elsewhere] == [1.0, 3.0]
    assert [one.low for one in flat.bands_across] == [5.0]


def test_the_windows_of_each_axis_are_read_apart(flat: Workbench) -> None:
    """Which scale a band was dragged along says which column its ends are ends of."""
    flat.show("y:x")
    flat.add_band("x", 1.0, 2.0)
    flat.add_band("y", 3.0, 4.0)
    assert [one.name for one in flat.bands_across] == ["band 1"]
    assert [one.name for one in flat.bands_up] == ["band 2"]
    assert [one.low for one in flat.bands_up] == [3.0]


def test_a_reading_with_no_picture_at_all_is_an_empty_one(plane: pathlib.Path) -> None:
    """Nothing drawn is nothing counted, and no refusal: the line is simply not there."""
    empty = Workbench()
    empty.open(plane)
    assert empty.marks() == Marks(0, 0, "")
    assert empty.bands_across == () and empty.bands_up == ()
    assert empty.marked_elsewhere == ()


def test_a_polygon_s_cut_reads_back_through_the_viewer_that_holds_its_name(flat: Workbench) -> None:
    """``cutg1`` is a name a selection may write here exactly as it is in ROOT."""
    flat.add_shape("polygon", SQUARE_X, SQUARE_Y)
    assert flat.viewer.polygons == {"cutg1": _shapes.text_of(flat.shapes[0])}
    kept = flat.viewer.values(["x", "y"], cut=flat.region_cut)
    assert len(kept["x"]) == SQUARED
    flat.rename_region("cutg1", "the square")
    assert list(flat.viewer.polygons) == ["the_square"]
    assert flat.region_cut == "(the_square)"
    assert len(flat.viewer.values(["x", "y"], cut=flat.region_cut)["x"]) == SQUARED
    flat.remove_region("the square")
    assert flat.viewer.polygons == {}


def test_keep_only_these_keeps_the_shapes_cut_as_an_ordinary_cut(flat: Workbench) -> None:
    """The region line's three buttons, on shapes: one cut, kept by a name that says what it is."""
    flat.add_shape("rectangle", BOX[0], BOX[1])
    flat.add_shape("polygon", SQUARE_X, SQUARE_Y)
    assert flat.keep_regions("only") == "y:x regions"
    assert flat.keep_regions("out") == "y:x outside the regions"
    kept = {one.name: one.expression for one in flat.viewer.cuts}
    assert kept["y:x regions"] == flat.region_cut
    assert kept["y:x outside the regions"] == f"!({flat.region_cut})"
    assert flat.keep_regions("between") is None
    assert "needs two of them" in flat.messages[-1]


def test_between_two_bands_is_the_window_a_signal_would_be_in(flat: Workbench) -> None:
    """Two regions across the picture bound one gap, and that gap is the signal window."""
    flat.add_band("x", 0.0, 1.0)
    flat.add_band("x", 3.0, 4.0)
    assert flat.keep_regions("between") == "y:x between the regions"
    kept = {one.name: one.expression for one in flat.viewer.cuts}
    assert kept["y:x between the regions"] == "(1 <= x && x < 3)"


def test_a_picture_of_shapes_is_saved_in_the_session_and_read_back(
    flat: Workbench, tmp_path: pathlib.Path,
) -> None:  # fmt: skip
    """A session is what a window did: a rectangle marked yesterday is a rectangle today."""
    flat.add_shape("rectangle", BOX[0], BOX[1])
    flat.add_shape("polygon", SQUARE_X, SQUARE_Y)
    saved = flat.save_session(tmp_path / "session.json")
    reopened = Workbench()
    reopened.open_session(saved)
    assert reopened.show("y:x").cells is not None
    assert [(one.name, one.kind, one.x) for one in reopened.shapes] == [
        ("shape 1", "rectangle", (1.5, 3.5)), ("cutg1", "polygon", SQUARE_X),
    ]  # fmt: skip
    assert reopened.region_entries() == flat.region_entries()
    assert reopened.viewer.polygons == {"cutg1": _shapes.text_of(flat.shapes[1])}


def test_a_session_written_before_shapes_existed_still_opens(flat: Workbench) -> None:
    """A session with no ``shapes`` key at all is a session of regions, and reads back as one."""
    old = {"file": flat.viewer.session.file, "tree": "t", "cuts": [], "steps": []}
    held = Session.from_json(json.dumps(old))
    assert held.shapes == {} and held.regions == {}


def test_a_shape_of_a_renamed_polygon_is_written_into_the_macro_by_its_new_name(
    flat: Workbench,
) -> None:
    """The macro declares a ``TCutG`` under the name the cut writes, whatever the label says."""
    flat.add_shape("polygon", SQUARE_X, SQUARE_Y)
    flat.rename_region("cutg1", "the square")
    text = flat.macro("cuts")
    assert 'TCutG *the_square = new TCutG("the_square", 5);' in text
    assert 'the_square->SetVarX("x");' in text and 'the_square->SetPoint(4, 0.9, 0.9);' in text





# -- the cells the polygon is asked about, and the regions of another picture -------------------


def _by_cells(one: MarkedShape, across: np.ndarray, up: np.ndarray) -> np.ndarray:
    """The same polygon asked a cell at a time: the road a kept pair of columns is counted by."""
    from xrdroot.gui.bench._columns import cells_of

    grid = cells_of(across, up)
    assert grid is not None
    corners_x = np.asarray(one.x, dtype=float)
    corners_y = np.asarray(one.y, dtype=float)
    table = _shapes._table(corners_x, corners_y, grid)
    return _shapes._gridded(corners_x, corners_y, across, up, grid, table)


def _on_every_edge(corners_x: tuple[float, ...], corners_y: tuple[float, ...]) -> tuple[Any, Any]:
    """Points on each corner, each edge's middle, and one step either way from both."""
    across, up = [], []
    for i, (x, y) in enumerate(zip(corners_x, corners_y, strict=True)):
        j = (i + 1) % len(corners_x)
        for part in (0.0, 0.5, 1.0):
            one_x = x + (corners_x[j] - x) * part
            one_y = y + (corners_y[j] - y) * part
            across += [one_x, np.nextafter(one_x, np.inf), one_x]
            up += [one_y, one_y, np.nextafter(one_y, -np.inf)]
    return np.array(across), np.array(up)


def test_the_cell_by_cell_road_answers_what_the_point_by_point_road_answers() -> None:
    """A cell the boundary misses is decided once; the answer is still the crossing count's own.

    The points are put on the polygon itself - on every corner and the middle of every side, and
    one step either side of each in the last bit a double has - so a cell marked certain that was
    not, or a margin a hair too small, shows up as an entry on the wrong side of an edge.
    """
    for corners in (
        (tuple(SQUARE_X), tuple(SQUARE_Y)),
        ((0.0, 1.0, 1.0, 0.0, 0.0, 0.5), (0.0, 0.0, 1.0, 1.0, 0.5, 0.5)),
        (tuple(1.0 + 0.4 * np.cos(np.linspace(0, 6.0, 9))),
         tuple(1.0 + 0.9 * np.sin(np.linspace(0, 6.0, 9)))),
    ):
        box_x, box_y = _on_every_edge(corners[0], corners[1])
        rng = np.random.default_rng(len(corners[0]))
        across = np.concatenate([box_x, rng.random(4000) * 4.0 - 1.5])  # the shape, and past it
        up = np.concatenate([box_y, rng.random(4000) * 4.0 - 1.5])
        polygon = MarkedShape("cutg1", _shapes.POLYGON, "x", "y", corners[0], corners[1])
        assert np.array_equal(_shapes.inside(polygon, across, up), _by_cells(polygon, across, up))


def test_a_polygon_with_a_corner_written_twice_has_a_side_of_no_length() -> None:
    """A repeated corner is no side at all, and no cell is uncertain for a side not there."""
    corners_x = (0.0, 1.0, 1.0, 0.0, 0.0)
    corners_y = (0.0, 0.0, 1.0, 1.0, 0.0)
    polygon = MarkedShape("cutg1", _shapes.POLYGON, "x", "y", corners_x, corners_y)
    across = np.linspace(-0.5, 1.5, 500)
    up = np.linspace(-0.5, 1.5, 500)
    assert np.array_equal(_shapes.inside(polygon, across, up), _by_cells(polygon, across, up))


def test_a_polygon_reaching_past_the_entries_marks_the_cells_it_reaches_over() -> None:
    """A shape drawn from outside the frame to outside it is still counted where the entries are."""
    across = np.linspace(0.0, 1.0, 400)
    up = np.linspace(0.0, 1.0, 400)
    polygon = MarkedShape("cutg1", _shapes.POLYGON, "x", "y",
                          (-9.0, 9.0, 9.0, -9.0), (-9.0, -9.0, 9.0, 9.0))  # fmt: skip
    inside = _by_cells(polygon, across, up)
    assert inside.all()  # every entry is inside a box that holds the whole picture
    assert np.array_equal(_shapes.inside(polygon, across, up), inside)


def test_a_rectangle_marked_on_another_pair_follows_the_picture_as_its_entries(
    flat: Workbench,
) -> None:
    """A shape is a region of its two columns: drawn as one of them, its entries are over the plot.

    The rectangle holds three of the nine entries of the plane and the band of ``y`` holds four,
    the three among them; drawn on ``x`` alone the picture has neither axis of the shape, and the
    four entries are what the region line says and what is drawn over the bars in amber.
    """
    flat.add_shape("rectangle", BOX[0], BOX[1])
    flat.add_band("y", 1.0, 3.0)
    drawn = flat.show("x")
    assert flat.shapes == ()  # not drawn as a shape: a picture of one axis has no two to be on
    assert "(1.5 <= x && x < 3.5 && 1 <= y && y < 3)" in flat.region_cut
    assert flat.region_entries() == 4 and _cut_count(flat, flat.region_cut) == 4
    amber = [one for one in drawn.bars if one.style == "regions"]
    assert len(amber) == 1 and int(amber[0].values.sum()) == 4


def test_the_shapes_of_another_picture_are_read_with_this_one_in_one_pass(flat: Workbench) -> None:
    """One pass over the file holds the picture's column and the two the shapes were drawn on."""
    flat.add_shape("rectangle", BOX[0], BOX[1])
    flat.add_shape("polygon", SQUARE_X, SQUARE_Y)
    reads = _counting(flat)
    flat.show("x")
    together = [list(one[0]) for one in reads if "y" in one[0]]
    assert together == [["x", "y"]]  # the picture's column and the shape's two, in one read
    counted = flat.region_entries()
    assert flat.region_entries() == counted  # and not one more read for the count
    assert len([one for one in reads if "y" in one[0]]) == 1
    assert "cutg1" in flat.region_cut and flat.region_cut.count("||") >= 1
    assert counted == _cut_count(flat, flat.region_cut)


def test_a_shape_of_another_picture_is_not_drawn_as_its_outline(flat: Workbench) -> None:
    """Its two expressions are not this picture's axes: it is carried as entries, not drawn."""
    flat.add_shape("rectangle", BOX[0], BOX[1])
    assert [one.label for one in flat.plot_data.shapes] == ["shape 1"]
    drawn = flat.show("x")
    assert drawn.shapes == () and flat.plot_data.margins is None


def test_the_cells_a_polygon_is_counted_in_are_worked_out_with_the_read(
    flat: Workbench,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The grid is a reading of the entries, so it is paid for once with them and never again.

    Ten million points put into cells is a pass over the picture, and a count that had to make
    them would be the one thing on the drag's road a second count does not pay for - which is
    exactly the thing the tenth of a second the note gives a drag cannot afford. So the count is
    checked here to find its cells already worked out, and to make none of its own.
    """
    from xrdroot.gui.bench import _columns

    flat.add_shape("polygon", SQUARE_X, SQUARE_Y)
    assert flat.region_entries() == SQUARED
    made: list[object] = []
    cells, counted = _columns.cells_of, _shapes.count

    def watched(*args: object) -> object:
        """The same cells, counted as the calls that make them."""
        made.append(args)
        return cells(*args)

    def recorded(kept: Any, pairs: Any, shapes: Any) -> int:
        """The count, saying what the cells were when it was asked."""
        assert dict(kept.gridded) == {("x", "y"): kept.grid("x", "y")}
        assert kept.grid("x", "y") is not None
        return counted(kept, pairs, shapes)

    monkeypatch.setattr(_columns, "cells_of", watched)
    monkeypatch.setattr(_shapes, "count", recorded)
    assert flat.region_entries() == SQUARED
    assert made == []  # the second count made no cells: it read the ones the read kept


def test_a_polygon_over_a_quarter_of_a_million_entries_costs_a_lookup() -> None:
    """Above :data:`_shapes.SPLIT` points the count is shared out and the cells answer for it.

    Both roads are taken here - the cells with the edges tested by hand, and the plain crossing
    count over every point - and they are one answer, which is what lets the fast one be the one a
    drag uses: the number beside the region line cannot depend on which road answered it.
    """
    from xrdroot.gui.bench._columns import cells_of

    size = 2 * _shapes.SPLIT
    rng = np.random.default_rng(5)
    across = rng.random(size)
    up = rng.random(size)
    grid = cells_of(across, up)
    assert grid is not None
    polygon = MarkedShape("cutg1", _shapes.POLYGON, "x", "y",
                          tuple(SQUARE_X), tuple(SQUARE_Y))  # fmt: skip
    by_cells = _shapes.inside(polygon, across, up, grid)
    by_points = _shapes.inside(polygon, across, up)
    assert np.array_equal(by_cells, by_points)
    assert 0 < int(np.count_nonzero(by_cells)) < size


def test_a_polygon_carried_from_another_picture_is_a_name_this_one_can_write(
    flat: Workbench,
) -> None:
    """``cutg1`` is the session's name, not the picture's: a region kept here reads back here."""
    flat.add_shape("polygon", SQUARE_X, SQUARE_Y)
    assert flat.viewer.polygons == {"cutg1": _shapes.text_of(flat.shapes[0])}
    flat.show("x")
    assert list(flat.viewer.polygons) == ["cutg1"]  # still a name this picture may write
    assert flat.keep_regions("only") == "x regions"
    assert len(flat.viewer.values(["x"], cut=flat.region_cut)["x"]) == SQUARED


def test_escape_clears_the_regions_a_picture_is_showing_and_not_half_of_them(
    flat: Workbench,
) -> None:
    """A reader looking at the lifetime sees four regions; Escape means the four of them."""
    flat.add_shape("rectangle", BOX[0], BOX[1])
    flat.add_band("x", 0.0, 1.0)
    flat.show("x")
    assert flat.region_entries() == 5  # the band's two entries and the rectangle's three
    assert "1.5 <= x && x < 3.5" in flat.region_cut  # the rectangle, carried from ``y:x``
    flat.clear_regions()
    assert flat.region_cut == "" and flat.region_entries() == 0
    assert not any(made for made in flat.viewer.session.shapes.values())
    flat.undo()  # one Escape, one undo, and the whole picture is back
    assert flat.region_entries() == 5 and "1.5 <= x && x < 3.5" in flat.region_cut
