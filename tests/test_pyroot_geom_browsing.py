"""A geometry in the browser, as ROOT's ``Browse`` methods lay it out, and ROOT 6.40's colours.

``TGeoManager::Browse`` lists the materials, media and transformations, the
master and top volumes with a checkbox each, and the top node, and connects the
browser's checkboxes to ``SetVisibility``; a volume lists its daughters' volumes,
titled by what they are; a node its daughter nodes. ``DefaultColors`` colours each
volume by ``TGeoColorScheme``: by the kind of material its name says, else by its
atomic number, gases made see-through.
"""

from __future__ import annotations

from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from geomsupport import DATA, geometry_session  # noqa: F401
from xrdroot.pyroot.geom import colorscheme
from xrdroot.pyroot.geom.colorscheme import EGeoColorSet, TGeoColorScheme, material_kind
from xrdroot.pyroot.graphics import mimes, rootbrowser


class Recorder:
    """A browser keeping what it is given: the object, the name and the checkbox."""

    def __init__(self) -> None:
        self.added: list[tuple[Any, str, int]] = []

    def Add(self, obj: Any, name: Any = None, check: int = -1) -> None:
        self.added.append((obj, str(name) if name else obj.GetName(), int(check)))


def _quiet() -> None:
    ROOT.TGeoManager.SetVerboseLevel(0)


def _world() -> dict[str, Any]:
    """A world holding a box of two tubes, a divided tube's place, and an assembly."""
    _quiet()
    geom = ROOT.TGeoManager("world", "a small world")
    iron = ROOT.TGeoMedium("Iron", 1, ROOT.TGeoMaterial("Iron", 55.85, 26, 7.87))
    top = geom.MakeBox("TOP", iron, 100, 100, 100)
    geom.SetTopVolume(top)
    box = geom.MakeBox("BOX", iron, 50, 50, 50)
    tube = geom.MakeTube("TUBE", iron, 0, 5, 10)
    group = ROOT.TGeoVolumeAssembly("GROUP")
    box.AddNode(tube, 1, ROOT.TGeoTranslation(10, 0, 0))
    box.AddNode(tube, 2, ROOT.TGeoTranslation(-10, 0, 0))
    group.AddNode(tube, 3)
    top.AddNode(box, 1)
    top.AddNode(group, 1, ROOT.TGeoTranslation(0, 80, 0))
    geom.CloseGeometry()
    return {"geom": geom, "top": top, "box": box, "tube": tube, "group": group}


def test_a_geometry_lists_its_tables_its_volumes_with_checkboxes_and_its_top_node() -> None:
    made = _world()
    shown = Recorder()
    made["geom"].Browse(shown)
    named = [(name, check) for _obj, name, check in shown.added]
    assert named == [("Materials", -1), ("Media", -1), ("Local transformations", -1),
                     ("Master Volume", 1), ("Top Volume", 1), ("TOP_1", -1)]  # fmt: skip
    assert shown.added[5][0] is made["geom"].GetTopNode()
    assert made["geom"].GetTopNode() is made["geom"].GetTopNode()  # made once
    assert made["geom"].IsFolder()
    made["geom"].Browse(None)  # nothing to browse into: nothing done


def test_a_geometry_with_no_top_has_no_top_node_to_list() -> None:
    _quiet()
    geom = ROOT.TGeoManager("bare", "no top")
    shown = Recorder()
    geom.Browse(shown)
    assert geom.GetTopNode() is None
    assert [name for _obj, name, _check in shown.added] == ["Materials", "Media",
                                                             "Local transformations"]


def test_a_volume_lists_its_daughters_volumes_titled_as_root_titles_them() -> None:
    made = _world()
    made["box"].SetTitle("a titled box")  # titled daughters are retitled; untitled ones kept
    made["group"].SetTitle("a titled group")
    shown = Recorder()
    made["top"].Browse(shown)
    assert [(obj.GetName(), check) for obj, _name, check in shown.added] == [("BOX", 1),
                                                                             ("GROUP", 0)]
    assert not made["group"].IsVisible()  # an assembly has nothing of its own to be seen
    assert made["box"].GetTitle() == "Volume with TGeoBBox shape having 2 daughter(s)"
    first = made["box"].GetNode(0)
    assert made["box"].FindNode(first.GetName()) is first and made["box"].FindNode("no") is None
    assert made["group"].GetTitle() == "Assembly with 1 daughter(s)"
    assert made["top"].IsFolder() and made["tube"].IsFolder()  # a volume always opens
    made["top"].Browse(None)


