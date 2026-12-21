"""Tests for genreflex XML metadata, TDataMember reflection, and subdir Clone/Write I/O."""

from __future__ import annotations

import copy
from pathlib import Path

import numpy as np


def test_genreflex_xml_parses_member_tags_and_persistent_false() -> None:
    """``<member>`` tags and ``persistent="false"`` are recognised alongside ``<field>``."""
    from xrdroot.pycint.library.selection import parse_selection_xml, xml_field_attributes

    xml = """
    <lcgdict>
      <class name="Widget" ClassVersion="42">
        <member name="m_cache" transient="true" />
        <field name="m_tmp" persistent="false" />
        <member name="m_keep" tag="v1" />
        <member transient="true" />
      </class>
    </lcgdict>
    """
    parsed = parse_selection_xml(xml)
    assert parsed["transient"] == ["m_cache", "m_tmp"]
    attrs = xml_field_attributes(xml)
    assert attrs["__member__:Widget:m_cache"] == {"transient": "true"}
    assert attrs["__member__:Widget:m_tmp"] == {"persistent": "false"}
    assert attrs["__member__:Widget:m_keep"] == {"tag": "v1"}


def _setup_xml_meta_classes() -> None:
    import xrdroot.pyroot as ROOT
    from xrdroot.pycint.execute import run_source
    from xrdroot.pyroot.core.interpmeta import note_class_attributes

    run_source(
        """
        struct XmlMetaSample {
            int plain_v;
            int trans_v;
            int nonpers_v; // keep comment
            int tagged_v;
        };
        struct XmlBadVersion { int a; };
        struct XmlNoVersionAttr { int b; };
        """,
        "xml_meta_sample.h",
        root=ROOT,
    )
    note_class_attributes({
        "XmlMetaSample": {"ClassVersion": "123"},
        "XmlBadVersion": {"ClassVersion": "not-an-int"},
        "XmlNoVersionAttr": {"custom": "yes"},
        "__member__:XmlMetaSample:trans_v": {"transient": "true"},
        "__member__:XmlMetaSample:nonpers_v": {"persistent": "false"},
        "__member__:XmlMetaSample:tagged_v": {"info": "ok"},
    })


def test_tclass_get_class_version_honours_genreflex_xml() -> None:
    """``TClass::GetClassVersion`` returns the XML ``ClassVersion`` when valid."""
    import xrdroot.pyroot as ROOT

    _setup_xml_meta_classes()
    assert ROOT.TClass.GetClass("XmlMetaSample").GetClassVersion() == 123
    assert ROOT.TClass.GetClass("XmlBadVersion").GetClassVersion() == -1
    assert ROOT.TClass.GetClass("XmlNoVersionAttr").GetClassVersion() == -1


def test_tdatamember_transience_honours_genreflex_xml() -> None:
    """``TDataMember`` reports XML ``transient`` and ``persistent="false"`` attributes."""
    import xrdroot.pyroot as ROOT

    _setup_xml_meta_classes()
    cls = ROOT.TClass.GetClass("XmlMetaSample")
    members = {m.GetName(): m for m in cls.GetListOfDataMembers()}
    assert (members["plain_v"].IsPersistent(), members["plain_v"].GetTitle()) == (True, "")
    assert (members["trans_v"].IsPersistent(), members["trans_v"].GetTitle()) == (False, "!")
    assert (members["nonpers_v"].IsPersistent(), members["nonpers_v"].GetTitle()) == (
        False,
        "keep comment",
    )
    assert (members["tagged_v"].IsPersistent(), members["tagged_v"].GetTitle()) == (True, "")


def test_get_true_type_name_streams_as_text_not_pointer_address() -> None:
    """``dm->GetTrueTypeName()`` streams as C-string text rather than ``pointer_text``."""
    from xrdroot.pycint import translate

    code = """
    #include <iostream>
    void show(TDataMember *dm) {
        std::cout << dm->GetTrueTypeName() << std::endl;
    }
    """
    translated = translate(code, "show_dm.C")
    assert "pointer_text(dm.GetTrueTypeName())" not in translated
    assert "dm.GetTrueTypeName()" in translated


