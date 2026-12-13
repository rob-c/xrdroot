"""``RooLagrangianMorphFunc`` under ROOT's names: samples read from a file's folders, and morphed.

``tests/data/morphing-6.40.root`` is what ROOT 6.40.04 wrote with ``morphing_donor.C``, and
``morphing-6.40.txt`` what it printed for ``morphing_report.C``: the morphed values, the weights,
the histograms and the matrices of two functions made of those samples.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycint.execute import run

DATA = Path(__file__).parent / "data"
SAMPLES = str(DATA / "morphing-6.40.root")


def config(*folders, observable="pt", **settings):
    made = ROOT.RooLagrangianMorphFunc.Config()
    made.fileName = SAMPLES
    made.observableName = observable
    made.folderNames = list(folders)
    sm, bsm = ROOT.RooRealVar("sm", "sm", 1, 0, 2), ROOT.RooRealVar("bsm", "bsm", 0, -2, 2)
    bsm.setAttribute("NewPhysics", True)
    made.couplings.add(sm)
    made.couplings.add(bsm)
    for name, value in settings.items():
        setattr(made, name, value)
    return made


def morph(*folders, **settings):
    return ROOT.RooLagrangianMorphFunc("m", "m", config(*folders, **settings))


def numbers(text):
    """The report's lines: what each number is, and the number."""
    return [(line.rsplit(" ", 1)[0], float(line.rsplit(" ", 1)[1])) for line in text.splitlines()]


def test_a_morphed_distribution_is_the_numbers_root_prints(capsys):
    run(DATA / "morphing_report.C", (SAMPLES,), use_cache=False)
    ours = numbers(capsys.readouterr().out)
    roots = numbers((DATA / "morphing-6.40.txt").read_text())
    assert [name for name, _ in ours] == [name for name, _ in roots]
    # a weight is a row of an inverted matrix: its last digits are the machine's rounding
    assert [value for _, value in ours] == pytest.approx([value for _, value in roots], rel=1e-11)


def test_a_folder_read_from_a_file_has_what_was_put_in_it():
    with ROOT.TFile.Open(SAMPLES) as file:
        folder = file.Get("both")
        assert isinstance(folder, ROOT.TFolder)
        assert (folder.GetName(), folder.GetTitle(), folder.IsOwner()) == ("both", "both", False)
        assert [one.GetName() for one in folder.GetListOfFolders()] == ["param_card", "pt", "plane"]
        assert folder.FindObject("pt").GetBinContent(2) == 30


def test_a_morph_says_what_is_missing_or_cannot_be_morphed(capsys):
    with pytest.raises(ValueError, match="unable to locate object 'mass' in folder 'only_sm'"):
        morph("only_sm", observable="mass")
    assert "contents are: param_card pt plane" in capsys.readouterr().err
    with pytest.raises(UnsupportedFeatureError, match="'plane' is a TH2F"):
        morph("only_sm", observable="plane")
    with pytest.raises(ValueError, match="'pt' in folder 'nowhere'"):
        morph("nowhere")
    assert "unable to access data from folder 'nowhere'" in capsys.readouterr().err
    with pytest.raises(ValueError, match="2 samples, 3 expressions"):
        morph("only_sm", "both").getVal()


def test_a_morph_reads_the_directory_it_is_in_when_no_file_is_named():
    with ROOT.TFile.Open(SAMPLES):
        assert morph("only_sm", "only_bsm", "both", fileName="").getVal() == 15


def test_a_morph_of_normalised_samples_over_a_variable_of_the_callers():
    pt = ROOT.RooRealVar("pt", "pt", 1, 0, 8)
    chosen = config("only_sm", "only_bsm", "both", normalize=True)
    chosen.observableName, chosen.observable = "", pt
    made = ROOT.RooLagrangianMorphFunc("m", "m", chosen)
    assert made.getObservable() is pt and pt.getBins() == 4
    assert made.createTH1("h").Integral() == pytest.approx(1.0)


def test_an_inverted_palette_is_the_palette_backwards():
    ROOT.gStyle.SetPalette(ROOT.kViridis)
    colours = list(ROOT.TColor.GetPalette())
    ROOT.TColor.InvertPalette()
    assert list(ROOT.TColor.GetPalette()) == colours[::-1]
    ROOT.TColor.InvertPalette()
    assert list(ROOT.TColor.GetPalette()) == colours


def test_a_frame_is_dressed_in_the_styles_axis_attributes():
    """The modern style's y title offset is zero, for one worked out from the labels' width."""
    x = ROOT.RooRealVar("x", "x", 0, 1)
    assert x.frame().GetYaxis().GetTitleOffset() == ROOT.gStyle.GetTitleOffset("Y")
    was = ROOT.gStyle.GetTitleOffset("Y")
    ROOT.gStyle.SetTitleOffset(1.7, "Y")
    try:
        assert x.frame().GetYaxis().GetTitleOffset() == pytest.approx(1.7)
        assert ROOT.RooPlot(0.0, 1.0).GetYaxis().GetTitleOffset() == pytest.approx(1.7)
    finally:
        ROOT.gStyle.SetTitleOffset(was, "Y")
