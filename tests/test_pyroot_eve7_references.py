"""ROOT 7's event display against ROOT 6.40's own: what is printed, and every element made."""

from __future__ import annotations

import json
import platform
from types import SimpleNamespace

import pytest

import eve7refs
import xrdroot.pyroot as ROOT
from geomsupport import geometry_session as _geometry_session  # noqa: F401
from xrdroot.pyroot.eve7.element import MANAGER

#: The macros that build a scene, whose elements are compared one by one.
SCENES = (
    "collections", "cuts", "digits", "elements", "geotop", "oddments", "texts", "textures",
    "towers", "tracks",
)  # fmt: skip
#: Those that print what they ask.
PRINTED = (
    "bars", "box_corners", "compound_colours", "compounds", "cut_offs", "display", "extracts",
    "geometry", "geometry_asked", "geometry_keep", "geometry_phy", "geometry_phz",
    "geometry_sea", "geometry_view", "geometry_view2", "least_share", "limits", "marks",
    "objects", "paths", "pick_rules", "picks", "placements", "points_projected", "projections",
    "remainder", "removal", "sets", "setters", "shares", "stepping", "towers_asked",
    "tracks_made", "tree", "vectors",
)  # fmt: skip
#: Those whose triangles on a plane GLU finds in another order.
UNORDERED = {"elements": ("ball [P]", "rings [P]"), "oddments": ("part polycone [P]",)}
#: Shapes one of which was cut by another along faces that touch. Which of two such faces is
#: kept, and so how many corners there are, hangs on the last bit of a sine or a cosine, where
#: glibc's are not those of the Mac ROOT ran on: elsewhere they are asked which box they fill.
CUT = {} if platform.system() == "Darwin" else {
    "cuts": ("k6", "k7", "k9", "k10"), "elements": ("cut",)}  # fmt: skip


@pytest.fixture(autouse=True)
def _a_display_of_its_own():
    """Each macro makes the one display there is, which ROOT's program ends with."""
    MANAGER.clear()
    yield
    MANAGER.clear()
    ROOT.TColor.SetColorThreshold(-1)


def _lines_differ(name, text):
    """Where the two outputs differ, but for how long anything took."""
    theirs, ours = ([line for line in lines if " time: " not in line]
                    for lines in (eve7refs.printed(name), text.splitlines()))  # fmt: skip
    found = [(a, b) for a, b in zip(theirs, ours, strict=False)
             if eve7refs.line_differs(a, b, name == "projections")]
    return found + ([(len(theirs), len(ours))] if len(theirs) != len(ours) else [])


#: ROOT's own were made on an arm64 Mac, whose compiler fuses a multiplication and an addition:
#: which of two faces that touch is cut hangs on the last bit of a coordinate.
pytestmark = pytest.mark.usefixtures("fused")


@pytest.mark.parametrize("name", SCENES)
def test_the_elements_of_a_scene_are_those_root_makes(name, capsys):
    eve7refs.run(name)
    assert _lines_differ(name, capsys.readouterr().out) == []
    assert eve7refs.scene_differs(name, UNORDERED.get(name, ()), CUT.get(name, ())) == []


def test_a_cut_shape_fills_the_box_roots_does_whichever_faces_were_kept():
    """What is asked of one on a machine whose sines are not ROOT's, asked of it on every one."""
    eve7refs.run("cuts")
    assert eve7refs.scene_differs("cuts", cut=("k6", "k7", "k9", "k10")) == []
    drawn = SimpleNamespace(matrix=[], vertices=[0, 0, 0, 1, 1, 2])
    assert eve7refs._fill_differs([[], [0, 0, 0, 1, 1, 2.1]], drawn) == ["the box it fills"]
    assert eve7refs._fill_differs([[1.0], [0, 0, 0, 1, 1, 2]], drawn) == ["where it is"]


@pytest.mark.parametrize("name", PRINTED)
def test_what_a_macro_is_answered_is_what_root_answers(name, capsys):
    eve7refs.run(name)
    assert _lines_differ(name, capsys.readouterr().out) == []


def test_a_canvas_is_told_as_root_tells_it_but_for_its_colours(capsys):
    """ROOT sends every colour there is with a canvas, and writes a graph's option in lower
    case; the rest of it - the line, the text, the graph, the stack of histograms - is equal."""
    eve7refs.run("canvas")
    root, ours = (json.loads(t) for t in (eve7refs.printed("canvas")[0], capsys.readouterr().out))
    for held, count in (("arr", 6), ("opt", 6)):
        assert len(root["fPrimitives"][held]) == count
        root["fPrimitives"][held] = root["fPrimitives"][held][:4]
    ours["fPrimitives"]["opt"][2] = ours["fPrimitives"]["opt"][2].lower()
    assert eve7refs.told_apart(root, ours) == []
