"""What ROOT 7's event display does that no macro compared with ROOT's own run shows: what it
refuses, what ROOT crashes on and this one does not, and what a page would have called."""

import math

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.eve7.element import MANAGER

EVE = ROOT.Experimental


@pytest.fixture
def display():
    """A display of the test's own, and none after it."""
    MANAGER.clear()
    yield EVE.REveManager.Create()
    MANAGER.clear()
    ROOT.TColor.SetColorThreshold(-1)


@pytest.fixture
def scene(display):
    return display.GetEventScene()


def _added(scene, element):
    scene.AddElement(element)
    return element


# -- the display


def test_there_is_one_display_until_it_is_terminated(display):
    with pytest.raises(ValueError, match="there can be only one REve!"):
        EVE.REveManager()
    EVE.REveManager.Terminate()
    assert EVE.gEve is None


def test_a_method_the_display_has_not_is_refused_by_its_name(scene):
    with pytest.raises(UnsupportedFeatureError, match="REveScene::SendChangesToSubscribers is not"):
        scene.SendChangesToSubscribers()
    with pytest.raises(AttributeError, match="has no attribute 'nothing'"):
        scene.nothing  # noqa: B018


def _coloured(name, color):
    made = EVE.REvePointSet(name)
    made.SetMarkerColor(color)
    return made


def test_a_tag_no_model_is_kept_under_leaves_an_element_as_it_was(display, capfd):
    hits = _coloured("hits", 3)
    assert not hits.SetVizModelByTag()
    hits.CopyVizParamsFromDB()
    assert not hits.ApplyVizTag("hits", "points")
    assert "entry for tag 'hits' not found in VizDB." in capfd.readouterr().err
    assert hits.GetMainColor() == 3


def test_a_model_kept_under_a_tag_is_what_elements_of_the_tag_look_like(display):
    """ROOT 6.40 keeps a model and then never finds it; here it is found."""
    hits = EVE.REvePointSet("hits")
    assert display.InsertVizDBEntry("points", _coloured("model", 2))
    assert hits.ApplyVizTag("hits", "points")
    assert (hits.GetVizTag(), hits.GetMainColor()) == ("points", 2)
    assert hits.SetVizModelByTag()


def test_a_second_model_under_a_tag_is_kept_out_or_copied_or_takes_its_place(display):
    model, other = _coloured("model", 2), _coloured("other", 6)
    assert display.InsertVizDBEntry("points", model)
    assert not display.InsertVizDBEntry("points", other, False)
    assert display.FindVizDBEntry("points") is model
    assert display.InsertVizDBEntry("points", other, True, True)
    assert (display.FindVizDBEntry("points"), model.GetMainColor()) == (model, 6)
    assert display.InsertVizDBEntry("points", other, True, False)
    assert display.FindVizDBEntry("points") is other


def test_a_file_without_a_geometry_is_said_to_have_none(display, tmp_path, capfd):
    name = tmp_path / "empty.root"
    ROOT.TFile(str(name), "RECREATE").Close()
    with pytest.raises(UnsupportedFeatureError, match="holds no TGeoManager"):
        display.GetGeometry(str(name))
    assert "GetGeometry loading: '" in capfd.readouterr().out


def test_a_scene_that_goes_is_taken_from_the_viewers(display):
    viewer = display.GetDefaultViewer()
    display.SpawnNewViewer("other")
    extra = display.SpawnNewScene("extra")
    viewer.AddScene(extra)
    assert viewer.NumChildren() == 3
    display.GetScenes().DestroyScenes()
    assert display.GetScenes().NumChildren() == viewer.NumChildren() == 0


@pytest.mark.parametrize(("kind", "number"), [("kAxesEdge", 2), ("kAxesOrigin", 1)])
def test_the_axes_are_drawn_at_the_edges_or_at_the_origin(display, kind, number):
    viewer = display.GetDefaultViewer()
    viewer.SetAxesType(getattr(viewer, kind))
    core = {}
    viewer.WriteCoreJson(core)
    assert core["AxesType"] == number == viewer.EAxesType[kind]


