"""``TTree::AutoSave``: the tree's own record written part way, and what counts it.

ROOT saves a tree at its first autoflush - ``TTree::Fill`` sets ``fAutoSave`` to the
entries it flushed at, writes the tree's key and the file's streamer info, and the
``Write`` that follows is the next cycle of it. Every number here was measured on the
ROOT 6.40.04 oracle, with ``billt.C`` - a ``TH1F`` branch of 10000 entries, a 64000-byte
basket, uncompressed - whose file it also names record by record.
"""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot
from xrdroot.pyroot import TH1F, TFile, TTree

#: What ``TFile::GetBytesWritten`` answers just before ``TTree::Write``: every basket that
#: filled, the tree ``AutoSave`` wrote at the first autoflush and the file's streamer info.
ORACLE_BEFORE = 42935844

#: The offset, in bytes, of each record of the file the oracle wrote for the tree below:
#: its key list and basket, the tree ``AutoSave`` wrote at the first autoflush, the
#: streamer info behind it, the tree the final ``Write`` wrote, and the tail.
ORACLE = {
    "kfile": 100,
    "first_basket": 276,
    "auto_saved_tree": (30009398, 12032),
    "streamer_info": (30021430, 22985),
    "written_tree": (45430758, 12104),
    "keys_list": (45442862, 166),
    "free_segments": (45443028, 84),
}
#: What ``TFile::GetBytesWritten`` answers once ``TTree::Write`` has returned, and the
#: file it leaves on disk.
ORACLE_BYTES = 45442825
ORACLE_SIZE = 45443112
#: ``TTree::GetAutoFlush`` and ``GetAutoSave`` once the tree has saved itself: the entries
#: the first autoflush came at.
ORACLE_FLUSH = 6608


def _billt_entries() -> list[float]:
    """The values ``billt.C`` fills its histogram with, from its own seed."""
    from xrdroot.pyroot import gRandom

    gRandom.SetSeed(1)
    return [2 * gRandom.Rndm() for _ in range(10000)]


def _tree_of_histograms(compress: int = 0, name: str = "billt_root.root"):
    """A file, and the tree ``billt.C`` makes in it: one ``TH1F`` branch, 64000 a basket."""
    made = TFile(name, "recreate", "bill benchmark with trees", compress)
    histogram = TH1F("h", "h", 1000, -3, 3)
    tree = TTree("T", "test bill")
    tree.Branch("event", "TH1F", histogram, 64000, 0)
    return made, histogram, tree


def _filled(made, histogram, tree, values, stop=None):
    for at, value in enumerate(values):
        if stop is not None and at == stop:
            break
        histogram.SetName(f"h{at}")
        histogram.Fill(value)
        tree.Fill()


def _record_at(path, seek: int, nbytes: int):
    """Which record starts ``seek`` bytes into the file, and how long it says it is."""
    from xrdroot.buffer import Buffer
    from xrdroot.file import Key

    with open(path, "rb") as handle:
        handle.seek(seek)
        raw = handle.read(nbytes)
    key = Key(Buffer(raw))
    return key.nbytes, key.name, key.classname


def _assert_records(path):
    """The oracle's own record map: where each record starts and how long it says it is."""
    size, name, classname = _record_at(path, *ORACLE["auto_saved_tree"])
    assert (name, classname, size) == ("T", "TTree", ORACLE["auto_saved_tree"][1])
    size, name, classname = _record_at(path, *ORACLE["streamer_info"])
    assert (name, classname, size) == ("StreamerInfo", "TList", ORACLE["streamer_info"][1])
    size, name, classname = _record_at(path, *ORACLE["written_tree"])
    assert (name, classname, size) == ("T", "TTree", ORACLE["written_tree"][1])
    size, name, _classname = _record_at(path, *ORACLE["keys_list"])
    assert (name, size) == ("billt_root.root", ORACLE["keys_list"][1])  # the top directory's
    size, name, _classname = _record_at(path, *ORACLE["free_segments"])
    assert (name, size) == ("billt_root.root", ORACLE["free_segments"][1])  # and its free list