def test_ttree_and_ntuple_clone_inside_a_file_subdirectory(tmp_path: Path) -> None:
    """``TTree::Clone`` and ``TNtuple::Clone`` work cleanly inside an open ``TFile`` subdir."""
    import xrdroot.pyroot as ROOT

    path = tmp_path / "tree_clone.root"
    with ROOT.TFile(str(path), "RECREATE") as f:
        f.mkdir("sub")
        f.cd("sub")
        tree = ROOT.TTree("t", "title")
        tree.Write()
        same = tree.Clone()
        renamed = tree.Clone("t_copy")
        assert (same.GetName(), renamed.GetName()) == ("t", "t_copy")
        same.Write()
        renamed.Write()

        nt = ROOT.TNtuple("nt", "nt", "x:y:z")
        nt.Fill(1.0, 2.0, 3.0)
        nt.Write()
        nt_clone = nt.Clone("nt_copy")
        assert (nt_clone.GetName(), nt_clone.GetEntries()) == ("nt_copy", 1)
        nt_clone.Write()


def test_long64_histograms_round_trip_through_a_root_file(tmp_path: Path) -> None:
    """``TH1L``, ``TH2L``, and ``TH3L`` write and read back with their 64-bit bin counts."""
    import xrdroot.pyroot as ROOT

    path = tmp_path / "long64_hists.root"
    with ROOT.TFile(str(path), "RECREATE") as f:
        h1 = ROOT.TH1L("h1l", "h1l", 4, 0, 4)
        h1.Fill(1.5, 5)
        h1.Write()
        h1.Clone("h1l_c").Write()

        h2 = ROOT.TH2L("h2l", "h2l", 2, 0, 2, 2, 0, 2)
        h2.Fill(0.5, 1.5, 7)
        h2.Write()

        h3 = ROOT.TH3L("h3l", "h3l", 2, 0, 2, 2, 0, 2, 2, 0, 2)
        h3.Fill(0.5, 0.5, 1.5, 9)
        h3.Write()

    with ROOT.TFile.Open(str(path)) as f:
        assert f.Get("h1l").GetBinContent(2) == 5
        assert f.Get("h1l_c").GetBinContent(2) == 5
        assert f.Get("h2l").GetBinContent(1, 2) == 7
        assert f.Get("h3l").GetBinContent(1, 1, 2) == 9


def test_entrylist_clone_and_round_trip(tmp_path: Path) -> None:
    """``TEntryList`` clones without copying open files and round-trips through ``TFile``."""
    import xrdroot.pyroot as ROOT

    path = tmp_path / "entrylists.root"
    with ROOT.TFile(str(path), "RECREATE") as f:
        f.mkdir("sub")
        f.cd("sub")
        empty_el = ROOT.TEntryList("el_empty", "empty")
        empty_el.SetDirectory(f)
        empty_el.Write()
        assert empty_el.Clone().GetDirectory() is None

        el = ROOT.TEntryList("el_full", "full", "t", "f.root")
        el.SetDirectory(f)
        el.Enter(2)
        el.Enter(4005)
        el.Write()
        el_copy = copy.deepcopy(el)
        assert el_copy.GetDirectory() is None
        assert list(el_copy) == [2, 4005]

        multi = ROOT.TEntryList("el_multi", "multi")
        multi.Enter(1, "t1", "a.root")
        multi.Enter(4, "t2", "b.root")
        multi.Write()

    with ROOT.TFile.Open(str(path)) as f:
        sub = f.Get("sub")
        assert sub.Get("el_empty").GetN() == 0
        assert list(sub.Get("el_full")) == [2, 4005]
        assert sub.Get("el_multi").GetN() == 2


