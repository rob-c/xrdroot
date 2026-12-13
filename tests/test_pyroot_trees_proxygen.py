"""``TTree::MakeProxy`` and ``TTree::Draw("script.C+")``: ROOT's proxy selector, written and run.

The header is ROOT's text, line for line - ``hsimpleProxyDriver.C`` keeps the
``generatedSel.h`` it writes - and it runs through the translator against
:mod:`xrdroot.pyroot.trees.proxies`: each entry, the script reads the branches
as numbers and arrays and what it returns is filled into ``htemp``.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.core import hooks
from xrdroot.pyroot.graphics import hook as graphics_hook
from xrdroot.pyroot.trees import proxies, proxygen
from xrdroot.pyroot.trees.layout import LeafInfo

#: The text ROOT's generator wrote for hsimple's ntuple and ``hsimpleProxy.C``, less its date:
#: the class's members, its constructor and the line that runs the script.
HSIMPLE_PIECES = (
    "//   from TTree ntuple/Demo ntuple\n//   found on file: hsimple.root\n",
    "   TFloatProxy   px;\n   TFloatProxy   py;\n",
    '      px           (&fDirector,"px"),\n',
    "   htemp->Fill(hsimpleProxy());\n   hsimpleProxy_Process(entry);\n",
    '#include "hsimpleProxy.C"\n};\n\n#endif\n',
)


@pytest.fixture(autouse=True)
def _session(tmp_path: Path) -> Iterator[None]:
    yield from fresh(tmp_path)


def _ntuple(path: str = "hsimple.root", entries: int = 2000) -> Any:
    """A file with hsimple's ntuple in it, ``entries`` long, open for reading."""
    out = ROOT.TFile(path, "RECREATE")
    ntuple = ROOT.TNtuple("ntuple", "Demo ntuple", "px:py:pz:random:i")
    for i in range(entries):
        ntuple.Fill(np.sin(i) * 3, np.cos(i), i / 10, 0.5, i)
    out.Write()
    out.Close()
    return ROOT.TFile.Open(path)


def _leaves() -> Any:
    """An in-memory tree of every kind of leaf the generator reads, five entries long."""
    tree = ROOT.TTree("t", "a tree of everything")
    px, n = np.zeros(1, np.float32), np.zeros(1, np.int32)
    arr, m = np.zeros(3, np.int32), np.zeros((2, 3), np.float32)
    var = np.zeros(5, np.float64)
    tree.Branch("px", px, "px/F")
    tree.Branch("n", n, "n/I")
    tree.Branch("arr", arr, "arr[3]/I")
    tree.Branch("m", m, "m[2][3]/F")
    tree.Branch("var", var, "var[n]/D")
    for i in range(5):
        px[0], n[0] = i * 1.5, i
        arr[:] = [i, i + 1, i + 2]
        m[1, :] = [10 * i, 10 * i + 1, 10 * i + 2]
        var[:i] = np.arange(i) * 0.5
        tree.Fill()
    return tree


def test_a_script_drawn_from_a_tree_writes_root_s_proxy_and_fills_htemp(capsys):
    f = _ntuple()
    ntuple = f.Get("ntuple")
    Path("hsimpleProxy.C").write_text("double hsimpleProxy() {\n   return px;\n}\n")
    assert ntuple.Draw("hsimpleProxy.C+") == 0  # the selector's status, as ROOT's
    header = Path("generatedSel.h").read_text()
    for piece in HSIMPLE_PIECES:
        assert piece in header
    assert "Info in <TTreePlayer::DrawScript>: Will process tree/chain using generatedSel.h+" in (
        capsys.readouterr().err
    )
    htemp, option = hooks.DRAWN[-1]  # Terminate draws it, as ROOT's does
    assert option == "" and htemp.GetName() == "htemp"
    assert htemp.GetEntries() == 2000
    assert htemp.GetMean() == pytest.approx(np.mean(np.sin(np.arange(2000)) * 3), abs=1e-4)
    assert htemp.GetXaxis().GetTitle() == "var" and htemp.GetTitle() == "hsimpleProxy.C"


