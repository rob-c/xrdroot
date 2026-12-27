"""``ROOT::Experimental::ObjectAutoRegistration*``: whether histograms enter a directory."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pycint.execute import run_source


def test_object_auto_registration_switches_histogram_directory_ownership() -> None:
    assert ROOT.Experimental.ObjectAutoRegistrationEnabled() is True
    directory = ROOT.TDirectory("auto_dir", "a directory")
    with ROOT.TDirectory.TContext(directory):
        enabled = ROOT.TH1D("kept", "", 4, 0, 1)
        assert enabled.GetDirectory() is directory
        ROOT.Experimental.DisableObjectAutoRegistration()
        assert ROOT.Experimental.ObjectAutoRegistrationEnabled() is False
        try:
            missing = ROOT.TH1D("unkept", "", 4, 0, 1)
            assert missing.GetDirectory() is None
            assert directory.GetList().GetSize() == 1
            ROOT.Experimental.EnableObjectAutoRegistration()
            assert ROOT.Experimental.ObjectAutoRegistrationEnabled() is True
        finally:
            ROOT.Experimental.EnableObjectAutoRegistration()


def test_a_destroyed_directory_stops_being_current_and_leaves_its_mother_current() -> None:
    top = ROOT.TDirectory("destruct_top", "top")
    with ROOT.TDirectory.TContext():
        top.cd()
        top._destruct()
        assert ROOT.gDirectory == ROOT.gROOT
        child = top.mkdir("child")
        child.cd()
        child._destruct()
        assert ROOT.gDirectory == top and top.GetList().GetSize() == 0
        other = ROOT.TDirectory("destruct_other", "")
        other._destruct()
        assert ROOT.gDirectory == top


def test_a_translated_directory_restores_root_as_current_when_its_block_ends(
    capfd: pytest.CaptureFixture[str],
) -> None:
    source = (
        "void t() {\n"
        "   {\n"
        '      TDirectory dir("translated_dir", "Test Directory");\n'
        "      dir.cd();\n"
        '      printf("%s\\n", gDirectory->GetName());\n'
        "   }\n"
        '   printf("%s\\n", gDirectory->GetName());\n'
        "}\n"
    )
    run_source(source, "t.C", root=ROOT)
    assert capfd.readouterr().out == f"translated_dir\n{ROOT.gROOT.GetName()}\n"