def test_the_picture_of_a_font_is_one_there_is_and_none_is_made(display, tmp_path, capsys):
    """ROOT renders one with OpenGL where there is none, and stops where it has no OpenGL."""
    text = ROOT.ROOT.Experimental.REveText
    assert text.SetSdfFontDir(tmp_path / "fonts")
    assert not text.AssertSdfFont("Sans", "/fonts/Sans.ttf")
    assert "no picture of the letters of 'Sans' is made" in capsys.readouterr().err
    (tmp_path / "fonts" / "Sans.js.gz").touch()
    assert text.AssertSdfFont("Sans", "/fonts/Sans.ttf")
    assert text.SetSdfFontDir(tmp_path / "other", False)
    assert not (tmp_path / "other").exists()


def test_a_directory_of_fonts_is_set_after_there_is_a_display(capsys):
    assert not ROOT.ROOT.Experimental.REveText.SetSdfFontDir("anywhere")
    assert "needs to be initialized before" in capsys.readouterr().err


# -- elements


def test_an_element_before_there_is_a_display_may_be_destroyed():
    MANAGER.clear()
    mother, child = EVE.REveElement("mother"), EVE.REveElement("child")
    mother.AddElement(child)
    mother.Destroy()
    assert not mother.HasChildren()


def test_a_branch_of_another_scene_stays_in_it(display, scene):
    """A scene may be a branch itself, whose elements are its own."""
    branch, inner = EVE.REveElement("branch"), EVE.REveScene("inner")
    branch.AddElement(inner)
    scene.AddElement(branch)
    assert branch.GetScene() is scene
    assert inner.GetScene() is inner


def test_the_matrix_of_an_element_is_made_when_one_is_set(scene):
    element = EVE.REveElement("placed")
    element.SetTransMatrix(np.array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 5, 6, 7, 1.0]))
    assert element.RefMainTrans().GetPos().X() == 5


def test_a_projection_made_to_look_otherwise_keeps_to_it(scene):
    plane = EVE.REveProjectionManager(EVE.REveProjection.kPT_RPhi)
    points = _added(scene, EVE.REvePointSet("points"))
    points.SetNextPoint(1, 2, 3)
    flat = plane.ImportElements(points, scene)
    flat.SetMainTransparency(70)
    points.SetMainTransparency(20)
    assert (points.GetMainTransparency(), flat.GetMainTransparency()) == (20, 70)
    plain = EVE.REveElement("plain")
    plain.CopyVizParams(points)
    assert (plain.GetMainTransparency(), plain.GetMainColor()) == (20, 0)


def test_a_display_is_in_one_window_however_often_it_is_shown(display):
    display.Show()
    window = display.GetWebWindow()
    display.Show()
    assert display.GetWebWindow() is window


def test_a_vector_shows_its_numbers():
    assert repr(EVE.REveVector(1, 2.5, 3)) == "REveVector(1, 2.5, 3)"


def test_an_empty_set_of_points_draws_nothing_and_has_nobody_to_refuse(scene):
    points = EVE.REvePointSet("none")
    points.BuildRenderData()
    assert points.GetRenderData() is None
    assert points.GetAlwaysSecSelect() is False
    assert list(points.RefHighlightedSet()) == []
    palette = EVE.REveRGBAPalette()
    assert palette.AcceptNiece(points)


def test_a_compound_on_a_plane_takes_the_colour_of_the_one_it_stands_for(scene):
    plane = EVE.REveProjectionManager(EVE.REveProjection.kPT_RPhi)
    whole = _added(scene, EVE.REveCompound("whole"))
    flat = plane.ImportElements(whole, scene)
    whole.SetMainColor(6)
    assert flat.GetMainColor() == 6
    whole.SetMainTransparency(40)
    flat.SetMainTransparency(10)