def test_a_script_named_without_aclic_s_plus_is_compiled_all_the_same(capsys):
    f = _ntuple(entries=10)
    Path("x.C").write_text("double x() { return py; }\n")
    assert f.Get("ntuple").Draw("x.C", "", "goff") == 0
    err = capsys.readouterr().err
    assert "TTreeProxy does not work in interpreted mode yet. The script will be compiled." in err
    assert "using generatedSel.h+" in err


def test_a_cut_script_chooses_the_entries_and_nohist_fills_nothing(capsys):
    tree = _leaves()
    Path("show.C").write_text('double show() { printf("%g\\n", (double)px); return 0; }\n')
    Path("big.C").write_text("bool big() { return n > 2; }\n")
    assert tree.MakeProxy("withCut", "show.C", "big.C", "nohist") == 1
    header = Path("withCut.h").read_text()
    assert "   if (big()) show();\n" in header
    assert '      htemp->SetTitle("show.C {big.C}");\n' in header
    assert '#include "show.C"\n#include "big.C"\n};' in header
    assert tree.Process("withCut.h+") == 0
    assert capsys.readouterr().out.split() == ["4.5", "6"]
    assert tree.Draw("show.C", "big.C", "goff") == 0
    assert "   if (big()) htemp->Fill(show());\n" in Path("generatedSel.h").read_text()


def test_every_kind_of_leaf_has_root_s_proxy_and_reads_as_its_entry(capsys):
    tree = _leaves()
    Path("total.C").write_text(
        "double total() {\n   double sum = px * 2 + arr[1] + m[1][2];\n"
        "   for (int k = 0; k < var.GetEntries(); ++k) sum += var[k];\n"
        '   printf("%g\\n", sum);\n   return sum;\n}\n'
    )
    assert tree.Draw("total.C+", "", "goff") == 0
    assert capsys.readouterr().out.split() == ["3", "17", "31.5", "46.5", "62"]
    header = Path("generatedSel.h").read_text()
    assert "   TArrayProxy<TArrayType<Float_t,3> >   m;\n" in header
    assert "   TArrayIntProxy                        arr;\n" in header
    assert "//   found on file: Memory Directory\n" in header


def test_the_proxy_types_and_names_are_those_root_s_generator_makes():
    def leaf(name, title, typename="Float_t", text=False):
        return LeafInfo(name, name, title, typename, "TLeafF", 1, None, name, text, False)

    assert proxygen.proxy_type(leaf("x", "x")) == "TFloatProxy"
    assert proxygen.proxy_type(leaf("x", "x[n]", "Long64_t")) == "TArrayLong64Proxy"
    assert proxygen.proxy_type(leaf("x", "x[]")) == "TArrayFloatProxy"
    assert proxygen.proxy_type(leaf("s", "s", "Char_t", text=True)) == "TArrayCharProxy"
    assert proxygen.proxy_type(leaf("c", "c[2][3][4]", "Int_t")) == (
        "TArrayProxy<TMultiArrayType<TArrayType<Int_t,4> ,3> >"
    )
    # The name's sizes and then the title's, as AnalyzeOldLeaf reads them both.
    assert proxygen.proxy_type(leaf("x[2]", "x[2][k]")) == (
        "TArrayProxy<TMultiArrayType<TArrayType<Float_t,-2> ,2> >"
    )
    assert proxygen.data_name("a.b:c<d>.") == "a_b_c_d_"
    assert proxygen.data_name("1st & *p") == "_1strfstp"


def test_a_branch_name_met_twice_is_read_once_with_root_s_warning(capsys):
    one = LeafInfo("x", "x", "x", "Float_t", "TLeafF", 1, None, "a", False, False)
    two = LeafInfo("x", "x", "x", "Float_t", "TLeafF", 1, None, "b", False, False)

    class Branch:
        def __init__(self, name, leaf):
            self.name, self.leaves = name, [leaf]

    class Tree:
        def _layout(self):
            return [Branch("a", one), Branch("b", two)]

    assert proxygen._descriptors(Tree()) == [("TFloatProxy", "x", "a")]
    assert 'The branch name "x" is duplicated.' in capsys.readouterr().err


