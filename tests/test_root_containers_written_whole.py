"""Members marked ``//||``: their containers are written one object after another.

A comment that starts with ``||`` has a member left unsplit in a tree, and ROOT then writes a
container of objects *object-wise* too: the record's version says no member-wise bit, a map is its
keys and values in turn with no pair round them, and a container inside another has no record of
its own. ``roottest/root/io/bigevent``'s ``Event`` is full of them.

The bytes are those ROOT 6.40.04 wrote of the same objects, each class's dictionary made by its own
``rootcling``; only where a member-wise map names the version of its pairs do they differ, and
there either checksum reads: ROOT's is of libc++'s own declaration of the pair, ours of the pair's
description in the file.
"""

from __future__ import annotations

import weakref
from pathlib import Path
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.file import open_root
from xrdroot.pycint.execute import run_source
from xrdroot.pycxx.runtime.namespace import DECLARED

FLAT = r"""
#include <vector>
#include <list>
#include <map>
#include <set>
#include <string>
#include "TObject.h"
#include "TNamed.h"
class A { public: int x; float y; A(int a=0):x(a),y(a*0.5f){} virtual ~A(){}
  bool operator<(const A&o) const {return x<o.x;} ClassDef(A,2) };
class P : public TObject { public:
 std::vector<A> v; //|| v
 std::map<int,A> m; //|| m
 std::map<std::string,int> ms; //|| ms
 std::vector<std::pair<int,float> > vp; //|| vp
 std::list<std::string*> ls;
 std::vector<std::string*> vs; //|| vs
 std::set<A> s; //|| s
 std::map<int,A> n;
 std::vector<A*> va; //|| va
 std::map<int,std::string*> mp;
 std::vector<TNamed> vn; //|| vn
 ClassDef(P,1) };
void flat_write(const char *f) {
  P p; p.v={A(1),A(2)}; p.m[3]=A(4); p.m[5]=A(6); p.ms["ab"]=7; p.ms["c"]=8;
  p.vp.push_back({9,1.5f}); p.vp.push_back({10,2.5f});
  p.ls.push_back(new std::string("one")); p.ls.push_back(new std::string("two"));
  p.vs.push_back(new std::string("three")); p.s.insert(A(11)); p.n[12]=A(13);
  p.va.push_back(new A(14)); p.mp[15]=new std::string("four"); p.vn.push_back(TNamed("n","t"));
  TFile o(f,"RECREATE","",0); p.Write("p"); o.Close(); }
void flat_read(const char *f) {
  TFile i(f); P *p=(P*)i.Get("p");
  printf("%d %d %d %g\n",(int)p->v.size(),p->v[1].x,(int)p->m.size(),p->m[5].y);
  printf("%d %g\n",p->ms["c"],p->vp[1].second);
  for(auto s:p->ls) printf("%s\n",s->c_str());
  printf("%s %d %d\n",p->vs[0]->c_str(),(int)p->s.size(),p->n[12].x);
  printf("%d %s %s\n",p->va[0]->x,p->mp[15]->c_str(),p->vn[0].GetTitle()); }
"""

NESTED = r"""
#include <vector>
#include <map>
#include <string>
#include "TObject.h"
class A { public: int x; float y; A(int a=0):x(a),y(a*0.5f){} virtual ~A(){} ClassDef(A,2) };
class P : public TObject { public:
 std::map<int,std::vector<int> > mv; //|| mv
 std::map<int,std::vector<A> > ma; //|| ma
 std::vector<std::vector<A> > va; //|| va
 std::map<int,std::string*> mp; //|| mp
 std::map<std::string,A*> mo; //|| mo
 std::map<int,double> md; //|| md
 std::multimap<int,std::string> mm; //|| mm
 std::map<int,A> arr[2]; //|| arr
 std::map<int,A> *pm; //|| pm
 ClassDef(P,1) };
void nested_write(const char *f) {
  P p; p.pm=new std::map<int,A>; (*p.pm)[1]=A(2); p.mv[3].push_back(4); p.mv[3].push_back(5);
  p.ma[6].push_back(A(7)); p.ma[6].push_back(A(8));
  std::vector<A> a; a.push_back(A(9)); p.va.push_back(a); p.mp[10]=new std::string("ten");
  p.mo["k"]=new A(11); p.md[12]=13.5; p.mm.insert(std::make_pair(14,std::string("fourteen")));
  p.arr[1][15]=A(16); TFile o(f,"RECREATE","",0); p.Write("p"); o.Close(); }
void nested_read(const char *f) {
  TFile i(f); P *p=(P*)i.Get("p");
  printf("%d %d %d\n",p->mv[3][1],p->ma[6][1].x,p->va[0][0].x);
  printf("%s %d %g\n",p->mp[10]->c_str(),p->mo["k"]->x,p->md[12]);
  printf("%d %g %d\n",(int)p->arr[0].size(),p->arr[1][15].y,(int)p->pm->size()); }
"""