def test_a_tree_saves_itself_at_its_first_autoflush_as_root_does(tmp_path, monkeypatch):
    """The first autoflush writes the tree's key and the streamer info, and both count."""
    monkeypatch.chdir(tmp_path)
    made, histogram, tree = _tree_of_histograms()
    _filled(made, histogram, tree, _billt_entries())
    before = made.GetBytesWritten()
    # the fill wrote it, not the Write behind: the baskets, the record and the streamer info
    assert before == ORACLE_BEFORE
    assert tree.Write() > 0
    assert made.GetBytesWritten() == ORACLE_BYTES
    # what the autoflush flushed at is what the tree saves itself every from then on
    assert tree.GetAutoFlush() == ORACLE_FLUSH
    assert tree.GetAutoSave() == ORACLE_FLUSH
    made.Close()
    path = tmp_path / "billt_root.root"
    assert path.stat().st_size == ORACLE_SIZE
    # the record ``AutoSave`` wrote is where the oracle's is: the first cluster of baskets,
    # then the streamer info, then the rest of the baskets, then the tree ``Write`` wrote
    assert ORACLE["auto_saved_tree"][0] < before
    assert before < ORACLE["written_tree"][0]
    _assert_records(path)


def test_the_tree_the_auto_save_wrote_is_their_backup_cycle(tmp_path, monkeypatch):
    """``Write`` writes the next cycle, and the cycle ``AutoSave`` wrote stays behind it."""
    monkeypatch.chdir(tmp_path)
    made, histogram, tree = _tree_of_histograms()
    _filled(made, histogram, tree, _billt_entries())
    tree.Write()
    made.Close()
    with xrdroot.open_root(str(tmp_path / "billt_root.root")) as opened:
        cycles = sorted(key.cycle for key in opened.all_keys() if key.name == "T")
    assert cycles == [1, 2]


def test_a_tree_whose_entries_never_pass_the_autoflush_is_written_once(tmp_path, monkeypatch):
    """No autoflush, no auto-save: the tree's record is the only key and says it saved none."""
    monkeypatch.chdir(tmp_path)
    made = TFile("small.root", "recreate", "", 0)
    tree = TTree("t", "t")
    import numpy as np

    value = np.zeros(1, dtype=np.int32)
    tree.Branch("x", value, "x/I")
    for at in range(100):
        value[0] = at
        tree.Fill()
    assert tree.Write() > 0
    assert tree.GetAutoSave() == -300_000_000  # ROOT's own default, never reached
    made.Close()
    with xrdroot.open_root(str(tmp_path / "small.root")) as opened:
        clusters = opened.tree("t").clustering
        keys = [key.cycle for key in opened.all_keys() if key.name == "t"]
    assert keys == [1]
    assert clusters.auto_save == -300_000_000
    assert clusters.entries == 100


def test_every_auto_save_leaves_the_two_newest_cycles_listed(tmp_path):
    """A tree saved three times over keeps the newest key and the one before it.

    ROOT writes a tree's key with ``kOverwrite``, which lets the cycle two saves back go: the
    oracle's own file, saved four times over, holds the two newest keys and three gaps.
    """
    path = tmp_path / "saved.root"
    with xrdroot.create(str(path)) as made:
        tree = made.tree("t", {"x": "i"})
        tree.extend({"x": list(range(10))})
        tree.autosave()
        tree.autosave()  # the close writes the third record, as a Write would
    with xrdroot.open_root(str(path)) as opened:
        keys = sorted(key.cycle for key in opened.all_keys() if key.name == "t")
    assert keys == [2, 3]  # the newest and its backup; the first cycle went to the free list