def test_a_tree_of_objects_or_friends_is_not_one_root_s_header_is_written_for():
    assert proxygen.writes(_leaves())
    tree = ROOT.TTree("objects", "a tree of a vector")
    values = ROOT.std.vector["double"]()
    tree.Branch("values", values)
    assert not proxygen.writes(tree)
    other = _leaves()
    other.AddFriend(_leaves(), "f")
    assert not proxygen.writes(other)
    pair = ROOT.TTree("pair", "two leaves to a branch")
    pair.Branch("p", np.zeros(2, np.float32), "a/F:b/F")
    assert not proxygen.writes(pair)


def test_a_chain_s_proxy_says_it_is_one_and_a_header_beside_the_script_is_included(capsys):
    _ntuple("a.root", 5)
    chain = ROOT.TChain("ntuple")
    chain.Add("a.root")
    Path("withHeader.C").write_text("double withHeader() { return HALF * px; }\n")
    Path("withHeader.h").write_text("#define HALF 0.5\n")
    assert chain.MakeProxy("chained", "withHeader.C") == 1
    chain._xrd.close()
    header = Path("chained.h").read_text()
    assert "//   from TChain ntuple/" in header and "found on file" not in header
    assert '// Header needed by this particular proxy\n#include "withHeader.h"\n' in header


def test_a_header_differing_only_in_its_date_is_left_alone(monkeypatch):
    tree = _leaves()
    Path("s.C").write_text("double s() { return n; }\n")
    assert tree.MakeProxy("kept.h", "s.C") == 1
    first = Path("kept.h").read_text()
    stamp = first.replace("(at ", "(at Mon Jan  1 00:00:00 2001 or ")
    Path("kept.h").write_text(stamp)
    assert tree.MakeProxy("kept.h", "s.C") == 1
    assert Path("kept.h").read_text() == stamp  # only the date differs: not written again
    Path("s.C").write_text("double s() { return px; }\n")
    assert tree.MakeProxy("kept.h", "t.C") == 0  # no such script: nothing written
    assert Path("kept.h").read_text() == stamp


def test_what_the_generator_cannot_find_is_root_s_error_and_nothing_is_written(capsys):
    tree = _leaves()
    assert tree.MakeProxy("p", "missing.C") == 0
    assert "Error in <WriteProxy>: Can not find the user's script: missing.C" in (
        capsys.readouterr().err
    )
    Path("there.C").write_text("double there() { return 1; }\n")
    assert tree.MakeProxy("p", "there.C", "nocut.C") == 0
    assert "Can not find the user's cut script: nocut.C" in capsys.readouterr().err
    Path("noext").write_text("double noext() { return 1; }\n")
    assert tree.MakeProxy("p", "noext") == 0
    assert "User's script (noext) has no extension! Nothing will be written." in (
        capsys.readouterr().err
    )
    assert not Path("p.h").exists()


def test_a_draw_of_a_file_needs_its_selection_to_be_a_file_and_the_reverse(capsys):
    tree = _leaves()
    Path("there.C").write_text("double there() { return 1; }\n")
    assert tree.Draw("there.C", "n>1") == 0
    assert '"n>1" is not a file' in capsys.readouterr().err
    assert tree.Draw("there.C", "px") == 0
    assert '"px" is not a file' in capsys.readouterr().err
    assert tree.Draw("px", "there.C") == 0
    assert '"px" is not a file' in capsys.readouterr().err
    assert tree.Draw("px", "n>1", "goff") == 3  # formulas, as before