def test_a_solid_given_after_one_cut_out_of_others_takes_its_place(scene):
    ROOT.TGeoManager("g", "g")
    ROOT.TGeoBBox("b1", 1, 1, 1)
    ROOT.TGeoBBox("b2", 1, 1, 1)
    shape = EVE.REveGeoShape("shape")
    shape.SetShape(ROOT.TGeoCompositeShape("c", "b1+b2"))
    assert shape.GetShape().ClassName() == "ROOT::Experimental::REveGeoPolyShape"
    box = ROOT.TGeoBBox("box", 1, 2, 3)
    shape.SetShape(box)
    assert shape.GetShape() is box


@pytest.mark.parametrize("make", [
    lambda: ROOT.TGeoSphere(0, 5, 30, 90, 0, 180),
    lambda: _solid_polycone(),
    lambda: ROOT.TGeoTorus(10, 1, 3, 0, 360),
])  # fmt: skip
def test_a_solid_without_a_buffer_of_its_own_is_drawn_from_its_faces(scene, make):
    """ROOT has these too in an order of its own; here they are as a canvas draws them."""
    ROOT.TGeoManager("g", "g")
    shape = EVE.REveGeoShape("shape")
    shape.SetShape(make())
    shape.BuildRenderData()
    corners = np.reshape(shape.GetRenderData().vertices, (-1, 3))
    half = np.abs(corners).max(axis=0)
    box = shape.GetShape()
    box.ComputeBBox()
    assert len(corners) > 20
    assert (half <= np.array([box.GetDX(), box.GetDY(), box.GetDZ()]) + 5).all()


def _solid_polycone():
    made = ROOT.TGeoPcon("pcon", 0, 360, 2)
    made.DefineSection(0, -5, 0, 2)
    made.DefineSection(1, 5, 0, 3)
    return made


def test_a_face_that_crosses_itself_is_said_not_to_be_cut(capsys):
    shape = EVE.REveGeoPolyShape()
    shape.take([(0, 0, 0), (1, 1, 0), (1, 0, 0), (0, 1, 0)], [[0, 1, 2, 3]])
    shape.EnforceTriangles()
    assert "Catch exception gluTessEndPolygon!" in capsys.readouterr().out
    assert shape.GetNumFaces() == 0


def test_a_poly_shape_is_drawn_in_a_canvas_as_any_solid_is():
    ROOT.TGeoManager("g", "g")
    shape = EVE.REveGeoPolyShape()
    shape.BuildFromShape(ROOT.TGeoBBox(1, 2, 3))
    canvas = ROOT.TCanvas("c", "c", 200, 200)
    shape.Draw()
    assert canvas.GetListOfPrimitives().GetSize() > 0


def test_a_solid_of_an_extract_that_no_file_holds_is_refused(tmp_path):
    extract = EVE.REveGeoShapeExtract("extract")

    class Own(ROOT.TGeoBBox):
        """A solid of a program's own, which is nothing a file has a place for."""

        def ClassName(self):
            return "Own"

    extract.SetShape(Own(1, 2, 3))
    made = ROOT.TFile(str(tmp_path / "e.root"), "RECREATE")
    with pytest.raises(UnsupportedFeatureError, match="make it a REveGeoPolyShape with"):
        made.WriteObject(extract, "extract")


# -- digits


def test_digits_to_see_how_many_a_page_draws_are_all_seen(scene):
    boxes = _added(scene, EVE.REveBoxSet("boxes"))
    boxes.Test(20)
    boxes.BuildRenderData()
    assert boxes.GetAtomIdxFromShapeIdx(19) == 19
    boxes.SetMainColor(3)
    assert boxes.fColor != 3
    boxes.UseSingleColor()
    boxes.SetMainColor(4)
    assert boxes.GetMainColor() == 0  # it has a colour of its own only where it is given one
    boxes.SetPalette(None)


def test_a_digit_without_a_colour_or_a_palette_is_said_to_be_a_case_of_no_kind(scene, capsys):
    boxes = _added(scene, EVE.REveBoxSet("boxes"))
    boxes.Reset(boxes.kBT_FreeBox, False, 1)
    boxes.AddFreeBox(np.arange(24.0))
    assert boxes.GetShapeIdxFromAtomIdx(0) == -1
    assert "IsDigitVisible() unhadled case" in capsys.readouterr().out