def _int_tree(path, compress: int, auto_flush: int, count: int):
    """A tree of one ``Int_t`` branch, ``count`` entries in, flushed as ``TTree::Fill`` flushes."""
    made = TFile(path, "recreate", "", compress)
    tree = TTree("t", "t")
    value = np.zeros(1, dtype=np.int32)
    tree.Branch("x", value, "x/I")
    tree.SetAutoFlush(auto_flush)
    for at in range(count):
        value[0] = at
        tree.Fill()
    return made, tree


def _cycles(path):
    """Which cycles of ``t`` the file holds once it is closed."""
    with xrdroot.open_root(str(path)) as opened:
        return sorted(key.cycle for key in opened.all_keys() if key.name == "t")


def test_a_second_and_third_auto_save_go_on_from_the_first(tmp_path, monkeypatch):
    """Twenty thousand entries: the flushes at 6608, 13216 and 19824 each save, and count.

    The oracle's own file of ``billt.C`` run with ``billt2.C(20000,0)``: the bytes on file
    at the third autoflush, the bytes ``Write`` leaves, and the two cycles it keeps - the
    third cycle's record having gone to the free list as the fourth was written.
    """
    monkeypatch.chdir(tmp_path)
    made, histogram, tree = _tree_of_histograms(0, "billt2_root.root")
    marks = {}
    for at, value in enumerate(_billt_entries() + _billt_entries()):
        histogram.SetName(f"h{at}")
        histogram.Fill(value)
        tree.Fill()
        if at + 1 in (6608, 13216, 19824):
            marks[at + 1] = made.GetBytesWritten()
    assert marks == {6608: 30044380, 13216: 60034025, 19824: 90027182}
    assert tree.Write() > 0
    assert made.GetBytesWritten() == 90838067
    made.Close()
    with xrdroot.open_root(str(tmp_path / "billt2_root.root")) as opened:
        cycles = sorted(key.cycle for key in opened.all_keys() if key.name == "T")
    assert cycles == [3, 4]


def test_a_tree_saves_itself_at_every_multiple_of_the_count_it_flushed_at(tmp_path, monkeypatch):
    """A tree flushed every few kilobytes keeps saving: the oracle's 7983, then 15966, then Write.

    Beside the count, both records of it are ROOT's: the file holds the two newest cycles, and
    ``GetBytesWritten`` is the oracle's 96977 to within the dozen bytes its streamer record's
    text still spends, this writer listing the classes in its own order.
    """
    monkeypatch.chdir(tmp_path)
    made, tree = _int_tree("many.root", 0, -4000, 20000)
    assert tree.Write() > 0  # xrdroot lays the fills out at the write, so the flush is here
    assert tree.GetAutoFlush() == 7983
    assert tree.GetAutoSave() == 7983  # the entries the first autoflush flushed at
    assert abs(made.GetBytesWritten() - 96977) <= 12
    made.Close()
    assert _cycles("many.root") == [2, 3]


def test_a_compressed_tree_flushed_at_the_same_entries_saves_only_at_its_write(
    tmp_path, monkeypatch
):
    """ROOT works out a multiple of its own - 23949 for these bytes - and 7983 is not one of them.

    So ``fAutoSave`` says 23949, the first flush writes no record, and the file holds the one
    cycle its ``Write`` wrote: the oracle's own answer for the same twenty thousand entries.
    """
    monkeypatch.chdir(tmp_path)
    made, tree = _int_tree("packed.root", 1, -4000, 20000)
    assert tree.Write() > 0
    assert tree.GetAutoFlush() == 7983
    assert tree.GetAutoSave() == 23949
    assert abs(made.GetBytesWritten() - 28717) <= 12
    made.Close()
    assert _cycles("packed.root") == [1]