def test_a_draw_whose_proxy_is_not_written_processes_nothing(monkeypatch):
    tree = _leaves()
    Path("there.C").write_text("double there() { return 1; }\n")
    monkeypatch.setattr(proxygen, "write_proxy", lambda *args: None)
    assert tree.Draw("there.C+") == -1


def test_the_include_path_is_where_a_file_to_draw_is_also_found(tmp_path):
    (tmp_path / "inc").mkdir()
    (tmp_path / "inc" / "deep.C").write_text("double deep() { return 2; }\n")
    assert not ROOT.gSystem.IsFileInIncludePath("deep.C+")
    assert not ROOT.gSystem.IsFileInIncludePath("")
    # A formula with parentheses is not a macro's arguments: double32.C draws this one.
    assert not ROOT.gSystem.IsFileInIncludePath("(fD64-fF32)/(0.001)")
    assert not ROOT.gSystem.IsFileInIncludePath("inc/")
    ROOT.gSystem.AddIncludePath(f"-I{tmp_path / 'inc'}")
    try:
        found = ROOT.TString()
        assert ROOT.gSystem.IsFileInIncludePath("deep.C++g(1, 2)", found)
        assert str(found).endswith("inc/deep.C")
        assert ROOT.gSystem.IsFileInIncludePath("deep.C", None)
    finally:
        ROOT.gSystem.SetIncludePath("")
    assert ROOT.gSystem._aclic_split("a.C+O(3)") == ("a.C", "+O")


# -- the proxies themselves ------------------------------------------------------------------


class _Tree:
    """As much of a tree as a director reads: its branches' leaves and their values."""

    def __init__(self, values: dict[str, Any], titles: dict[str, str]) -> None:
        self.values, self.titles = values, titles
        self._read_entry = -1

    def _branch_info(self, name: str) -> Any:
        if name not in self.titles:
            return None
        leaf = LeafInfo(name, f"{name}.col", self.titles[name], "Float_t", "TLeafF", 1, None,
                        name, False, False)  # fmt: skip
        return type("Branch", (), {"leaves": [leaf]})()

    def _current(self, column: str) -> Any:
        return self.values[column]

    def GetLineColor(self) -> int:
        return 2

    def GetLineWidth(self) -> int:
        return 1

    GetLineStyle = GetFillStyle = GetMarkerStyle = GetMarkerColor = GetFillColor = GetLineWidth

    def GetMarkerSize(self) -> float:
        return 1.0


def _numbers() -> tuple[Any, Any, Any]:
    tree = _Tree({"x.col": 2.5, "k.col": 7, "b": 1}, {"x": "x", "k": "k"})
    director = proxies.TBranchProxyDirector(tree)
    return (proxies.TFloatProxy(director, "x"), proxies.TIntProxy(director, "k"),
            proxies.TBoolProxy(director, "b"))  # fmt: skip


def test_a_number_s_proxy_converts_to_its_number():
    x, k, flag = _numbers()
    assert (float(x), int(k), bool(flag), round(x), round(x, 1)) == (2.5, 7, True, 2, 2.5)
    assert [1, 2, 3, 4, 5, 6, 7, 8][k] == 8
    assert x.GetBranchName() == "x" and repr(x) == "<TFloatProxy of 'x'>"
    with pytest.raises(TypeError):
        hash(x)