def test_a_shape_picked_on_a_page_selects_its_digit(display, scene):
    boxes = _added(scene, EVE.REveBoxSet("boxes"))
    boxes.Test(3)
    boxes.NewShapePicked(1, display.GetSelection().GetElementId(), False)
    core = {}
    display.GetSelection().WriteCoreJson(core)
    assert [(one["primary"], one["sec_idcs"]) for one in core["sel_list"]] == [
        (boxes.GetElementId(), [1])]


# -- selections


class _Asks(EVE.REveSelection.Deviator):
    def DeviateSelection(self, selection, element, multi, secondary, parts):
        self.chosen = element
        return True


def test_a_deviator_that_does_it_all_itself_leaves_the_selection_as_it_was(display, scene):
    points = _added(scene, EVE.REvePointSet("points"))
    asked = _Asks()
    display.GetSelection().SetDeviator(asked)
    display.GetSelection().NewElementPicked(points.GetElementId(), False)
    assert asked.chosen is points
    assert not display.GetSelection().HasNiece(points)


def test_an_element_implied_twice_is_there_once(display, scene):
    """A part of a compound, whose compound says all its children go with it as well."""
    whole = _added(scene, EVE.REveCompound("whole"))
    whole.OpenCompound()
    part = EVE.REvePointSet("part")
    whole.AddElement(part)
    whole.CSCImplySelectAllChildren()
    display.GetSelection().AddNiece(whole)
    assert part.GetImpliedSelected() == 1


# -- tracks


def _rule(**settings):
    rule = EVE.REveTrackPropagator("rule")
    rule.SetMagField(0, 0, 3.8)
    for name, value in settings.items():
        getattr(rule, name)(value)
    return rule


def _track(rule, *marks):
    start = EVE.REveRecTrack()
    start.fV.Set(0, 0, 0)
    start.fP.Set(1, 0, 2)
    start.fSign = 1
    track = EVE.REveTrack(start, rule)
    for kind, place in marks:
        mark = EVE.REvePathMark(kind)
        mark.fV.Set(*place)
        mark.fP.Set(1, 0, 2)
        mark.fE.Set(1, 0, 0)
        track.AddPathMark(mark)
    return track


@pytest.mark.parametrize(("kind", "place"), [
    ("kReference", (10.0, 10.0, 300.0)), ("kDaughter", (10.0, 10.0, 300.0)),
    ("kLineSegment", (900.0, 0.0, 900.0)),
])  # fmt: skip
def test_a_track_ends_before_a_mark_it_does_not_get_to(kind, place):
    """The mark is in the cylinder, and the track is out of it before it is there, its circle
    being wider - or the mark itself is outside."""
    track = _track(_rule(SetMaxR=100.0, SetMaxZ=450.0), (getattr(EVE.REvePathMark, kind), place))
    track.MakeTrack()
    track.AddElement(EVE.REvePointSet("no track"))
    track.MakeTrack()
    last = track.RefPoint(track.GetSize() - 1)
    assert math.hypot(last.fX, last.fY) == pytest.approx(100, rel=0.05)
    assert last.fZ < 300


def test_a_track_given_another_propagator_leaves_the_first():
    first, second = _rule(), _rule()
    track = _track(first)
    track.SetPropagator(second)
    assert (first.fBackRefs, second.fBackRefs) == ([], [track])


def test_a_propagator_asked_to_go_on_with_no_track_says_so():
    with pytest.raises(ValueError, match="is following no track"):
        _rule().GoToVertex(EVE.REveVectorD(1, 2, 3), EVE.REveVectorD(1, 0, 0))