ARRAYS = r"""
#include <vector>
#include <map>
#include <string>
#include "TObject.h"
class Ar { public: int x; float y; Ar(int a=0):x(a),y(a*0.5f){} virtual ~Ar(){} ClassDef(Ar,2) };
class Qr : public TObject { public:
 std::vector<double> d[3]; std::map<int,Ar> m[2]; std::vector<Ar> *v[2];
 std::vector<Ar> w[2]; //|| w
 std::map<int,Ar> wm[2]; //|| wm
 std::vector<std::pair<std::string,int> > vp; //|| vp
 std::vector<std::vector<Ar*> > vvp; //|| vvp
 std::string s[2];
 ClassDef(Qr,1) };
void arrays_write(const char *f) {
  Qr q; q.v[0]=new std::vector<Ar>; q.v[1]=new std::vector<Ar>; q.v[1]->push_back(Ar(4));
  q.d[1].push_back(2.5); q.m[1][3]=Ar(5); q.w[0].push_back(Ar(6));
  q.wm[1][7]=Ar(8); q.vp.push_back({"nine",9});
  q.vvp.resize(2); q.vvp[1].push_back(new Ar(10)); q.s[1]="eleven";
  TFile o(f,"RECREATE"); q.Write("p"); }
void arrays_read(const char *f) {
  TFile i(f); Qr *q=(Qr*)i.Get("p");
  printf("%d %d %g\n",(int)q->d[0].size(),(int)q->d[1].size(),q->d[1][0]);
  printf("%d %d %d\n",(int)q->v[0]->size(),q->v[1]->at(0).x,q->w[0][0].x);
  printf("%d %d\n",(int)q->m[0].size(),q->m[1][3].x); }
"""

#: What ROOT wrote of the object ``flat_write`` makes.
FLAT_ROOT = """
40 00 01 60 00 01 00 01 00 00 00 00 00 00 00 00 40 00 00 22 00 0a 00 00
00 02 40 00 00 0a 00 02 00 00 00 01 3f 00 00 00 40 00 00 0a 00 02 00 00
00 02 3f 80 00 00 40 00 00 2a 00 0a 00 00 00 02 00 00 00 03 40 00 00 0a
00 02 00 00 00 04 40 00 00 00 00 00 00 05 40 00 00 0a 00 02 00 00 00 06
40 40 00 00 40 00 00 13 00 0a 00 00 00 02 02 61 62 00 00 00 07 01 63 00
00 00 08 40 00 00 2a 00 0a 00 00 00 02 40 00 00 0e 00 00 69 03 29 78 00
00 00 09 3f c0 00 00 40 00 00 0e 00 00 69 03 29 78 00 00 00 0a 40 20 00
00 40 00 00 0e 00 0a 00 00 00 02 03 6f 6e 65 03 74 77 6f 40 00 00 0c 00
0a 00 00 00 01 05 74 68 72 65 65 40 00 00 14 00 0a 00 00 00 01 40 00 00
0a 00 02 00 00 00 0b 40 b0 00 00 40 00 00 1e 40 0a 00 00 0b 5f b7 52 00
00 00 01 00 00 00 0c 40 00 00 0a 00 02 00 00 00 0d 40 d0 00 00 40 00 00
1e 00 0a 00 00 00 01 40 00 00 14 ff ff ff ff 41 00 40 00 00 0a 00 02 00
00 00 0e 40 e0 00 00 40 00 00 1b 40 0a 00 00 0b 5f b7 52 00 00 00 01 00
00 00 0f 40 00 00 07 00 0a 04 66 6f 75 72 40 00 00 1a 00 0a 00 00 00 01
40 00 00 10 00 01 00 01 00 00 00 00 00 00 00 00 01 6e 01 74
"""
#: What ROOT wrote of the object ``nested_write`` makes.
NESTED_ROOT = """
40 00 01 0f 00 01 00 01 00 00 00 00 00 00 00 00 40 00 00 16 00 0a 00 00
00 01 00 00 00 03 00 00 00 02 00 00 00 04 00 00 00 05 40 00 00 2a 00 0a
00 00 00 01 00 00 00 06 00 00 00 02 40 00 00 0a 00 02 00 00 00 07 40 60
00 00 40 00 00 0a 00 02 00 00 00 08 40 80 00 00 40 00 00 18 00 0a 00 00
00 01 00 00 00 01 40 00 00 0a 00 02 00 00 00 09 40 90 00 00 40 00 00 0e
00 0a 00 00 00 01 00 00 00 0a 03 74 65 6e 40 00 00 20 00 0a 00 00 00 01
01 6b 40 00 00 14 ff ff ff ff 41 00 40 00 00 0a 00 02 00 00 00 0b 40 b0
00 00 40 00 00 12 00 0a 00 00 00 01 00 00 00 0c 40 2b 00 00 00 00 00 00
40 00 00 13 00 0a 00 00 00 01 00 00 00 0e 08 66 6f 75 72 74 65 65 6e 40
00 00 1c 00 0a 00 00 00 00 00 00 00 01 00 00 00 0f 40 00 00 0a 00 02 00
00 00 10 41 00 00 00 40 00 00 18 00 0a 00 00 00 01 00 00 00 01 40 00 00
0a 00 02 00 00 00 02 3f 80 00 00
"""
#: ROOT's checksum of ``pair<int,A>`` as libc++ declares it.
ROOTS_PAIR = bytes.fromhex("0b5fb752")


