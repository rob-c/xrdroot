"""A clones array written field by field: a base's fields each in its place, or a refusal.

``TStreamerInfo::WriteBufferClones`` writes a base class's members each for
every object, so reading such an array takes each base apart into its own
fields - and a base that streams itself has no fields to take, which makes
the array unreadable that way.
"""

from __future__ import annotations

from xrdroot.file import open_root
from xrdroot.interp import _fields
from xrdroot.pycint.execute import run_source
from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.streamers import Member
from xrdroot.wclasses import checksum


class _Source:
    def __init__(self, described):
        self.described = described

    def streamers(self):
        return self.described


def test_a_base_that_streams_itself_has_no_fields_to_read_one_by_one():
    source = _Source({"Held": {"TList": Member("TList", "", 0, "BASE", 0)}})
    assert _fields("Held", source, ()) is None


def test_a_base_of_plain_members_reads_its_fields_into_its_own_dictionary():
    source = _Source({
        "Held": {"Base": Member("Base", "", 0, "BASE", 0), "fX": Member("fX", "", 8, "double", 0)},
        "Base": {"fN": Member("fN", "", 3, "int", 0)},
    })  # fmt: skip
    labels = [label for label, _step in _fields("Held", source, ())]
    assert labels == ["Base", "fX"]


def test_an_array_member_counts_its_length_in_the_checksum():
    element = ("TStreamerBasicType", "fA", "", 28, 24, 3, 1, (3, 0, 0, 0, 0), "double", ())
    plain = ("TStreamerBasicType", "fA", "", 8, 8, 0, 0, (0, 0, 0, 0, 0), "double", ())
    assert checksum("A", (element,)) == (checksum("A", (plain,)) * 3 + 3) & 0xFFFFFFFF


def test_a_container_each_object_holds_is_in_one_record_for_them_all(tmp_path):
    """``BigTrack::fHits`` of ``roottest/root/io/bigevent``, a ``vector<int>``: ROOT streams the
    member of every object inside one record, with a count for each object and no more."""
    run_source(
        """
#include <vector>
#include <string>
#include "TClonesArray.h"
class HitsBase : public TObject { public: std::vector<int> fHits; ClassDef(HitsBase, 1) };
class HitsTrack : public HitsBase { public: int fN; std::vector<std::string> fNames;
  std::string fOne;
  ClassDef(HitsTrack, 1) };
class HitsEvent : public TObject { public: TClonesArray *fTracks; TClonesArray *fNone;
  HitsEvent() : fTracks(0), fNone(0) {}
  ClassDef(HitsEvent, 1) };
void hits_write(const char *name) {
  HitsEvent e; e.fTracks = new TClonesArray("HitsTrack", 3);
  e.fNone = new TClonesArray("HitsTrack", 3);
  for (int i = 0; i < 3; ++i) { HitsTrack *t = new ((*e.fTracks)[i]) HitsTrack();
    t->fN = i + 5; t->fOne = "o";
    for (int j = 0; j < i; ++j) { t->fHits.push_back(10 * i + j); t->fNames.push_back("n"); } }
  TFile f(name, "RECREATE"); e.Write("e"); }
""",
        "hits.C",
    )
    path = str(tmp_path / "hits.root")
    DECLARED["hits_write"](path)
    event = open_root(path)["e"]
    tracks = event["fTracks"]
    assert (list(event["fNone"]), [one["fOne"] for one in tracks]) == ([], ["o", "o", "o"])
    assert [list(one["HitsBase"]["fHits"]) for one in tracks] == [[], [10], [20, 21]]
    assert [one["fN"] for one in tracks] == [5, 6, 7]
    assert [one["fNames"] for one in tracks] == [[], ["n"], ["n", "n"]]