def test_eventlist_clone_and_round_trip(tmp_path: Path) -> None:
    """``TEventList`` clones without copying open files and round-trips through ``TFile``."""
    import xrdroot.pyroot as ROOT

    path = tmp_path / "eventlists.root"
    with ROOT.TFile(str(path), "RECREATE") as f:
        f.mkdir("sub")
        f.cd("sub")
        ev = ROOT.TEventList("ev", "ev_title")
        ev.SetDirectory(f)
        ev.SetReapplyCut(True)
        ev.Enter(3)
        ev.Enter(10)
        ev.Write()
        ev_clone = ev.Clone()
        assert ev_clone.GetDirectory() is None
        assert list(ev_clone) == [3, 10]
        ev_clone.Write()

    with ROOT.TFile.Open(str(path)) as f:
        got_ev = f.Get("sub").Get("ev")
        assert list(got_ev) == [3, 10]
        assert got_ev.GetReapplyCut() is True


def _unit_square() -> object:
    import xrdroot.pyroot as ROOT

    xs = np.array([0.0, 1.0, 1.0, 0.0], dtype=np.float64)
    ys = np.array([0.0, 0.0, 1.0, 1.0], dtype=np.float64)
    return ROOT.TGraph(4, xs, ys)


def test_th2poly_and_bin_round_trip_through_a_root_file(tmp_path: Path) -> None:
    """``TH2Poly`` and ``TH2PolyBin`` write and read back cleanly from a ``TFile`` subdir."""
    import xrdroot.pyroot as ROOT

    path = tmp_path / "th2poly.root"
    with ROOT.TFile(str(path), "RECREATE") as f:
        f.mkdir("sub")
        f.cd("sub")
        hp = ROOT.TH2Poly("hp", "poly", 0.0, 2.0, 0.0, 2.0)
        hp.AddBin(_unit_square())
        hp.Sumw2()
        hp.GetXaxis().SetTitle("x")
        hp.Fill(0.5, 0.5, 2.0)
        hp.Write()
        hp.Clone("hp_c").Write()
        ROOT.TH2Poly("hp_part", "part", 2, 0.0, 2.0, 2, 0.0, 2.0).Write()
        ROOT.TH2PolyBin().Write()
        filled = ROOT.TH2PolyBin(_unit_square(), 1)
        filled.SetContent(4.5)
        filled.Write("b_filled")

    with ROOT.TFile.Open(str(path)) as f:
        sub = f.Get("sub")
        assert (sub.Get("hp").GetNumberOfBins(), sub.Get("hp").GetBinContent(1)) == (1, 2.0)
        assert sub.Get("TH2PolyBin").GetBinNumber() == 0
        got_bf = sub.Get("b_filled")
        assert (got_bf.GetBinNumber(), got_bf.GetContent()) == (1, 4.5)


def test_tprofile2poly_and_bin_round_trip_through_a_root_file(tmp_path: Path) -> None:
    """``TProfile2Poly`` and ``TProfile2PolyBin`` write and read back cleanly."""
    import xrdroot.pyroot as ROOT

    pb = ROOT.TProfile2PolyBin(_unit_square(), 3)
    assert pb.ClassName() == "TProfile2PolyBin"
    assert (pb.GetSumw(), pb.GetSumvw(), pb.GetSumw2(), pb.GetSumwv2()) == (0.0, 0.0, 0.0, 0.0)
    assert (pb.GetAverage(), pb.GetError()) == (0.0, 0.0)
    pb.ClearContent()

    path = tmp_path / "profile2poly.root"
    with ROOT.TFile(str(path), "RECREATE") as f:
        f.mkdir("sub")
        f.cd("sub")
        pp = ROOT.TProfile2Poly("pp", "prof", 0.0, 2.0, 0.0, 2.0)
        pp.AddBin(_unit_square())
        pp.Fill(0.5, 0.5, 10.0)
        pp.Fill(-1.0, -1.0, 3.0)
        pp.Write()
        pp.Clone("pp_c").Write()
        ROOT.TProfile2PolyBin().Write()
        pb.SetContent(2.5)
        pb.Write("pb_filled")

    with ROOT.TFile.Open(str(path)) as f:
        sub = f.Get("sub")
        got_pp = sub.Get("pp")
        assert (got_pp.GetNumberOfBins(), got_pp.GetBinContent(1)) == (1, 10.0)
        assert sub.Get("TProfile2PolyBin").GetBinNumber() == 0
        got_pbf = sub.Get("pb_filled")
        assert (got_pbf.GetBinNumber(), got_pbf.GetContent()) == (3, 2.5)
