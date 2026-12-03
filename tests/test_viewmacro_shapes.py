"""A session's shapes written as the ROOT macro that replays them.

An ellipse and a rectangle are plain formulas, so the macro writes them as the text of the cut and
nothing else; a polygon is ROOT's own ``TCutG``, and a macro that named one without declaring it
would not compile. What is checked here is that the declaration comes before the first selection
that names it, that it is built point by point with its two variables set, and that the name in
the cut and the name of the object declared are one name.
"""

from __future__ import annotations

import re

from xrdroot.gui.bench import _shapes
from xrdroot.viewmacro import macro_text
from xrdroot.viewsession import MarkedRegion, MarkedShape, NamedCut, Session

#: A polygon a reader clicked: the four corners of a box, in the order they were clicked.
CORNERS_X = (5300.0, 5420.0, 5420.0, 5300.0)
CORNERS_Y = (0.5, 0.5, 3.0, 3.0)


def _session(*shapes: MarkedShape, cuts: list[NamedCut] | None = None) -> Session:
    """One session on one tree: the shapes a reader marked, and the cut *Keep only these* kept.

    The cut is kept by default because that is what makes the shapes reach the macro at all: a
    rectangle is not a step of the analysis, it is a condition of the selection the analysis was
    made under, and the macro writes it where it writes that selection.
    """
    kept = [NamedCut("regions", _shapes.region_cut((), shapes))] if cuts is None else cuts
    return Session(
        file="data.root",
        tree="dataNTuple",
        cuts=kept,
        shapes={"time:mass": list(shapes)},
    )


def _polygon(name: str = "cutg1") -> MarkedShape:
    """The polygon those corners are, as a session keeps one."""
    return MarkedShape(name, _shapes.POLYGON, "mass", "time", CORNERS_X, CORNERS_Y)


def test_a_polygon_is_declared_point_by_point_with_the_variables_it_is_read_by() -> None:
    """``TCutG *cutg1 = new TCutG("cutg1", 5)``, its two variables, then every corner."""
    text = macro_text(_session(_polygon()), "cuts")
    assert 'TCutG *cutg1 = new TCutG("cutg1", 5);' in text
    assert 'cutg1->SetVarX("mass");' in text and 'cutg1->SetVarY("time");' in text
    for at, (x, y) in enumerate([*zip(CORNERS_X, CORNERS_Y, strict=True), (CORNERS_X[0],
                                                                       CORNERS_Y[0])]):  # fmt: skip
        assert f"cutg1->SetPoint({at}, {x}, {y});" in text


def test_the_polygon_is_declared_before_the_first_selection_that_names_it() -> None:
    """A name that arrives after its selection is a macro that does not compile."""
    text = macro_text(_session(_polygon()), "cuts")
    assert text.index("TCutG *cutg1") < text.index("GetEntries")


def test_a_rectangle_and_an_ellipse_are_formulas_and_get_no_cutg_at_all() -> None:
    """Only a polygon is a graphical cut: the other two are read by ROOT as the text they are."""
    box = MarkedShape("shape 1", _shapes.RECTANGLE, "mass", "time", (5300.0, 5420.0), (0.5, 3.0))
    round_one = MarkedShape("shape 2", _shapes.ELLIPSE, "mass", "time", (5300.0, 5420.0),
                            (0.5, 3.0))  # fmt: skip
    text = macro_text(_session(box, round_one), "cuts")
    assert "TCutG" not in text
    assert "5300 <= mass && mass < 5420 && 0.5 <= time && time < 3" in text
    assert "pow((mass-5360)/60, 2) + pow((time-1.75)/1.25, 2) < 1" in text


def test_a_region_of_one_axis_is_still_written_as_its_own_range() -> None:
    """A band of a picture of two expressions is a region of one column, and writes that range."""
    session = _session(cuts=[NamedCut("mass band", "(5203 <= mass && mass < 5318)")])
    session.regions = {"mass": [MarkedRegion("band 1", 5203.0, 5318.0)]}
    text = macro_text(session, "cuts")
    kept = re.search(r"const char \*cuts\[\] = \{([^}]*)\}", text)
    assert kept is not None and kept.group(1) == '"(5203 <= mass && mass < 5318)"'
    assert "TCutG" not in text  # a band of one axis is a range and needs no graphical cut


def test_a_polygon_s_label_becomes_the_name_its_cut_can_write() -> None:
    """A name written by a person may hold a space; a selection and a C++ object may not."""
    text = macro_text(_session(_polygon("the low band")), "cuts")
    assert "TCutG *the_low_band" in text and 'SetVarX("mass")' in text
    assert _shapes.identifier("the low band") == "the_low_band"
    # The two spellings of the rule live in two components; a name is not a place to differ.
    from xrdroot.viewmacro import _cut_identifier

    for name in ("the low band", "2nd cut", "  ", "cutg1", "a-b_c"):
        assert _cut_identifier(name) == _shapes.identifier(name)


def test_a_session_of_shapes_replays_the_same_polygon_it_was_saved_with() -> None:
    """A session reopened from a file writes the same macro, polygon and all."""
    saved = _session(_polygon()).to_json()
    assert macro_text(Session.from_json(saved), "cuts") == macro_text(_session(_polygon()), "cuts")