def test_a_number_s_proxy_takes_part_in_arithmetic_from_either_side():
    x, k, _ = _numbers()
    assert (x + 1, 1 + x, x - k, 10 - x, x * 2, 2 * x, x / 2, 5 / x) == (
        3.5, 3.5, -4.5, 7.5, 5.0, 5.0, 1.25, 2.0)
    assert (k // 2, 15 // k, k % 4, 15 % k, k**2, 2**k) == (3, 2, 3, 1, 49, 128)


def test_a_number_s_proxy_takes_part_in_bitwise_operations_from_either_side():
    _, k, _ = _numbers()
    assert (k & 3, 1 & k, k | 8, 8 | k, k ^ 1, 1 ^ k) == (3, 1, 15, 15, 6, 6)
    assert (k << 1, 1 << k, k >> 1, 256 >> k, ~k) == (14, 128, 3, 2, -8)


def test_a_number_s_proxy_compares_and_negates_as_its_number():
    x, k, _ = _numbers()
    assert (x < 3, x <= 2.5, x > k, x >= 2, x == 2.5, x != 2.5) == (True, True, False, True,
                                                                     True, False)
    assert (-x, +x, abs(-k + 0)) == (-2.5, 2.5, 7)


def test_an_array_s_proxy_is_indexed_counted_and_walked_a_row_at_a_time(capsys):
    tree = _Tree({"m.col": np.arange(6.0), "v.col": np.arange(3.0), "w.col": np.arange(4.0)},
                 {"m": "m[2][3]", "v": "v[n]", "w": "w[2][k]"})  # fmt: skip
    director = proxies.TBranchProxyDirector(tree)
    m = proxies.TArrayProxy[proxies.TArrayType[float, 3]](director, "m")
    assert m.GetEntries() == 2 and len(m) == 2 and m[1][2] == 5.0 and m.At(0)[1] == 1.0
    v = proxies.TArrayDoubleProxy(director, "v")
    assert list(v) == [0.0, 1.0, 2.0] and v[2] == 2.0
    assert proxies.TArrayFloatProxy(director, "w").GetEntries() == 4  # sizes not all known
    assert proxies.TMultiArrayType[int, 2] is proxies.TMultiArrayType
    m.Print()
    assert capsys.readouterr().out == "fBranchName m\n"
    lone = proxies.TArrayIntProxy(proxies.TBranchProxyDirector(_Tree({"z": [4, 5]}, {})), "z")
    assert list(lone) == [4, 5]  # a branch the tree cannot describe is read by its name


def test_a_text_proxy_is_its_string_or_its_bytes():
    tree = _Tree({"s.col": "abc", "b.col": b"xy"}, {"s": "s", "b": "b"})
    director = proxies.TBranchProxyDirector(tree)
    s, b = proxies.TArrayCharProxy(director, "s"), proxies.TArrayCharProxy(director, "b")
    assert (str(s), s.c_str(), s[1], s.At(7), str(b)) == ("abc", "abc", ord("b"), 0, "xy")


def test_the_director_points_its_proxies_at_a_tree_and_an_entry():
    class Pointer:
        def __init__(self, held):
            self.held = held

        def __deref__(self):
            return self.held

    first, second = _Tree({}, {}), _Tree({}, {})
    director = proxies.TBranchProxyDirector(Pointer(first), 3)
    assert director.GetTree() is first and director.GetReadEntry() == 3
    assert director.SetTree(Pointer(second)) is first and director.GetReadEntry() == -1
    director.SetReadEntry(4)
    assert second._read_entry == 4
    alone = proxies.TBranchProxyDirector()
    alone.SetReadEntry(1)
    assert alone.GetReadEntry() == 1


def test_the_histogram_a_proxy_fills_is_root_s_htemp():
    director = proxies.TBranchProxyDirector(_Tree({}, {}))
    made = director.CreateHistogram("e")
    assert (made.GetName(), made.GetNbinsX(), made.GetXaxis().CanExtend()) == ("htemp", 100, True)
    assert made.GetSumw2N() > 0 and made.GetLineColor() == 2 and made.GetDirectory() is None
    ROOT.TCanvas("c", "c")
    assert director.CreateHistogram("same").GetXaxis().GetXmax() == pytest.approx(1.0)
    shown = ROOT.TH1F("shown", "shown", 7, -3, 4)
    graphics_hook.install()  # drawn onto the pad, as in a session
    ROOT.TLine(0, 0, 1, 1).Draw()  # not a histogram: passed over
    shown.Draw("same")  # beside the line, not clearing it
    same = director.CreateHistogram("same")
    assert (same.GetNbinsX(), same.GetXaxis().GetXmin(), same.GetXaxis().CanExtend()) == (
        7, -3.0, False)
