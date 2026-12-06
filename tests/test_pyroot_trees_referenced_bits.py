"""A split ``TClonesArray``'s ``fBits`` column as ``TStreamerInfo`` writes it.

ROOT streams a referenced object's bits as the word followed by the index of
the ``ProcessID`` record that numbered it (``TStreamerInfoActions``'
``BitsMarker`` write, ``HandleReferencedTObject``'s read) - six bytes where an
unreferenced object's word takes four. A clone copies both the words and the
records the indices name: the file it writes holds each of the source's
records at the source's own index, so the copied index still names the same
process (roottest/root/io/tree/create-rc, whose references a first run left
unresolvable).
"""

from __future__ import annotations

import struct

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.trees.objects import _bits_word


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _tree_with(named: list[str], referenced: str) -> str:
    """A file whose tree holds one entry of a split ``TClonesArray`` of ``TNamed``.

    The object ``referenced`` names is the one a ``TRef`` points at, which is
    what numbers it: the entry's other objects keep the plain word the file
    writes for an object no reference names.
    """
    file = ROOT.TFile("bits.root", "RECREATE")
    tree = ROOT.TTree("t", "t")
    held = ROOT.TClonesArray("TNamed")
    tree.Branch("n", held)
    for at, name in enumerate(named):
        held.ConstructedAt(at).SetName(name)
        held.At(at).SetTitle(name)
    ROOT.TRef(held.At(named.index(referenced)))
    tree.Fill()
    tree.Write()
    file.Close()
    return "bits.root"


def _basket_bytes(path: str, column: str) -> bytes:
    read = ROOT.TFile.Open(path)
    tree = read.Get("t")
    basket = tree._backing()[column].basket(0)
    read.Close()
    return basket.data[: basket.last - basket.keylen]


def test_a_referenced_objects_bits_word_is_followed_by_its_process_index():
    """The word ``TObject::fBits`` masked of the bits only memory has, then the index."""
    _tree_with(["plain", "pointed"], "pointed")
    raw = _basket_bytes("bits.root", "n.fBits")
    assert raw == struct.pack(">I", 0) + struct.pack(">IH", 0x18, 0)


def test_the_index_a_referenced_word_names_is_the_byte_of_its_identifier():
    """A clone's read folds the process's byte onto an identifier; the word takes it back off."""
    assert _bits_word(0x18, (1 << 24) | 9) == struct.pack(">IH", 0x18, 0)
    assert _bits_word(0x18, (2 << 24) | 9) == struct.pack(">IH", 0x18, 1)
    assert _bits_word(0, 0) == struct.pack(">I", 0)  # no reference: the word alone


def test_a_clone_carries_the_records_its_referenced_words_name():
    """The source's ``ProcessID`` records, at its own indices, so its words still name them."""
    _tree_with(["plain", "pointed"], "pointed")
    read = ROOT.TFile.Open("bits.root")
    out = ROOT.TFile("cloned.root", "RECREATE")
    clone = read.Get("t").CloneTree()
    clone.Write()
    out.Close()
    assert [key.GetName() for key in ROOT.TFile.Open("cloned.root").GetListOfKeys()] == [
        "ProcessID0", "t"
    ]  # fmt: skip
    assert _basket_bytes("cloned.root", "n.fBits") == struct.pack(">I", 0) + struct.pack(
        ">IH", 0x18, 0
    )


def test_a_clones_fbits_column_reads_back_as_many_words_as_the_entry_holds():
    """What the file wrote as six bytes reads as the one word the object carries."""
    _tree_with(["plain", "pointed"], "pointed")
    for path in ("bits.root",):
        tree = ROOT.TFile.Open(path).Get("t")
        words = tree._backing().arrays(["n.fBits"], 0, 1)["n.fBits"]
        assert [int(word) for word in words[0]] == [0x03000000, 0x03000018]