def test_a_divided_volume_is_titled_by_its_slices() -> None:
    made = _world()
    made["tube"].SetTitle("divided")
    made["tube"].SetFinder(ROOT.TGeoPatternCylPhi(made["tube"], 6))
    made["box"].Browse(Recorder())
    assert made["tube"].GetTitle() == "Volume having TGeoTube shape divided in 0 CylPhi slices"


def test_a_hidden_daughter_is_listed_with_its_checkbox_clear() -> None:
    made = _world()
    made["tube"].SetVisibility(False)
    shown = Recorder()
    made["box"].Browse(shown)
    assert [check for _obj, _name, check in shown.added] == [0, 0]


def test_a_node_lists_its_daughter_nodes_and_opens_only_when_it_has_some() -> None:
    made = _world()
    node = made["top"].GetNode(0)
    shown = Recorder()
    node.Browse(shown)
    assert [(name, check) for _obj, name, check in shown.added] == [("TUBE_1", 1), ("TUBE_2", 1)]
    assert node.IsFolder()
    assert not made["box"].GetNode(0).IsFolder()
    node.Browse(None)


def test_a_browsers_checkbox_hides_and_shows_a_volume_through_the_geometry() -> None:
    made = _world()
    made["geom"].Browse(Recorder())  # which connects the checkboxes
    told: list[Any] = []

    class Listener:
        def changed(self, geometry: Any) -> None:
            told.append(geometry)

    listener = Listener()
    from xrdroot.pyroot.geom.manager import on_modified

    on_modified(listener.changed)
    on_modified(listener.changed)  # once, however often
    browser = rootbrowser.TRootBrowser.__new__(rootbrowser.TRootBrowser)
    browser.signals = {"Checked": []}
    browser.Checked(made["box"], False)
    assert not made["box"].IsVisible() and told == [made["geom"]]
    browser.Checked(made["top"].GetNode(0), True)
    assert made["box"].IsVisible()
    browser.Checked(ROOT.TNamed("n", "t"), False)  # not a volume or node: left alone
    assert len(told) == 2


def test_a_geometry_connected_twice_hears_a_checkbox_once() -> None:
    made = _world()
    made["geom"].Browse(Recorder())
    made["geom"].Browse(Recorder())
    held = rootbrowser.CLASS_SIGNALS["Checked"]
    assert sum(1 for each in held if each() == made["geom"].SetVisibility) == 1


def test_a_volumes_icon_is_its_shapes_name_and_a_plain_objects_is_its_classs() -> None:
    made = _world()
    assert made["tube"].GetIconName() == "TUBE"  # MakeTube names the shape for the volume
    unnamed = ROOT.TGeoVolume("U", ROOT.TGeoTube("", 0, 1, 1))  # as a file's shapes may be
    boxed = ROOT.TGeoVolume("B", ROOT.TGeoBBox("", 1, 1, 1))
    assert unnamed.GetIconName() == "TGeoTube"
    assert mimes.class_icon(mimes.icon_name(unnamed)) == "geotube"
    assert mimes.class_icon(mimes.icon_name(boxed)) == "geobox"
    assert ROOT.TGeoVolumeAssembly("A").GetIconName() == "TGeoShapeAssembly"
    assert mimes.icon_name(ROOT.TH1F("icon_h", "", 1, 0, 1)) == "TH1F"


def test_a_shape_with_a_name_of_its_own_is_iconned_by_that_name() -> None:
    _quiet()
    ROOT.TGeoManager("named", "named shape")
    volume = ROOT.TGeoVolume("V", ROOT.TGeoTube("TGeoCone", 0, 1, 1))
    assert volume.GetIconName() == "TGeoCone"


@pytest.mark.parametrize(("name", "kind"), [
    ("Vacuum", "vacuum"), ("AIR", "air"), ("ArgonCO2", "gas"), ("HMP_W", "tungsten"),
    ("Copper", "copper"), ("Al-2219", "aluminium"), ("Stainless Steel", "steel"),
    ("cast iron", "iron"), ("Iridium", None), ("G10", "fr4"), ("Carbon fibre", "carbonfibre"),
    ("Epoxy", "epoxy"), ("Borated PE", "boratedpe"), ("Kapton", "polyimide"),
    ("polyurethane", "polyurethane"), ("PVC", "pvc"), ("Polyethylene", "pe"),
    ("Nomex", "nomex"), ("Tyvek", "tyvek"), ("Foam", "foam"), ("Rohacell", "rohacell"),
    ("Quartz", "sio2"), ("AlN", "aln"), ("Ceramic", "ceramic"), ("Cables", "cables"),
    ("Thermal screen", "thermalscreen"), ("Silicon", None),
])  # fmt: skip
def test_a_materials_name_says_what_kind_of_material_it_is(name: str, kind: str | None) -> None:
    assert material_kind(ROOT.TNamed(name, "")) == kind