def _written(path: Path) -> bytes:
    """The bytes of the object under the key ``p``, which the file holds uncompressed."""
    key = ROOT.TFile(str(path)).GetKey("p")
    start = key.GetSeekKey() + key.GetKeylen()
    return path.read_bytes()[start : start + key.GetObjlen()]


def _ours(written: bytes, root: str) -> bytes:
    """ROOT's bytes with each member-wise map naming its pairs' version as ``written`` does."""
    made = bytearray.fromhex(root)
    at = made.find(ROOTS_PAIR)
    while at >= 0:
        made[at : at + 4] = written[at : at + 4]
        at = made.find(ROOTS_PAIR, at + 4)
    return bytes(made)


@pytest.mark.parametrize(
    ("source", "name", "root", "told"),
    [
        (FLAT, "flat", FLAT_ROOT,
         ["2 2 2 3", "8 2.5", "one", "two", "three 1 13", "14 four t"]),
        (NESTED, "nested", NESTED_ROOT, ["5 8 9", "ten 11 13.5", "0 8 1"]),
        (ARRAYS, "arrays", None, ["0 1 2.5", "0 4 6", "0 5"]),
    ],
)  # fmt: skip
def test_containers_of_a_member_marked_to_stay_whole_are_written_and_read_as_root_does(
    source: str, name: str, root: str | None, told: list[str], tmp_path: Path, capsys: Any
) -> None:
    run_source(source, f"{name}_whole.C")
    path = tmp_path / f"{name}.root"
    DECLARED[f"{name}_write"](str(path))
    if root is not None:
        written = _written(path)
        assert written.hex(" ") == _ours(written, root).hex(" ")
    capsys.readouterr()
    DECLARED[f"{name}_read"](str(path))
    assert capsys.readouterr().out.split("\n")[:-1] == told


def _told(value: Any) -> Any:
    """What was read with each object of the program's as its number, and a map as its pairs."""
    if isinstance(value, dict):
        return value["x"] if "x" in value else list(map(_told, value.items()))
    if isinstance(value, tuple):
        return tuple(map(_told, value))
    held = hasattr(value, "__len__") and not isinstance(value, str)
    return list(map(_told, value)) if held else value


@pytest.mark.parametrize(
    ("source", "name", "members"),
    [
        (FLAT, "flat", {
            "v": [1, 2], "vp": [(9, 1.5), (10, 2.5)], "m": [(3, 4), (5, 6)], "n": [(12, 13)],
            "ms": [("ab", 7), ("c", 8)], "mp": [(15, "four")], "ls": ["one", "two"],
            "vs": ["three"],
        }),
        (NESTED, "nested", {
            "va": [[9]], "mo": [("k", 11)], "arr": [[], [(15, 16)]], "mm": [(14, "fourteen")],
            "pm": [(1, 2)], "ma": [(6, [7, 8])], "mv": [(3, [4, 5])],
        }),
        (ARRAYS, "arrays", {
            "d": [[], [2.5], []], "m": [[], [(3, 5)]], "v": [[], [4]], "w": [[6], []],
            "wm": [[], [(7, 8)]], "vp": [("nine", 9)], "vvp": [[], [10]],
            "s": ["", "eleven"],
        }),
    ],
)  # fmt: skip
def test_the_members_are_read_by_the_description_the_file_has_of_them(
    source: str, name: str, members: dict[str, Any], tmp_path: Path
) -> None:
    """With no class of the program's to say what they are: a file calls every container's type
    500, an array of them and a pointer to one too, and says nothing of ``pair<int,A>``."""
    run_source(source, f"{name}_whole.C")
    path = tmp_path / f"{name}.root"
    DECLARED[f"{name}_write"](str(path))
    found = open_root(str(path))["p"]
    assert {member: _told(found[member]) for member in members} == members


