"""Object messages, dataframe snapshots and the declarations needed to read them."""

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import numpy as np
import pytest

from xrdroot import pyroot as ROOT
from xrdroot.cppstd.buffers import CharBuffer
from xrdroot.cppstd.objects import Pair
from xrdroot.cppstd.streams import cout, ostringstream
from xrdroot.pyroot.ntuple.reading import RColumnRange


@pytest.fixture(autouse=True)
def _local(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def _sent(obj):
    msg = ROOT.TMessage(ROOT.kMESS_OBJECT)
    msg.WriteObject(obj)
    return ROOT.TMessage._received(msg._wire()[4:])


def test_a_message_keeps_every_basket_in_memory_and_a_clone_can_merge_it(capsys):
    tree = ROOT.TTree("events", "measurements")
    x = np.array([0], np.float64)
    tree.Branch("x", x, "x/D", 64)
    for x[0] in range(200):
        tree.Fill()
    msg = ROOT.TMessage(ROOT.kMESS_OBJECT)
    assert msg.IsWriting()
    msg.WriteObject(tree)
    msg.Reset()
    assert msg.Length() == 8
    msg.SetReadMode()
    assert msg.IsReading()
    assert msg.GetClass().GetName() == "TTree"
    read = msg.ReadObject(msg.GetClass())
    assert (read.GetName(), read.GetEntries()) == ("events", 200)
    assert read.GetEntry(199)
    assert read.x == 199
    _check_merge(read, capsys)
    _check_reuse(msg, read)


def _check_merge(read, capsys):
    branch = read.GetBranch("x")
    assert branch.GetTotalSize() > 1600
    assert branch.GetTotalSize("*") == branch.GetTotalSize()
    copy = read.CloneTree(0)
    copy.Show(19)
    assert "Cannot read entry 19" in capsys.readouterr().err
    group = ROOT.TList()
    group.Add(read)
    group.Add(ROOT.TNamed("not_a_tree", ""))
    assert copy.Merge(group) == 200
    assert copy.GetEntry(11)
    assert copy.x == 11


def _check_reuse(msg, read):
    msg.Reset()
    msg.SetWriteMode()
    msg.WriteObject(read)
    msg.SetReadMode()
    again = msg.ReadObject()
    assert again.GetEntries() == 200
    assert again.GetEntry(50)
    assert again.x == 50


def test_a_branchless_tree_and_a_deferred_chain_survive_messages(capsys):
    empty = ROOT.TTree("empty", "no branches")
    empty.Fill()
    assert _sent(empty).ReadObject().GetEntries() == 1
    chain = ROOT.TChain("unused", "files")
    chain.AddFile("unopened.root", 3, "events")
    received = _sent(chain)
    assert received.IsReading()
    restored = received.ReadObject()
    assert restored.GetNtrees() == 1 and restored.GetTitle() == "files"
    first = restored.GetListOfFiles().At(0)
    assert (first.GetName(), first.GetTitle(), first.GetEntries()) == ("events", "unopened.root", 3)
    assert restored.Merge(ROOT.TList()) == -1
    assert "Error in <TChain::Merge>" in capsys.readouterr().err


def test_messages_use_the_session_dictionary_and_threads_share_the_descriptor():
    ROOT.gInterpreter.Declare("struct MessageRow29 {int id; double weight;};")
    row = ROOT.MessageRow29()
    row.id, row.weight = 42, 3.25
    msg = _sent(row)
    row.id = 0
    recovered = msg.ReadObject()
    assert isinstance(recovered, ROOT.MessageRow29)
    assert (recovered.id, recovered.weight) == (42, 3.25)
    des = ROOT.TClass.GetClass(ROOT.MessageRow29)
    assert des.GetState() == ROOT.TClass.kInterpreted
    lock = ROOT.gCoreMutex
    hint = lock.WriteLock()
    lock.ReadUnLock(lock.ReadLock())
    lock.WriteUnLock(hint)
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert all(c is des for c in pool.map(ROOT.TClass.GetClass, ["MessageRow29"] * 16))


def test_compound_pair_addresses_and_typed_branches_work_in_displays():
    t = ROOT.TTree("pairs", "")
    pair = Pair(42, 84)
    t.Branch("p", pair, "a/I:b/I")
    v = ROOT.std.vector["int"]([1, 2])
    t.Branch("v", v)
    t.Fill()
    assert list(ROOT.Internal.TreeUtils.GetTopLevelBranchNames(t)) == ["p", "v"]
    kind = ROOT.Internal.RDF.GetBranchOrLeafTypeName
    assert kind(t, "a") == "Int_t"
    assert "vector" in kind(t, "v")
    with pytest.raises(RuntimeError, match="missing"):
        kind(t, "missing")
    assert t.GetEntry(0) and (t.a, t.b) == (42, 84)
    assert t.SetBranchAddress("absent", np.zeros(1)) == t.kMissingBranch


def test_display_uses_cout_and_prints_each_friend_only_once():
    tree = ROOT.TTree("events", "")
    tree.Fill()
    friend = ROOT.TTree("labels", "")
    word = CharBuffer(4)
    word[:3] = [97, 98, 99]
    friend.Branch("tag", word, "tag[4]/C")
    friend.Fill()
    tree.AddFriend(friend)
    assert "labels.tag" in ROOT.RDataFrame(tree).Display().AsString()
    shown = ROOT.RDataFrame(friend).Display(["tag"])
    assert "| 0   | abc | " in shown.AsString()
    html = [ROOT.RDF.RDisplay.EPrintFormat.kHtml]
    capture = ostringstream()
    original = cout.rdbuf(capture.rdbuf())
    try:
        shown.Print(html)
    finally:
        cout.rdbuf(original)
    assert capture.str() == shown.AsString(html)
    assert "<table " in capture.str() and ">abc</td>" in capture.str()
    assert ROOT.RDF.RDisplay is ROOT.RDisplay


def test_lazy_snapshots_keep_compression_and_the_physical_column_layout():
    opts = ROOT.RDF.RSnapshotOptions(comprAlgo=1, comprLevel=3, lazy=True, outputFormat=2,
                                     approxZippedClusterSize=400, initUnzippedPageSize=40,
                                     maxUnzippedPageSize=200, enablePageChecksums=False)
    frame = ROOT.RDF.FromNumpy({"x": np.arange(100, dtype=np.uint64)})
    booked = frame.Snapshot("dir/events", "snap.root", ["x"], opts)
    opts.fMaxUnzippedPageSize = 1000
    assert not booked.IsReady()
    result = booked.GetValue()
    assert result.Sum("x").GetValue() == 4950
    result.close()
    with ROOT.RNTupleReader.Open("dir/events", "snap.root") as reader:
        desc = reader.GetDescriptor()
        assert desc.GetNClusters() == 2
        cluster = desc.GetClusterDescriptor(1)
        _check_column(cluster.GetColumnRange("x"))
        pages = cluster.GetPageRange(0)
        assert (pages.GetPhysicalColumnId(), pages.GetNPages()) == (0, 2)
        assert all(not info.HasChecksum() for info in pages.GetPageInfos())
        with pytest.raises(IndexError):
            cluster.GetColumnRange(-1)
        assert cluster.GetPageRange(-1).GetNPages() == 0
    assert RColumnRange(
        0, SimpleNamespace(columns={0: SimpleNamespace(suppressed=True)})
    ).GetCompressionSettings() is None


def _check_column(col):
    assert col.GetPhysicalColumnId() == 0
    assert col.GetFirstElementIndex() == col.GetNElements() == 50
    assert not col.IsSuppressed()
    assert col.GetCompressionSettings() == 103


def test_ntuple_defaults_and_an_update_that_would_overwrite_a_key():
    pytest.importorskip("zstandard")
    opts = ROOT.RDF.RSnapshotOptions(outputFormat=ROOT.RDF.ESnapshotOutputFormat.kRNTuple)
    frame = ROOT.RDataFrame(10).Define("x", "rdfentry_")
    frame.Snapshot("t", "snap.root", "x", opts).close()
    with ROOT.RNTupleReader.Open("t", "snap.root") as reader:
        cluster = reader.GetDescriptor().GetClusterDescriptor(0)
        assert cluster.GetColumnRange(0).GetCompressionSettings() == 505
        assert cluster.GetPageRange(0).GetPageInfos()[0].HasChecksum()
    opts.fMode = "UPDATE"
    with pytest.raises(ValueError, match="fOverwriteIfExists"):
        frame.Snapshot("t", "snap.root", "x", opts)
    opts.fOverwriteIfExists = True
    frame.Range(2).Snapshot("t", "snap.root", "x", opts).close()
    with ROOT.RNTupleReader.Open("t", "snap.root") as reader:
        assert reader.GetNEntries() == 2


def test_an_empty_chain_can_be_read_without_an_offset_array():
    from xrdroot.buffer import Buffer
    from xrdroot.pyroot.core.net import _message_chain
    from xrdroot.writer import WBuffer

    # A null fTreeOffset pointer takes a flag alone in an otherwise complete record.
    base = ROOT.TMessage(ROOT.kMESS_OBJECT)
    base.WriteObject(ROOT.TTree("empty", ""))
    tree = base.Buffer().split(b"TTree\0", 1)[1]
    buf = WBuffer()
    start = buf.start(5)
    buf.raw(tree)
    buf.i32(0)
    buf.i32(0)
    buf.u8(0)
    ROOT.TChain("empty")._chain_record(None)._elements(buf)
    buf.end(start)
    chain = _message_chain(Buffer(bytes(buf.data)))
    assert chain.GetNtrees() == 0 and chain.GetName() == "empty"


def test_loaded_dictionary_replaces_an_emulated_class_handle(monkeypatch):
    from xrdroot.pyroot.core import reflection

    name = "DeferredMessagePayload"
    monkeypatch.setitem(reflection.FILE_INFOS, name, {})
    before = ROOT.TClass.GetClass(name)
    assert not before.IsLoaded()
    ROOT.gInterpreter.Declare("struct DeferredMessagePayload {int field;};")
    after = ROOT.TClass.GetClass(name)
    assert after is not before and after.HasInterpreterInfo()
    assert (after.GetState(), after.IsLoaded()) == (ROOT.TClass.kInterpreted, False)
    assert ROOT.TClass.GetClass(name) is after


def test_a_pair_cannot_back_more_than_two_fields():
    tree = ROOT.TTree("bad", "")
    with pytest.raises(TypeError, match="Pair"):
        tree.Branch("p", Pair(1, 2), "a/I:b/I:c/I")


def test_chain_status_patterns_are_applied_in_order_when_a_file_arrives():
    chain = ROOT.TChain("events")
    chain.SetBranchStatus("*", False)
    chain.SetBranchStatus("energy*", True)
    chain.AddFile("later.root", 1, "events")
    copy = _sent(chain).ReadObject()
    assert copy._source is None
    with ROOT.TFile("later.root", "RECREATE"):
        t = ROOT.TTree("events", "")
        value = np.array([5], np.int32)
        t.Branch("energy", value, "energy/I")
        t.Branch("time", value, "time/I")
        t.Fill()
        t.Write()
    ROOT.Experimental.RNTupleImporter.Create(copy, "import.root").Import()
    assert copy._source is None
    assert copy.GetBranchStatus("energy")
    assert not copy.GetBranchStatus("time")
    copy.SetBranchStatus("energy", False)
    assert not copy.GetBranchStatus("energy")
    copy.GetStatus().Clear()
    assert copy.GetBranchStatus("time")
    copy._destruct()


def test_a_legacy_tree_is_measured_with_the_current_header_when_printed():
    from xrdroot.pyroot.trees import wrap

    tree = ROOT.TTree("tree", "tree")
    tree.Branch("var", np.array([1], np.int32), "var/I")
    tree.Fill()
    source = tree._backing()
    source.stream_version = 16
    read = wrap(source, key=SimpleNamespace(keylen=42, objlen=732, nbytes=313))
    # ROOT 6.40.04 streams the one-branch layout in subdir.root/data1.root in 772 bytes.
    assert read._record(read._layout()) == (772, 0)
