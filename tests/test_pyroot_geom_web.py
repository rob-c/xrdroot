"""A geometry told to a web page where no macro compared with ROOT's own run goes: what is
refused, and what is asked of a description a second time."""

import json

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.geom.description import Description, Entry, WrongChild
from xrdroot.pyroot.core.told import Told, told


@pytest.fixture
def geometry():
    made = ROOT.TGeoManager("g", "g")
    vacuum = ROOT.TGeoMedium("v", 1, ROOT.TGeoMaterial("v", 0, 0, 0))
    top, one = made.MakeBox("top", vacuum, 9, 9, 9), made.MakeBox("one", vacuum, 1, 2, 3)
    made.SetTopVolume(top)
    top.AddNode(one, 1, ROOT.TGeoTranslation(4, 0, 0))
    made.CloseGeometry()
    return made


def test_a_method_the_description_has_not_is_refused_by_its_name():
    made = ROOT.RGeomDescription()
    with pytest.raises(UnsupportedFeatureError, match="RGeomDescription::SaveEverything is not"):
        made.SaveEverything()
    assert not hasattr(made, "_repr_html_")


def test_a_drawing_of_a_node_there_is_not_is_none(geometry):
    """ROOT reads past the end of its list of nodes."""
    made = ROOT.RGeomDescription()
    made.Build(geometry)
    out = [""]
    assert not made.ProduceDrawingFor(100, out)
    assert out == ["NO"]


def test_limits_are_new_once_and_have_to_be_all_there(geometry):
    made = ROOT.RGeomDescription()
    made.Build(geometry)
    limits = {**vars(made.config), "vislevel": 2}
    assert made.ChangeConfiguration(json.dumps(limits))
    assert not made.ChangeConfiguration(json.dumps(limits))
    assert made.GetVisLevel() == 2
    with pytest.raises(UnsupportedFeatureError, match="without its drawopt is not supported"):
        made.ChangeConfiguration(json.dumps({k: v for k, v in limits.items() if k != "drawopt"}))


def test_a_page_that_asks_for_nothing_is_sent_every_node(geometry):
    made = ROOT.RGeomDescription()
    made.Build(geometry)
    assert str(made.ProcessBrowserRequest()).startswith("DESCR:")
    asked = {"path": ["top_1"], "first": 0, "number": 10, "sort": "", "reverse": False,
             "hidden": False, "reload": False, "regex": ""}  # fmt: skip
    assert '"one_1"' in str(made.ProcessBrowserRequest(json.dumps(asked)))


def test_a_viewer_is_a_description_and_a_page_nobody_sees(geometry):
    bare, viewer = ROOT.RGeomViewer(), ROOT.RGeomViewer(geometry)
    assert not bare.Description().IsBuild()
    assert viewer.Description().GetNumNodes() == 2
    with pytest.raises(UnsupportedFeatureError, match="TGeoVolume::Draw draws the geometry in a"):
        viewer.SaveImage("picture.png")
    with pytest.raises(UnsupportedFeatureError, match="TGeoManager::Export writes it to a ROOT"):
        viewer.SaveAsMacro("macro.C")
    hierarchy = ROOT.RGeomHierarchy(viewer.Description())
    assert hierarchy.Description() is viewer.Description()
    hierarchy.Show()


def test_a_tree_of_no_nodes_has_no_places_and_no_ways():
    nothing = Description([])
    assert list(nothing.places(3)) == []
    assert nothing.way_by_names(["top"]) is None
    one = Description([Entry(0, "top")])
    with pytest.raises(WrongChild, match="Wrong child index 3 of node 0"):
        one.numbers([3])


def test_what_is_told_shows_its_members_and_a_class_nothing_describes_is_refused():
    assert repr(Told("TThing", {"fA": 1, "fB": 2})) == "<TThing told: fA, fB>"
    assert told()([1, ("text", 2.5)]) == [1, ["text", 2.5]]
    with pytest.raises(UnsupportedFeatureError, match="the JSON of a TNothingKnown is not"):
        told()(_Handed("TNothingKnown", {"fA": 1}))
    array = told()(_Handed("TObjArray", [3, 4]))
    assert array.members == {"name": "TObjArray", "arr": [3, 4]}


class _Handed:
    """What the writer of files is handed for an object of a class."""

    def __init__(self, classname, members):
        self.classname, self.members = classname, members


def test_a_null_geometry_builds_nothing_and_leaves_the_limits_a_caller_set(geometry):
    """``Build((TGeoVolume *)nullptr)``: ROOT's ``nullptr`` arrives as the translator's null of
    its class, which is neither ``None`` nor a volume, and describes no node at all."""
    from xrdroot.pycxx.runtime.objects import null_of

    made = ROOT.RGeomDescription()
    made.Build(geometry)
    assert made.GetNumNodes() == 2
    made.SetVisLevel(7)
    made.SetMaxVisNodes(70)
    made.SetNSegments(9)
    made.Build(null_of("TGeoVolume"))
    assert not made.IsBuild()
    assert (made.GetVisLevel(), made.GetMaxVisNodes(), made.GetNSegments()) == (7, 70, 9)
    made.Build(geometry)
    made.Build(null_of("TGeoManager"))
    assert not made.IsBuild()