def test_a_list_of_tracks_passes_over_what_is_no_track(scene):
    tracks = _added(scene, EVE.REveTrackList("tracks", _rule()))
    tracks.SetChildClass(None)
    other, track = EVE.REvePointSet("points"), _track(_rule())
    tracks.AddElement(other)
    tracks.AddElement(track)
    tracks.MakeTracks()
    assert tracks.tracks() == [track]
    tracks.SetLineColor(5)
    assert (tracks.GetLineColor(), track.GetLineColor()) == (5, 5)
    plane = EVE.REveProjectionManager(EVE.REveProjection.kPT_RPhi)
    tracks.RemoveElement(other)
    flat = plane.ImportElements(tracks, scene)
    flat.SetChildClass(None)
    flat.AddElement(EVE.REveElement("no depth"))
    plane.SetCurrentDepth(3)
    flat.SetDepth(4)
    assert flat.fDepth == 4


def test_a_particle_nobody_knows_has_no_charge():
    particle = ROOT.TParticle(999999, 1, 0, 0, 0, 0, 1, 0, 2, 3, 0, 0, 0, 0)
    track = EVE.REveTrack(particle, 7, _rule())
    assert (track.GetLabel(), track.GetCharge(), track.GetPdg()) == (7, 0, 0)


# -- calorimeters


def _towers():
    data = EVE.REveCaloDataVec(2)
    for at in range(4):
        data.AddTower(0.1 * at, 0.1 * (at + 1), 0.5, 0.6)
        data.FillSlice(0, 1.0 + at)
        data.FillSlice(1, 0.5)
    return data


def test_the_axes_are_made_of_the_edges_of_the_towers():
    """Edges nearer than a share of the whole range are one, where they are on average. ROOT puts
    the angle about the beam on the other axis; here each axis has its own."""
    data = _towers()
    data.AddTower(0.401, 0.8, 0.5, 0.6)
    data.DataChanged()
    data.SetAxisFromBins(0.01, 0.01)
    eta, phi = data.GetEtaBins(), data.GetPhiBins()
    edges = [eta.GetBinLowEdge(i) for i in range(1, eta.GetNbins() + 2)]
    assert edges == pytest.approx([0, 0.1, 0.2, 0.3, 0.4005, 0.8], abs=1e-3)
    assert (phi.GetNbins(), phi.GetXmin()) == (1, pytest.approx(0.5))


def test_a_calorimeter_without_data_draws_nothing_and_keeps_a_range_it_was_given(scene):
    for calorimeter in (EVE.REveCalo3D(), EVE.REveCalo2D()):
        calorimeter.BuildRenderData()
        assert calorimeter.GetRenderData() is None
        assert not calorimeter.RequiresExtraSelectionData()
    calorimeter = EVE.REveCalo3D()
    calorimeter.SetAutoRange(False)
    calorimeter.SetEta(0.15, 9)
    data = _towers()
    data.DataChanged()
    calorimeter.SetData(data)
    assert (calorimeter.GetEtaMin(), calorimeter.GetEtaMax()) == pytest.approx((0.15, 0.4))
    assert calorimeter.ForwardSelection() is calorimeter.ForwardEdit() is data
    calorimeter.SetData(None)
    assert not data.HasNieces()


def test_data_without_a_histogram_has_no_cells():
    data = EVE.REveCaloDataHist()
    assert data.cells((-1, 1), (-1, 1)) == []


def test_picking_no_cells_asks_no_selector():
    """ROOT reads the first of them all the same."""
    selector = EVE.REveCaloDataSelector()
    selector.SetActiveSlice(1)
    selector.ProcessSelection([], 1, False)
    assert selector.fActiveSlice == 1


class _Every(EVE.REveCaloDataSliceSelector):
    """Says that both of the first slice's first two towers are selected."""

    def GetCellsFromSecondaryIndices(self, parts, cells):
        for tower in (0, 1):
            cells.push_back(EVE.REveCaloData.CellId_t(tower, 0, 1.0))


def test_the_selector_says_which_cells_a_selection_is(display, scene):
    data = _added(scene, _towers())
    data.DataChanged()
    shown = _added(scene, EVE.REveCalo3D(data))
    selector = EVE.REveCaloDataSelector()
    selector.AddSliceSelector(_Every(0))
    selector.SetActiveSlice(0)
    data.SetSelector(selector)
    display.GetSelection().NewElementPicked(data.GetElementId(), False, True, {5})
    core = {}
    display.GetSelection().WriteCoreJson(core)
    assert shown.GetElementId() != 0
    assert "extra" in core["sel_list"][0]