def test_a_file_says_500_of_every_container_and_the_class_what_each_is(
    tmp_path: Path, capsys: Any
) -> None:
    """``TStreamerSTL::Streamer`` writes ``kStreamer`` for an array of containers and a pointer
    to one as for any other, and gives each the type its length and star say as it reads it."""
    run_source(ARRAYS, "arrays_types.C")
    path = str(tmp_path / "types.root")
    DECLARED["arrays_write"](path)
    run_source(
        """
void types_read(const char *name) { TFile f(name);
  for (auto o : *f.GetStreamerInfoList()) if (!strcmp(o->GetName(), "Qr"))
    for (auto e : *((TStreamerInfo*)o)->GetElements()) { auto s = (TStreamerElement*)e;
      printf("%s=%d ", s->GetName(), s->GetType()); } }
""",
        "types.C",
    )
    DECLARED["types_read"](path)
    assert capsys.readouterr().out.split() == [
        "TObject=66", "d=320", "m=320", "v=91", "w=320", "wm=320", "vp=300", "vvp=300",
        "s=320",
    ]  # fmt: skip
    with open_root(path) as file:
        filed = {name: one.stype for name, one in file._source.streamers()["Qr"].items()}
    assert {filed[name] for name in ("d", "m", "v", "w", "wm", "vp", "vvp", "s")} == {500}


def test_a_map_s_key_may_point_at_an_axis(tmp_path: Path, capsys: Any) -> None:
    """``map<TAxis*,int>`` of ``roottest/root/io/bigevent``, held and pointed at: each key is
    made the axis it was, which is what an object is in a map by."""
    run_source(
        """
#include <map>
#include "TAxis.h"
class AxisKeyed : public TObject { public: std::map<TAxis*,int> held; std::map<TAxis*,int> *to;
  int n; TAxis *run; //[n]
  AxisKeyed() : to(0), n(0), run(0) {} ClassDef(AxisKeyed, 1) };
void axes_write(const char *name) {
  AxisKeyed k; k.to = new std::map<TAxis*,int>;
  Double_t edges[3] = {1, 2, 5}; TAxis *uneven = new TAxis(2, edges); uneven->SetName("uneven");
  uneven->SetLabelSize(0.5); k.held[new TAxis(4, 0, 8)] = 1; (*k.to)[uneven] = 2;
  k.n = 2; k.run = new TAxis[2]; k.run[1].Set(7, 0., 1.);
  TFile f(name, "RECREATE"); k.Write("k"); }
void axes_read(const char *name) {
  TFile f(name); AxisKeyed *k = (AxisKeyed*)f.Get("k");
  for (auto &p : k->held) printf("%d %g %d\\n", p.first->GetNbins(), p.first->GetXmax(), p.second);
  for (auto &p : *k->to) printf("%s %g %g %d\\n", p.first->GetName(), p.first->GetBinCenter(2),
                                p.first->GetLabelSize(), p.second);
  printf("%d %d\\n", k->run[0].GetNbins(), k->run[1].GetNbins()); }
""",
        "axes.C",
    )
    path = str(tmp_path / "axes.root")
    DECLARED["axes_write"](path)
    DECLARED["axes_read"](path)
    assert capsys.readouterr().out == "4 8 1\nuneven 3.5 0.5 2\n1 7\n"


def test_a_container_of_pointers_to_const_objects_holds_the_objects(
    tmp_path: Path, capsys: Any
) -> None:
    """``vector<const Normal*>`` of ``roottest/root/io/const``, whose class is ``Normal``."""
    run_source(
        """
#include <vector>
class NormalOne { public: int n; NormalOne(int a=0) : n(a) {} };
class ConstHolder : public TObject { public: std::vector<const NormalOne*> v1;
  ClassDef(ConstHolder, 1) };
void const_write(const char *name) { ConstHolder h; h.v1.push_back(new NormalOne(5));
  TFile f(name, "RECREATE"); h.Write("h"); }
void const_read(const char *name) { TFile f(name); auto h = (ConstHolder*)f.Get("h");
  printf("%d %d\\n", (int)h->v1.size(), h->v1[0]->n); }
""",
        "const_holder.C",
    )
    path = str(tmp_path / "const.root")
    DECLARED["const_write"](path)
    DECLARED["const_read"](path)
    assert capsys.readouterr().out == "1 5\n"
    assert open_root(path)["h"]["v1"] == [{"n": 5}]


def test_asking_a_file_for_a_whole_object_does_not_keep_its_source(tmp_path: Path) -> None:
    """The cache of a class's whole-object reader must not point back at the file."""
    run_source(FLAT, "whole_cache.C")
    path = tmp_path / "flat.root"
    DECLARED["flat_write"](str(path))
    opened = open_root(str(path))
    source = opened._source
    reference = weakref.ref(source)
    found = opened["p"]
    assert found is not None
    del found, opened, source
    assert reference() is None