def test_a_tree_told_how_many_entries_to_flush_at_saves_on_a_multiple_of_it(
    tmp_path, monkeypatch
):
    """``SetAutoFlush(500)`` on a small tree arms an auto-save of 145000 entries, so nothing fires.

    ROOT sets ``fAutoSave`` at the first flush however that flush came about, and saves a tree
    at the counts divisible by it: two thousand entries reach none of 145000, and the only key
    in the file is the one ``Write`` wrote.
    """
    monkeypatch.chdir(tmp_path)
    made, tree = _int_tree("told.root", 0, 500, 2000)
    assert tree.Write() > 0
    assert tree.GetAutoFlush() == 500
    assert tree.GetAutoSave() == 145000
    assert abs(made.GetBytesWritten() - 9245) <= 12
    made.Close()
    assert _cycles("told.root") == [1]


def _filled_histograms(values, name="billt_root.root"):
    """The file and tree ``billt``'s loop makes, and the bytes it had written after it."""
    made, histogram, tree = _tree_of_histograms(0, name)
    _filled(made, histogram, tree, values)
    return made, tree, made.GetBytesWritten()


def test_a_tree_that_saves_itself_keeps_filling_after_its_write(tmp_path, monkeypatch):
    """A ``Fill`` after the ``Write`` writes no second part-way layout: the tree is done."""
    monkeypatch.chdir(tmp_path)
    made, histogram, tree = _tree_of_histograms()
    values = _billt_entries()
    _filled(made, histogram, tree, values)
    tree.Write()
    wrote = made.GetBytesWritten()
    for at, value in enumerate(values, start=len(values)):
        histogram.SetName(f"h{at}")
        histogram.Fill(value)
        tree.Fill()
    assert made.GetBytesWritten() == wrote  # nothing of the second fill is on file yet
    made.Close()


def test_a_tree_written_under_another_name_is_laid_out_whole(tmp_path, monkeypatch):
    """``Write("other")`` is a tree of its own: the fills are laid out again under that name."""
    monkeypatch.chdir(tmp_path)
    made, tree, before = _filled_histograms(_billt_entries())
    assert before > 30009398  # the fill wrote it, so this is the part-way layout
    assert tree.Write("other") > 0
    made.Close()
    with xrdroot.open_root(str(tmp_path / "billt_root.root")) as opened:
        names = sorted({key.name for key in opened.all_keys()})
    assert names == ["T", "other"]


def test_a_reset_tree_lays_out_only_the_entries_filled_after_it(tmp_path, monkeypatch):
    """``Reset`` lets go of what the fill had written: what follows is a tree of its own."""
    monkeypatch.chdir(tmp_path)
    made, tree, before = _filled_histograms(_billt_entries())
    assert before > 30009398
    tree.Reset()
    value = np.zeros(1, dtype=np.int32)
    tree.Branch("x", value, "x/I")
    for at in range(10):
        value[0] = at
        tree.Fill()
    assert tree.Write() > 0
    made.Close()
    with xrdroot.open_root(str(tmp_path / "billt_root.root")) as opened:
        assert opened.tree("T").num_entries == 10  # only what was filled after the Reset


#: What tells a fill it is laid out at the ``Write``: told to flush at nothing, told to flush
#: where clusters end, and told to keep a circular buffer of them.
NOT_LIVE = [
    lambda tree: tree.SetAutoFlush(0),
    lambda tree: tree.SetBit(TTree.kOnlyFlushAtCluster),
    lambda tree: tree.SetCircular(1_000_000),
]


@pytest.mark.parametrize("told", NOT_LIVE)
def test_a_fill_root_writes_no_part_of_stays_in_memory_until_its_write(told, tmp_path, monkeypatch):
    """Told to flush at nothing, where clusters end, or to keep a circular buffer, a tree
    whose entries pass the autoflush's bytes writes nothing until its ``Write``."""
    monkeypatch.chdir(tmp_path)
    made, histogram, tree = _tree_of_histograms(0, "notlive.root")
    told(tree)
    _filled(made, histogram, tree, _billt_entries())
    assert made.GetBytesWritten() < 30009398  # nothing of the fills is on file
    assert tree.Write() > 0
    made.Close()