def test_no_material_is_no_kind() -> None:
    assert material_kind(None) is None


def test_a_volume_is_coloured_by_its_kind_else_by_its_atomic_number() -> None:
    _quiet()
    ROOT.TGeoManager("colours", "colours")
    scheme = TGeoColorScheme()
    copper = ROOT.TGeoVolume("CU", ROOT.TGeoBBox("cu", 1, 1, 1),
                             ROOT.TGeoMedium("Cu", 1, ROOT.TGeoMaterial("Copper", 63.5, 29, 8.96)))
    silicon = ROOT.TGeoVolume("SI", ROOT.TGeoBBox("si", 1, 1, 1),
                              ROOT.TGeoMedium("Si", 2, ROOT.TGeoMaterial("Silicon", 28, 14, 2.33)))
    assert _rgb(scheme.Color(copper)) == (184, 115, 51)
    assert _rgb(scheme.Color(silicon)) == (40, 85, 170)  # Z 14
    assert scheme.Transparency(copper) == -1
    assert scheme.Color(None) == -1 and scheme.Transparency(None) == -1
    bare = ROOT.TGeoVolume("BARE", ROOT.TGeoBBox("bare", 1, 1, 1))
    assert scheme.Color(bare) == -1 and scheme.Transparency(bare) == -1


def _rgb(index: int) -> tuple[int, int, int]:
    colour = ROOT.gROOT.GetColor(index)
    return tuple(round(255 * c) for c in (colour.GetRed(), colour.GetGreen(), colour.GetBlue()))


@pytest.mark.parametrize(("z", "natural", "flashy", "contrast"), [
    (0, 921, 921, 921), (1, 922, (120, 220, 255), (30, 30, 30)), (29, (184, 115, 51),
    (255, 170, 60), (110, 45, 10)), (200, (80, 85, 90), (255, 160, 220), (60, 50, 70)),
])  # fmt: skip
def test_an_atomic_number_is_coloured_by_its_band_in_each_set(z: int, natural: Any,
                                                             flashy: Any, contrast: Any) -> None:
    scheme = TGeoColorScheme()
    for chosen, wanted in ((EGeoColorSet.kNatural, natural), (EGeoColorSet.kFlashy, flashy),
                           (EGeoColorSet.kHighContrast, contrast)):  # fmt: skip
        found = scheme.ColorForZ(z, chosen)
        assert (found if isinstance(wanted, int) else _rgb(found)) == wanted


def test_a_programs_hooks_are_asked_first_and_a_refusal_leaves_the_rules() -> None:
    _quiet()
    ROOT.TGeoManager("hooks", "hooks")
    scheme = TGeoColorScheme(EGeoColorSet.kFlashy)
    gas = ROOT.TGeoVolume("GAS", ROOT.TGeoBBox("gas", 1, 1, 1),
                          ROOT.TGeoMedium("Gas", 1, ROOT.TGeoMaterial("Argon", 40, 18, 0.002)))
    scheme.SetColorHook(lambda volume: 7 if volume.GetName() == "GAS" else -1)
    scheme.SetTransparencyHook(lambda volume: 150)
    scheme.SetZFallbackHook(lambda z, chosen: 3)
    assert (scheme.Color(gas), scheme.Transparency(gas), scheme.ColorForZ(5, 0)) == (7, 100, 3)
    scheme.SetColorHook(lambda volume: -1)
    scheme.SetTransparencyHook(lambda volume: -1)
    scheme.SetZFallbackHook(lambda z, chosen: -1)
    assert _rgb(scheme.Color(gas)) == (120, 220, 255) and scheme.Transparency(gas) == 60
    assert scheme.ColorForZ(5, EGeoColorSet.kFlashy) != 3
    scheme.SetSet(EGeoColorSet.kHighContrast)
    assert (scheme.GetSet(), scheme.ClassName()) == (2, "TGeoColorScheme")


def test_default_colours_take_a_scheme_and_leave_alone_what_it_has_no_opinion_of() -> None:
    made = _world()
    made["tube"].SetLineColor(4)
    scheme = TGeoColorScheme()
    scheme.SetColorHook(lambda volume: 6 if volume.GetName() == "BOX" else -1)
    scheme.SetZFallbackHook(lambda z, chosen: -1)
    made["geom"].DefaultColors(scheme)
    assert made["box"].GetLineColor() == 6
    assert _rgb(made["tube"].GetLineColor()) == (90, 95, 105)  # iron's own colour


def test_the_scheme_is_in_the_namespace_with_its_sets() -> None:
    assert ROOT.TGeoColorScheme is TGeoColorScheme
    assert ROOT.EGeoColorSet.kHighContrast == 2
    assert colorscheme.GRAY == ROOT.kGray
    assert DATA.exists()