# -- collections


def _collection(scene):
    items = _added(scene, EVE.REveDataCollection("hits"))
    items.SetItemClass(ROOT.TParticle.Class())
    for pt in (1.0, 3.0):
        items.AddItem(ROOT.TParticle(11, 1, 0, 0, 0, 0, pt, 0, 2, 4, 0, 0, 0, 0), f"p{pt}", "")
    return items


def test_a_filter_needs_the_class_of_the_items_and_to_be_an_expression_of_it(scene):
    bare = EVE.REveDataCollection("bare")
    with pytest.raises(ValueError, match="item class has to be set before the filter"):
        bare.SetFilterExpr("i.Pt() > 2")
    items = _collection(scene)
    with pytest.raises(UnsupportedFeatureError, match="could not be translated"):
        items.SetFilterExpr("i.Pt( >")


def test_an_item_that_changes_by_itself_is_told_by_its_number(display, scene):
    items = _collection(scene)
    told = []
    items.GetItemList().SetItemsChangeDelegate(lambda held, numbers: told.append(list(numbers)))
    items.GetItemList().ItemChanged(items.GetDataItem(1))
    items.GetItemList().ItemChanged(EVE.REveDataItem(None, 1))
    assert told == [[1]]
    items.GetItemList().ProcessSelectionStr(display.GetSelection().GetElementId(), False, True,
                                            "[0, 1]")  # fmt: skip
    assert sorted(items.GetItemList().RefSelectedSet()) == [0, 1]


def test_a_builder_whose_class_does_not_say_how_is_refused_as_root_refuses_it(scene):
    items, context = _collection(scene), EVE.REveViewContext()
    rule = _rule()
    context.SetTrackPropagator(rule)
    assert context.GetPropagator() is rule

    class Apart(EVE.REveDataProxyBuilderBase):
        def HaveSingleProduct(self):
            return False

    for kind, said in ((EVE.REveDataProxyBuilderBase, r"virtual build\("),
                       (Apart, r"virtual buildViewType\(")):  # fmt: skip
        builder = kind()
        builder.Build()
        assert builder.CreateProduct("3D", context).GetName() == "ProxyProduct"
        builder.SetCollection(items)
        with pytest.raises(RuntimeError, match=said):
            builder.Build()
        builder.SetHaveAWindow(True)
        with pytest.raises(RuntimeError, match="is for the inherited class to implement"):
            builder.ModelChanges([0])
        builder.FillImpliedSelected(None, [0])
        builder.CollectionBeingDestroyed(items)
        assert builder.Collection() is None


def test_a_builder_of_items_that_does_not_build_one_is_refused(scene):
    items, context = _collection(scene), EVE.REveViewContext()

    class Apart(EVE.REveDataSimpleProxyBuilder):
        def HaveSingleProduct(self):
            return False

    for kind, said in ((EVE.REveDataSimpleProxyBuilder, r"virtual Build\("),
                       (Apart, r"virtual BuildViewType\(")):  # fmt: skip
        builder = kind()
        builder.SetCollection(items)
        builder.CreateProduct("3D", context)
        with pytest.raises(RuntimeError, match=said):
            builder.Build()
        assert not EVE.REveDataProxyBuilderBase().VisibilityModelChanges(0, None, "3D", context)


def test_an_items_compound_is_made_in_the_collections_colour_or_without(scene):
    items = _collection(scene)
    items.SetMainColor(4)
    builder = EVE.REveDataSimpleProxyBuilder()
    builder.SetCollection(items)
    coloured, plain = builder.CreateCompound(), builder.CreateCompound(False, True)
    assert (coloured.GetMainColor(), plain.GetMainColor()) == (4, 0)
    assert coloured.TestCSCBits(coloured.kCSCBApplyMainColorToMatchingChildren)
    assert plain.TestCSCBits(plain.kCSCBApplyMainColorToAllChildren)
    element = EVE.REvePointSet("points")
    builder.SetupElement(element, False)
    assert element.IsPickable()
    product = builder.CreateProduct("3D", EVE.REveViewContext())
    implied = []
    builder.FillImpliedSelected(implied, [0])
    assert implied == []
    assert builder.GetHolder(product, 1) is builder.GetHolder(product, 1)


