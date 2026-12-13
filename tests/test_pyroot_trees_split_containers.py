"""An object with containers among its members, split, filled, and read back whole.

What is asserted of the branches - their names, leaves, split levels, bits and byte counts -
is what ROOT 6.40 writes for the same macro, its own dump of both files being the same.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from pyrootsupport import fresh
from xrdroot import pyroot as ROOT
from xrdroot.pycint.execute import run_source
from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.pyroot.trees.reader import _unflattened


@pytest.fixture(autouse=True)
def _isolated(tmp_path: Path) -> Iterator[None]:
    saved = dict(DECLARED)
    yield from fresh(tmp_path)
    DECLARED.clear()
    DECLARED.update(saved)


WRITTEN = """
#include <string>
#include <vector>
struct Inner { double a = 1; std::vector<float> w = {4, 5}; };
struct Hit {
    double time = 1;
    std::vector<double> v = {1, 2, 3};
    std::vector<std::string> s = {"a", "bc"};
    std::vector<std::vector<int>> n = {{1, 2}, {3}};
    Inner inner;
    std::string z = "zed";
};
struct Late : Hit { int more = 5; };
void written() {
    TFile f("hits.root", "recreate");
    TTree t("t", "t");
    Hit hit;
    Late late;
    t.Branch("b1.", &hit);
    t.Branch("c", &hit);
    t.Branch("d.", &late);
    hit.time = 7; hit.inner.a = 2; hit.inner.w.push_back(8); late.more = 6; late.time = 11;
    t.Fill();
    hit.time = 8; hit.v.clear(); hit.s.push_back("q"); hit.z = "end";
    t.Fill();
    for (auto *leaf : *t.GetListOfLeaves())
        printf("%s|%s\\n", leaf->GetName(), ((TLeaf *) leaf)->GetTypeName());
    t.Write();
}
"""

#: What ROOT prints of the leaves of one ``Hit``, after their branch's name.
LEAVES = """{0}time|Double_t
{0}v|vector<double>
{0}s|vector<string>
{0}n|vector<vector<int> >
{0}inner.a|Double_t
{0}inner.w|vector<float>
{0}z|string
"""

READ = """
void read() {
    TFile f("hits.root");
    TTreeReader reader("t", &f);
    TTreeReaderValue<Hit> b(reader, "b1."), c(reader, "c");
    TTreeReaderValue<Late> d(reader, "d.");
    while (reader.Next()) {
        for (Hit *hit : {b.Get(), c.Get(), (Hit *) d.Get()})
            printf("%g %zu %zu %g %zu %s|", hit->time, hit->v.size(), hit->s.size(),
                   hit->inner.a, hit->inner.w.size(), hit->z.c_str());
        printf("%d\\n", d->more);
    }
}
"""


def test_containers_are_branches_of_the_split_object_as_root_writes_them(
    capfd: pytest.CaptureFixture[str],
) -> None:
    run_source(WRITTEN, "written.C")
    printed = capfd.readouterr().out
    assert printed.startswith("b1.|Hit\n" + LEAVES.format("b1.") + "c|Hit\n" + LEAVES.format(""))
    tree = ROOT.TFile("hits.root").t
    assert [branch.GetName() for branch in tree.GetBranch("b1.").GetListOfBranches()] == [
        "b1.time", "b1.v", "b1.s", "b1.n", "b1.inner", "b1.z"]  # fmt: skip
    bytes_of = {name: int(tree.GetBranch(name).GetTotBytes()) for name in ("b1.v", "b1.n", "z")}
    assert bytes_of == {"b1.v": 128, "b1.n": 144, "z": 101}


def test_a_reader_is_given_the_split_object_whole(capfd: pytest.CaptureFixture[str]) -> None:
    run_source(WRITTEN, "written.C")
    capfd.readouterr()
    run_source(READ, "read.C")
    assert capfd.readouterr().out == (
        "7 3 2 2 3 zed|7 3 2 2 3 zed|11 3 2 1 2 zed|6\n"
        "8 0 3 2 3 end|8 0 3 2 3 end|11 3 2 1 2 zed|6\n"
    )


def test_the_members_of_a_split_object_nest_as_its_class_does() -> None:
    row = {"b.x": 1, "b.in.a": 2, "b.Base": {"in.c": 3}, "b.m[2]": [4, 5]}
    assert _unflattened(row, "b.") == {
        "x": 1, "in": {"a": 2}, "Base": {"in": {"c": 3}}, "m": [4, 5]}  # fmt: skip
    assert _unflattened({"x": 1}, "top") == {"x": 1}
