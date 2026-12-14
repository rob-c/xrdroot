"""``TTree::GetUserInfo``, the aliases a file keeps, and ``TParameter``, against ROOT 6.40."""

from __future__ import annotations

from pathlib import Path

import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot import UnsupportedFeatureError, cint

DATA = Path(__file__).parent / "data"


def test_a_tree_keeps_what_it_is_given_and_parameters_merge_as_roots_do(
    tmp_path, monkeypatch, capsys
):
    """``user_info.C`` prints in xrdroot what it printed in ROOT 6.40.04, blank lines apart."""
    monkeypatch.chdir(tmp_path)
    cint.run(str(DATA / "user_info.C"))
    printed = [line for line in capsys.readouterr().out.splitlines() if line]
    assert printed == (DATA / "user_info-6.40.txt").read_text().splitlines()


def test_a_file_s_aliases_and_user_info_are_there_without_the_root_names(tmp_path):
    path = str(tmp_path / "kept.root")
    f = ROOT.TFile(path, "RECREATE")
    tree = ROOT.TNtuple("t", "t", "x")
    tree.Fill(2.0)
    tree.SetAlias("twice", "2*x")
    tree.GetUserInfo().Add(ROOT.TNamed("run", "12"))
    tree.Write()
    f.Close()
    with xrdroot.open_root(path) as held:
        read = held["t"]
        assert read.aliases == {"twice": "2*x"}
        assert read.user_info[0]["fTitle"] == "12"
        assert read.arrays(["twice"], aliases=read.aliases)["twice"].tolist() == [4.0]


def test_a_tree_given_nothing_has_no_list_in_its_file(tmp_path):
    path = str(tmp_path / "bare.root")
    with xrdroot.create(path) as f:
        f["t"] = {"x": [1.0, 2.0]}
    with xrdroot.open_root(path) as held:
        assert (held["t"].aliases, held["t"].user_info) == ({}, None)


def test_python_names_the_number_of_a_parameter_in_brackets_or_in_a_call():
    assert ROOT.TParameter("double") is ROOT.TParameter["Double_t"]
    assert ROOT.TParameter[int]("n", 3.7).GetVal() == 3
    held = ROOT.TParameter(float)("f", 2)
    assert (held.GetVal(), held.ClassName()) == (2.0, "TParameter<float>")
    with pytest.raises(TypeError, match="a template"):
        ROOT.TParameter("x", 1.5)
    with pytest.raises(UnsupportedFeatureError, match="TParameter<string>"):
        ROOT.TParameter["string"]


def test_a_parameter_s_whole_number_wraps_and_its_mode_is_a_character_s_number_too():
    top, one = ROOT.TParameter["int"]("n", 2**31 - 1, ord("+")), ROOT.TParameter["int"]("n", 1)
    others = ROOT.TList()
    others.Add(one)
    assert top.Merge(others) == 1 and top.GetVal() == -(2**31)
    assert top.Hash() == one.Hash()


def test_a_chain_of_no_files_is_copied_with_what_it_has_itself():
    chain = ROOT.TChain("none")
    chain.SetAlias("r", "n*2")
    assert chain._model() is chain and chain.GetAlias("r") == "n*2"


def _in(directory, number, kept):
    """A file of a tree that keeps ``kept``, a number and a title, as a run leaves them."""
    f = ROOT.TFile(str(directory / f"in{number}.root"), "RECREATE")
    tree = ROOT.TNtuple("t", "t", "x")
    tree.Fill(float(number))
    tree.SetAlias("r", f"x*{number}")
    for one in kept:
        tree.GetUserInfo().Add(one)
    tree.Write()
    ROOT.TParameter["double"]("lumi", number + 1.0).Write()
    ROOT.TParameter["int"]("top", number, "M").Write()
    f.Close()
    return str(directory / f"in{number}.root")


def test_merged_files_have_the_parameters_merged_and_what_the_first_tree_kept(tmp_path):
    """As ROOT's ``hadd`` of three such files has them."""
    inputs = [_in(tmp_path, k, [ROOT.TNamed(f"k{k}", "")]) for k in range(3)]
    xrdroot.merge(str(tmp_path / "all.root"), inputs)
    f = ROOT.TFile(str(tmp_path / "all.root"))
    assert (f.Get("lumi").GetVal(), f.Get("lumi").IsConst(), f.Get("top").GetVal()) == (6, False, 2)
    assert [key.GetName() for key in f.GetListOfKeys()].count("lumi") == 1
    tree = f.Get("t")
    assert (tree.GetEntries(), tree.GetAlias("r")) == (3, "x*0")
    assert [held.GetName() for held in tree.GetUserInfo()] == ["k0"]


def test_what_a_tree_keeps_of_a_class_not_written_here_is_left_out_of_a_merge(tmp_path):
    path = _in(tmp_path, 1, [ROOT.TNamed("run", "12")])
    with xrdroot.open_root(path) as f:
        info = f["t"].user_info
    info.classes[0] = "TStranger"
    from xrdroot.merging.trees import _kept

    with pytest.warns(xrdroot.MergeWarning, match="a TStranger in its UserInfo"):
        assert _kept(info, "'t' in in1.root") == []