def test_a_table_is_built_when_its_collection_is_the_one_on_show(scene):
    items, context = _collection(scene), EVE.REveViewContext()
    info = _added(scene, EVE.REveTableViewInfo())
    context.SetTableViewInfo(info)
    table = EVE.REveTableProxyBuilder()
    table.Build()
    table.ModelChanges([0], None)
    table.ModelChanges([0])
    assert table.m_modelsChanged
    table.SetCollection(items)
    product = _added(scene, table.CreateProduct("table", context))
    table.Build()
    assert not product.HasChildren()
    info.SetDisplayedCollection(items.GetElementId())
    assert table.WillHandleInteraction()
    with pytest.raises(UnsupportedFeatureError, match="has no columns for the class TParticle"):
        table.Build()
    shown = EVE.REveDataTable("table")
    shown.SetCollection(items)
    shown.AddNewColumn("i.Pt()", "pt", 1)
    for kind, text in ((EVE.REveDataColumn.FT_Bool, "i.Pt() > 2"),
                       (EVE.REveDataColumn.FT_String, 'TString(i.GetName()) + "!"')):  # fmt: skip
        column = EVE.REveDataColumn(text)
        shown.AddElement(column)
        column.SetExpressionAndType(text, kind)
        column.compiled()
    core = {}
    shown.WriteCoreJson(core)
    assert [list(row.values()) for row in core["body"]] == [
        ["1.0", " ", "e-!"], ["3.0", "*", "e-!"]]


def test_a_column_for_what_is_no_collection_is_said_not_to_be_added(scene, capsys):
    info = _added(scene, EVE.REveTableViewInfo())
    info.SetDisplayedCollection(info.GetElementId())
    info.AddNewColumnToCurrentCollection("i.Pt()", "pt")
    assert "error: collection not found" in capsys.readouterr().out


# -- a geometry's nodes


def _geometry(tmp_path):
    made = ROOT.TGeoManager("small", "small")
    vacuum = ROOT.TGeoMedium("v", 1, ROOT.TGeoMaterial("v", 0, 0, 0))
    top, one = made.MakeBox("top", vacuum, 9, 9, 9), made.MakeBox("one", vacuum, 1, 2, 3)
    made.SetTopVolume(top)
    for at in range(2):
        top.AddNode(one, at + 1, ROOT.TGeoTranslation(4 * at, 0, 0))
    made.CloseGeometry()
    made.Export(str(tmp_path / "small.root"))
    return str(tmp_path / "small.root")


def test_a_node_clicked_in_the_list_is_selected_where_it_is_drawn(display, scene, tmp_path, capsys):
    data = _added(scene, EVE.REveGeoTopNodeData(_geometry(tmp_path)))
    drawn = _added(scene, EVE.REveGeoTopNodeViz("nodes"))
    drawn.SetVisLevel(1)
    with pytest.raises(UnsupportedFeatureError, match="give it a REveGeoTopNodeData"):
        drawn.BuildDesc()
    drawn.SetGeoData(data, False)
    assert drawn.places == []
    data.AddNiece(drawn)
    data.SetChannel(1, 2)
    drawn.SetVisLevel(2)
    data.InitPath("/")
    assert len(drawn.places) > 0
    assert drawn.GetVizMode() == drawn.kModeVisLevel
    description = data.RefDescription()
    description.SetClickedItem([1])
    data.ProcessSignal("ClickItem")
    assert "element CLICKED selected" in capsys.readouterr().out
    assert display.GetSelection().HasNiece(drawn)
    before = list(drawn.places)
    data.ProcessSignal("SelectTop")
    data.ProcessSignal("HighlightItem")
    assert len(drawn.places) == len(before)
    data.VisibilityChanged(False, 0, [1])