def test_a_flush_baskets_before_the_autoflush_leaves_the_write_to_lay_it_out(tmp_path, monkeypatch):
    """A tree whose ``FlushBaskets`` already ended a cluster is not laid out as it fills.

    ROOT never comes to its thirty-million-byte check after a cluster of its own, so nothing
    of the fills is written before the ``Write``, which writes the one key the file holds.
    """
    monkeypatch.chdir(tmp_path)
    made, histogram, tree = _tree_of_histograms(0, "flushed.root")
    values = _billt_entries()
    _filled(made, histogram, tree, values[:10])
    tree.FlushBaskets()
    for at, value in enumerate(values[10:], start=10):
        histogram.SetName(f"h{at}")
        histogram.Fill(value)
        tree.Fill()
    assert made.GetBytesWritten() < 30009398
    assert tree.Write() > 0
    made.Close()
    with xrdroot.open_root(str(tmp_path / "flushed.root")) as opened:
        cycles = sorted(key.cycle for key in opened.all_keys() if key.name == "T")
    assert cycles == [1]


def test_get_auto_save_answers_roots_own_defaults_and_what_a_tree_flushed_at(
    tmp_path, monkeypatch
):
    """``GetAutoSave``: ROOT's thirty million bytes until a tree flushes, then its own count.

    An unwritten tree answers what its store holds, a tree read back answers its record's, and
    a chain - which is many trees, each with its own - answers ROOT's default.
    """
    monkeypatch.chdir(tmp_path)
    made, histogram, tree = _tree_of_histograms()
    assert tree.GetAutoSave() == -300_000_000
    _filled(made, histogram, tree, _billt_entries())
    assert tree.GetAutoSave() == ORACLE_FLUSH  # the autoflush the fill made
    tree.Write()
    made.Close()
    assert tree.GetAutoSave() == ORACLE_FLUSH
    read = TFile.Open("billt_root.root")
    assert read.Get("T").GetAutoSave() == ORACLE_FLUSH
    chain = xrdroot.pyroot.TChain("T")
    chain.Add("billt_root.root")
    assert chain.GetAutoSave() == -300_000_000


def test_a_branch_record_older_than_its_features_member_is_read_past_it_or_not():
    """A ``TBranchElement`` of ROOT 6.40 carries ``fIOFeatures`` under an older version.

    The record in front of ``fOffset`` is either that member - a byte-counted record - or
    ``fOffset`` itself, a small integer; the reader steps over the one and not the other.
    """
    from xrdroot.buffer import BYTE_COUNT_MASK, Buffer
    from xrdroot.objects import _branch_features

    record = (BYTE_COUNT_MASK | 3).to_bytes(4, "big") + b"\x00\x01\x00" + (7).to_bytes(4, "big")
    features = Buffer(record)
    assert _branch_features(features)
    assert features.i32() == 7  # the offset after the seven-byte member

    offset = Buffer((5).to_bytes(4, "big"))
    assert not _branch_features(offset)
    assert offset.i32() == 5  # no member: the offset is where it was


def test_a_branch_that_has_its_features_already_grows_by_nothing_when_written_again():
    """``TTree::Print`` counts a branch as it would be written now: one read without the member
    is longer by it."""
    from xrdroot.buffer import BYTE_COUNT_MASK, Buffer
    from xrdroot.objects import FEATURES_BYTES, BranchRecord, _branch_header

    record = (BYTE_COUNT_MASK | 3).to_bytes(4, "big") + b"\x00\x01\x00"
    grown = []
    for features in (record, b""):
        branch = BranchRecord()
        # the fill, four counters and an entry number; then the offset, a size and the split level
        before, after = [101, 32000, 0, 1, 0, 0], [0, 10, 99, *[0] * 12]
        raw = [b"".join(word.to_bytes(4, "big") for word in words) for words in (before, after)]
        _branch_header(Buffer(record + raw[0] + features + raw[1]), branch, 12, True)
        grown.append(branch.regrown)
        assert (branch.basket_size, branch.split) == (32000, 99)
    assert grown == [0, FEATURES_BYTES]
