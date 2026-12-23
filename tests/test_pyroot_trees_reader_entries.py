"""``TTreeReader``'s entry statuses, its entry lists, its iterators and its value statuses.

ROOT's reader answers four things a macro checks and this kit had to learn: what became
of the entry it was last asked for (``EEntryStatus``), which index of an entry list it is
on and what entry that is, where ``begin``/``end`` are, and whether the branch a value
reader names was set up and read. Each is pinned here against ROOT's own answers.
"""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.pyroot.stl import std
from xrdroot.pyroot.trees import (
    TChain,
    TEntryList,
    TTree,
    TTreeReader,
    TTreeReaderValue,
    wrap,
)

ENTRIES = 10


@pytest.fixture
def tree():
    x = np.zeros(1)
    t = TTree("t", "t")
    t.Branch("x", x, "x/D")
    for i in range(ENTRIES):
        x[0] = float(i)
        t.Fill()
    yield t


@pytest.fixture
def files(tmp_path):
    made = []
    for number in range(2):
        x = np.zeros(1)
        t = TTree("t", "t")
        t.Branch("x", x, "x/D")
        for i in range(2):
            x[0] = float(number * 2 + i)
            t.Fill()
        path = tmp_path / f"part{number}.root"
        with xrdroot.create(str(path)) as f:
            t.SetDirectory(f)
            t.Write()
        made.append(str(path))
    return made


def test_a_reader_says_what_became_of_the_entry_it_was_asked_for(tree):
    reader = TTreeReader(tree)
    assert reader.GetEntryStatus() == TTreeReader.kEntryNotLoaded
    assert reader.SetEntry(3) == TTreeReader.kEntryValid
    assert reader.GetEntryStatus() == TTreeReader.kEntryValid
    assert reader.SetEntry(ENTRIES) == TTreeReader.kEntryBeyondEnd
    assert (reader.GetEntryStatus(), reader.GetCurrentEntry()) == (
        TTreeReader.kEntryBeyondEnd, ENTRIES)


def test_a_range_that_begins_past_the_tree_is_refused_and_the_old_range_kept(tree, capsys):
    reader = TTreeReader(tree)
    assert reader.SetEntriesRange(4, 6) == TTreeReader.kEntryValid
    assert reader.SetEntriesRange(ENTRIES, 0) == TTreeReader.kEntryNotFound
    assert "Error in <TTreeReader::SetEntriesRange()>" in capsys.readouterr().err
    assert reader.Next() and reader.GetCurrentEntry() == 4


def test_an_end_at_or_before_the_begin_means_the_last_entry(tree):
    reader = TTreeReader(tree)
    assert reader.SetEntriesRange(8, 8) == TTreeReader.kEntryValid
    assert [reader.Next(), reader.Next(), reader.Next()] == [True, True, False]
    assert (reader.GetCurrentEntry(), reader.GetEntriesRange().second) == (ENTRIES, -1)


def test_a_reader_walks_the_indices_of_an_entry_list_and_says_which_entry_they_are(tree):
    chosen = TEntryList()
    tree.SetEntryList(chosen)
    for entry in (1, 2, 8, 9):
        chosen.Enter(entry)
    try:
        reader = TTreeReader(tree, chosen)
        assert (reader.GetEntryList(), reader.GetEntries()) == (chosen, 4)
        x = TTreeReaderValue["double"](reader, "x")
        assert (reader.Next(), reader.GetCurrentEntry(), x.__deref__()) == (True, 0, 1.0)
        assert (reader.Next(), x.__deref__()) == (True, 2.0)
        assert (reader.Next(), x.__deref__()) == (True, 8.0)
    finally:
        tree.SetEntryList(None)


def test_a_chain_s_entry_list_is_numbered_in_the_chain_not_in_its_files(files):
    first, second = TEntryList("l1", "l1", "t", files[0]), TEntryList("l2", "l2", "t", files[1])
    first.Enter(0)
    second.Enter(0)
    whole = TEntryList()
    whole.Add(first)
    whole.Add(second)
    chain = TChain("t")
    for path in files:
        chain.Add(path)
    chain.SetEntryList(whole)
    try:
        reader = TTreeReader(chain, whole)
        x = TTreeReaderValue["double"](reader, "x")
        seen = []
        while reader.Next():
            seen.append((reader.GetCurrentEntry(), x.__deref__()))
        # The second file's entry 0 is entry 2 of the chain, which is what SetEntry takes.
        assert seen == [(0, 0.0), (1, 2.0)]
    finally:
        chain.SetEntryList(None)
        chain._xrd.close()


def test_a_reader_built_with_an_entry_list_and_a_warning_switch(tree):
    chosen = TEntryList()
    chosen.Enter(2)
    reader = TTreeReader(tree, chosen, False)
    assert (reader.GetEntryList(), reader.Next(), reader.GetCurrentEntry()) == (chosen, True, 0)
    assert TTreeReaderValue["double"](reader, "x").__deref__() == 2.0


def test_a_tree_name_is_looked_for_in_the_current_directory(tmp_path):
    x = np.zeros(1)
    t = TTree("named", "t")
    t.Branch("x", x, "x/D")
    x[0] = 7.0
    t.Fill()
    path = tmp_path / "named.root"
    with xrdroot.create(str(path)) as f:
        t.SetDirectory(f)
        t.Write()
    opened = ROOT.TFile(str(path))
    try:
        # ROOT's own TTreeReader(keyname) reads the tree of that name in gDirectory, which
        # opening a file makes current.
        reader = TTreeReader("named")
        assert reader.GetTree() is not None and reader.Next()
        assert TTreeReaderValue["double"](reader, "x").__deref__() == 7.0
    finally:
        opened.Close()


def test_the_iterators_of_an_empty_tree_are_all_the_same_spent_one(tree):
    empty = TTree("empty", "empty")
    reader = TTreeReader(empty)
    begin, end = reader.begin(), reader.end()
    assert (begin, end) == (end, begin)
    assert not reader.Next()
    # Past the end, ++ on a spent iterator keeps it spent, as ROOT's own does (#16249).
    assert (begin + 1) - 1 == begin


def test_a_value_reader_says_whether_its_branch_was_set_up_and_read(tree):
    reader = TTreeReader(tree)
    value = TTreeReaderValue["double"](reader, "x")
    # ROOT finds a branch when SetProxies runs, at the first entry set - its own
    # TTreeReaderBasic.Interfaces asks kSetupNotSetup before a read and kSetupMatch after.
    assert (value.GetSetupStatus(), value.GetReadStatus()) == (
        TTreeReaderValue.kSetupNotSetup, TTreeReaderValue.kReadNothingYet)
    assert (value.GetAddress(), value.GetLeaf().GetName()) == (None, "x")
    # With no entry set there is nothing to read yet, and ROOT's proxy says so.
    assert value.ProxyRead() == TTreeReaderValue.kReadNothingYet
    assert not value.IsValid()  # nothing is at an entry until the reader is
    assert (reader.Next(), value.GetSetupStatus()) == (True, TTreeReaderValue.kSetupMatch)
    assert value.ProxyRead() == TTreeReaderValue.kReadSuccess
    assert value.__deref__() == 0.0
    assert (value.IsValid(), value.GetReadStatus()) == (True, TTreeReaderValue.kReadSuccess)
    assert value.GetBranchName() == "x"


def test_a_value_reader_of_a_branch_of_an_array_is_not_set_up_and_says_why(capsys):
    held = np.zeros(2)
    t = TTree("arrayed", "t")
    t.Branch("arr", held, "arr[2]/D")
    t.Fill()
    reader = TTreeReader(t)
    value = TTreeReaderValue["double"](reader, "arr")
    reader.Next()
    assert value.Get() is None
    said = capsys.readouterr().err
    assert "Must use TTreeReaderArray to read branch arr" in said
    assert "contains data of type" in said and "not properly initialized" in said
    assert value.GetSetupStatus() == TTreeReaderValue.kSetupMismatch and not value.IsValid()


def test_a_value_reader_of_an_empty_tree_says_the_entry_is_beyond_the_end():
    t = TTree("nothing", "t")
    held = std.vector["int"]()
    t.Branch("b1", held)
    reader = TTreeReader(t)
    value = TTreeReaderValue["std::vector<int>"](reader, "b1")
    reader.Next()
    assert value.GetSetupStatus() == TTreeReaderValue.kSetupMatchButEntryBeyondEnd


def test_a_leaf_list_names_a_leaf_this_tree_names_after_its_branch(tree):
    x = np.zeros(3)
    named = TTree("named", "t")
    named.Branch("one", x, "x[3]/D")
    x[1] = 42.0
    named.Fill()
    reader = TTreeReader(named)
    leaves = ROOT.TTreeReaderArray["double"](reader, "one.x")
    assert reader.Next() and leaves.GetSize() == 3 and leaves[1] == 42.0
    assert leaves.GetBranchName() == "one"


def test_a_value_reader_of_a_string_answers_c_str_as_std_string_does(tree):
    text = std.string()
    holding = TTree("text", "t")
    holding.Branch("s", text)
    text.assign("first")
    holding.Fill()
    reader = TTreeReader(holding)
    value = TTreeReaderValue["std::string"](reader, "s")
    assert reader.Next() and value.c_str() == "first"


def test_a_processor_gives_each_tree_of_a_chain_its_own_task(files):
    chain = TChain("t")
    for path in files:
        chain.Add(path)
    seen = []

    def each(reader: TTreeReader) -> None:
        value = TTreeReaderValue["double"](reader, "x")
        entries = []
        while reader.Next():
            entries.append(value.__deref__())
        seen.append(entries)

    ROOT.TTreeProcessorMT(chain).Process(each)
    assert seen == [[0.0, 1.0], [2.0, 3.0]]
    chain._xrd.close()


def test_a_processor_refuses_a_chain_with_no_trees_at_all():
    with pytest.raises(RuntimeError, match="Cannot process a chain with no trees"):
        ROOT.TTreeProcessorMT(TChain("nothing"))


def _arrayed(counted: bool = False):
    """A tree of six elements an entry - of a counted leaf list, whose second entry holds
    none, when ``counted`` asks for one."""
    t = TTree("arrayed", "t")
    n = np.zeros(1, dtype=np.int32)
    values = np.zeros(6, dtype=np.int32)
    t.Branch("n", n, "n/I")
    t.Branch("arr", values, "arr[n]/I" if counted else "arr[6]/I")
    n[0] = 6
    values[:] = np.arange(6)
    t.Fill()
    if counted:
        n[0] = 0
        t.Fill()
    return t


def _walked_array():
    """The six elements of the one entry ``_arrayed()`` holds, and the reader over them."""
    reader = TTreeReader(_arrayed())
    arr = ROOT.TTreeReaderArray["int"](reader, "arr")
    assert reader.Next()
    return arr, arr.begin(), arr.end()


def test_an_array_s_places_are_counted_from_its_first_element_to_one_past_the_last():
    arr, begin, end = _walked_array()
    assert (begin, end) == (arr.cbegin(), arr.cend())
    assert (begin, begin) == (begin, arr.cbegin())
    assert begin != end
    assert (arr.GetSize(), end - begin, begin + arr.GetSize()) == (6, 6, end)


def test_an_array_s_places_are_ordered_and_read_as_root_orders_and_reads_them():
    _arr, begin, end = _walked_array()
    assert (begin < begin + 2, begin + 1 <= begin + 1) == (True, True)
    assert (begin + 1 >= begin + 1, end > begin, end < begin) == (True, True, False)
    assert (begin[2], (begin + 2).__deref__()) == (2, 2)
    assert (2 + begin) - 1 == begin + 1


def test_a_macro_s_own_place_in_an_array_moves_without_moving_the_array_s_begin():
    _arr, begin, _end = _walked_array()
    it = begin
    it += 1
    assert it == begin + 1
    it -= 1
    assert it == begin
    assert (it.__deref__(), it.value) == (0, 0)


def test_the_places_past_an_array_s_last_element_are_all_one_place():
    reader = TTreeReader(_arrayed(counted=True))
    arr = ROOT.TTreeReaderArray["int"](reader, "arr")
    assert reader.Next()
    end = arr.end()
    # ROOT's ++ on a spent iterator leaves it spent, and two spent ones are equal.
    assert ((end + 1), end + 1) == (end, end + 1)
    assert (end < end + 1, end + 1 > end) == (False, False)
    reader.Next()  # the second entry holds no element at all
    assert (arr.GetSize(), arr.begin(), arr.begin() == arr.end()) == (0, arr.end(), True)


def test_a_write_through_an_iterator_reaches_the_tree_s_own_block():
    reader = TTreeReader(_arrayed())
    arr = ROOT.TTreeReaderArray["int"](reader, "arr")
    assert reader.Next()
    it = arr.begin()
    while it != arr.end():
        it.value = 42
        it += 1
    begin = arr.begin()
    assert [begin[index] for index in range(arr.GetSize())] == [42] * 6


def test_a_branch_a_later_file_of_a_chain_has_not_stops_the_reader_there(tmp_path, capsys):
    """ROOT-10019: ``col1`` is in the first file of a chain and not in the second, and a
    reader over it reads the first file's entry and stops at the second, saying which branch
    is not in which file - ROOT's ``TBranchProxy::Setup()`` and then ``SetEntryBase``'s
    "There was an error while notifying the proxies".
    """
    made = []
    for number, names in enumerate((("col0", "col1"), ("col0",))):
        t = TTree("t", "t")
        held = np.zeros(1, dtype=np.int32)
        held[0] = 42
        for name in names:
            t.Branch(name, held)
        t.Fill()
        path = tmp_path / f"part{number}.root"
        with xrdroot.create(str(path)) as f:
            t.SetDirectory(f)
            t.Write()
        made.append(str(path))
    chain = TChain("t")
    for path in made:
        chain.Add(path)
    reader = TTreeReader(chain)
    value = TTreeReaderValue["int"](reader, "col1")
    assert reader.Next() is True
    assert value.__deref__() == 42
    assert reader.Next() is False
    assert reader.GetEntryStatus() == TTreeReader.kEntryMissingBranchWhenSwitchingTree
    errors = capsys.readouterr().err
    assert (f"Error in <TBranchProxy::Setup()>: Branch 'col1' is not available from tree 't' "
            f"in file '{made[1]}'.") in errors
    assert ("Error in <TTreeReader::SetEntryBase()>: There was an error while notifying "
            "the proxies.") in errors
    chain.Reset()  # the files the chain opened are closed with it


def test_a_write_through_an_iterator_reaches_a_counted_leaf_s_own_block():
    """ROOT's ``*it = 42`` over ``arr[n]/I`` writes into the block the entry holds, whatever
    its length is: the reader borrows the block, so every element the counter names is 42
    after the walk and the entry after it - which counts none - still holds none.
    """
    reader = TTreeReader(_arrayed(counted=True))
    arr = ROOT.TTreeReaderArray["int"](reader, "arr")
    assert reader.Next()
    it = arr.begin()
    while it != arr.end():
        it.value = 42
        it += 1
    begin = arr.begin()
    assert [begin[index] for index in range(arr.GetSize())] == [42] * 6
    assert reader.Next()
    assert (arr.GetSize(), list(arr)) == (0, [])


def test_a_reader_of_no_tree_is_invalid_and_has_no_entries(tree):
    reader = TTreeReader()
    assert (reader.IsInvalid(), reader.GetEntries(), reader.Next()) == (True, 0, False)
    reader.SetTree(tree)
    assert reader.IsInvalid() is False and reader.Next()
    # ROOT's reader given no tree again has none to read, and says so of every entry.
    reader.SetTree(None)
    assert (reader.IsInvalid(), reader.GetEntryStatus()) == (
        True, TTreeReader.kEntryNoTree)


def test_a_reader_can_be_set_to_an_entry_of_the_file_it_is_at(tree):
    reader = TTreeReader(tree)
    value = TTreeReaderValue["double"](reader, "x")
    assert reader.SetLocalEntry(3) == TTreeReader.kEntryValid
    assert value.__deref__() == 3.0


def test_a_value_reader_of_a_tree_taken_away_is_set_up_nowhere(tree):
    reader = TTreeReader(tree)
    value = TTreeReaderValue["double"](reader, "x")
    assert reader.Next()
    reader.SetTree(None)
    assert value.GetSetupStatus() == TTreeReaderValue.kSetupTreeDestructed
    assert not value.IsValid()


def test_a_reader_s_own_iterators_compare_and_subtract_as_numbers(tree):
    reader = TTreeReader(tree)
    begin = reader.begin()
    assert (begin == 3, begin != 3) == (False, True)
    assert (begin + 1) - begin == 1 and begin + 2 == begin + 1 + 1


def test_a_chain_with_a_file_its_entry_list_does_not_name_reads_none_of_it(files):
    only = TEntryList("only", "only", "t", files[1])
    only.Enter(0)
    whole = TEntryList()
    whole.Add(only)
    chain = TChain("t")
    for path in files:
        chain.Add(path)
    chain.SetEntryList(whole)
    try:
        reader = TTreeReader(chain, whole)
        value = TTreeReaderValue["double"](reader, "x")
        seen = []
        while reader.Next():
            seen.append((reader.GetCurrentEntry(), value.__deref__()))
        # The first file has no sub-list of its own, so the walk passes over it: index 0 of
        # the list is the second file's entry 0, which is entry 2 of the chain.
        assert seen == [(0, 2.0)]
    finally:
        chain.SetEntryList(None)
        chain._xrd.close()


def test_a_reader_of_a_list_of_a_tree_the_chain_does_not_hold_finds_no_entry(files):
    elsewhere = TEntryList("elsewhere", "elsewhere", "t", "/nowhere/other.root")
    elsewhere.Enter(0)
    chain = TChain("t")
    for path in files:
        chain.Add(path)
    try:
        reader = TTreeReader(chain, elsewhere)
        assert (reader.Next(), reader.GetEntryStatus()) == (False, TTreeReader.kEntryNotFound)
    finally:
        chain._xrd.close()


def test_a_value_reader_of_a_reader_with_no_tree_is_set_up_nowhere():
    reader = TTreeReader()
    value = TTreeReaderValue["double"](reader, "x")
    assert value.GetSetupStatus() == TTreeReaderValue.kSetupNotSetup


def test_an_array_s_places_say_whether_they_are_spent():
    _arr, begin, end = _walked_array()
    assert (begin.IsValid(), end.IsValid()) == (True, False)


def test_a_reader_reads_a_friend_s_branch_by_the_alias_it_was_added_with():
    x, y = np.zeros(1), np.zeros(1)
    main, friend = TTree("main", "main"), TTree("friend", "friend")
    main.Branch("x", x, "x/D")
    friend.Branch("y", y, "y/D")
    for i in range(3):
        x[0], y[0] = float(i), float(10 + i)
        main.Fill()
        friend.Fill()
    assert main.AddFriend(friend, "buddy") is friend
    reader = TTreeReader(main)
    value = TTreeReaderValue["double"](reader, "buddy.y")
    assert reader.Next() and value.__deref__() == 10.0


def test_a_value_reader_of_a_branch_of_an_array_says_so_once(capsys):
    held = np.zeros(2)
    t = TTree("arrayed", "t")
    t.Branch("arr", held, "arr[2]/D")
    t.Fill()
    reader = TTreeReader(t)
    value = TTreeReaderValue["double"](reader, "arr")
    reader.Next()
    assert (value.Get(), value.Get()) == (None, None)
    said = capsys.readouterr().err
    assert said.count("Must use TTreeReaderArray to read branch") == 1


def test_a_value_reader_s_value_is_what_c_plus_plus_writes_and_reads_through_rv_value(tree):
    reader = TTreeReader(tree)
    value = TTreeReaderValue["double"](reader, "x")
    assert reader.Next()
    assert value.value == 0.0
    value.value = 5.0
    assert tree.GetBranch("x") is not None and value.__deref__() == 5.0


def test_an_array_s_places_are_no_numbers_and_no_spent_places():
    _arr, begin, _end = _walked_array()
    assert (begin == 3, begin != 3) == (False, True)


def test_a_reader_of_a_branch_only_a_shorter_friend_holds_stops_at_the_friend_s_end():
    x, y = np.zeros(1), np.zeros(1)
    main, friend = TTree("main", "main"), TTree("friend", "friend")
    main.Branch("x", x, "x/D")
    friend.Branch("y", y, "y/D")
    for i in range(3):
        x[0] = float(i)
        main.Fill()
    y[0] = 10.0
    friend.Fill()
    main.AddFriend(friend)
    reader = TTreeReader(main)
    value = TTreeReaderValue["double"](reader, "y")
    assert reader.Next() and value.__deref__() == 10.0
    with pytest.raises(RuntimeError, match="Cannot read entry 1 from friend tree 'friend'"):
        reader.Next()


def test_a_reader_past_the_main_tree_s_warns_of_a_friend_that_has_more(capsys):
    x, y = np.zeros(1), np.zeros(1)
    main, friend = TTree("main", "main"), TTree("friend", "friend")
    main.Branch("x", x, "x/D")
    friend.Branch("y", y, "y/D")
    x[0] = 1.0
    main.Fill()
    for i in range(3):
        y[0] = float(i)
        friend.Fill()
    main.AddFriend(friend)
    reader = TTreeReader(main)
    TTreeReaderValue["double"](reader, "y")
    assert (reader.Next(), reader.Next()) == (True, False)
    assert "Warning in <SetEntryBase()>: Last entry available from main tree 'main' was 0" in (
        capsys.readouterr().err)


def test_a_name_a_friend_does_not_answer_to_is_still_no_branch_of_the_tree():
    main = TTree("main", "main")
    friend = TTree("friend", "friend")
    main.AddFriend(friend, "buddy")
    reader = TTreeReader(main)
    with pytest.raises(KeyError, match=r"no branch called 'buddy\.nothing'"):
        TTreeReaderValue["double"](reader, "buddy.nothing")


def test_a_value_reader_of_a_collection_has_no_address_to_hand_out():
    held = std.vector["int"]()
    t = TTree("held", "t")
    t.Branch("v", held)
    held.assign([1, 2])
    t.Fill()
    reader = TTreeReader(t)
    value = TTreeReaderValue["std::vector<int>"](reader, "v")
    assert reader.Next()
    assert list(value.__deref__()) == [1, 2]
    assert value.GetAddress() is None


def test_a_reader_notifies_its_proxies_when_its_tree_changes_and_not_at_every_entry(tree):
    """The proxies of a read are notified of the tree of an entry, and a walk over one tree
    has the same tree at every entry - which is ROOT's ``fLastTree`` answering at once.

    Notifying is a search of the tree for every branch a value names, so it is asked once
    for the tree a reader holds, and once more for a chain whose next file is another tree.
    """
    reader = TTreeReader(tree)
    value = TTreeReaderValue["double"](reader, "x")
    notified: list[str] = []
    known = reader._found_in

    def counted(here: object, where: str) -> bool:
        notified.append(where)
        return known(here, where)

    reader._found_in = counted  # type: ignore[method-assign]
    walked = [(reader.Next(), value.__deref__()) for _ in range(5)]
    assert walked == [(True, float(i)) for i in range(5)]
    assert notified == [""]
    reader.SetEntry(7)
    assert (notified, value.__deref__()) == ([""], 7.0)
    reader.SetTree(tree)  # the same tree told again: ROOT's SetTree notifies the proxies again
    assert reader.Next() and notified == ["", ""]


def test_a_reader_gathers_the_friends_it_reads_once_and_not_at_every_entry(tree):
    """Which trees a reader's values read is a property of the values, not of the entry, so a
    walk gathers them once rather than rebuilding the list an entry times."""
    reader = TTreeReader(tree)
    TTreeReaderValue["double"](reader, "x")
    gathered: list[int] = []
    known = reader._friends_read

    def counted() -> list[object]:
        gathered.append(len(gathered))
        return known()

    reader._friends_read = counted  # type: ignore[method-assign]
    assert [reader.Next() for _ in range(5)] == [True] * 5
    assert gathered == [0]
    # A value added to the reader after the walk began is gathered in turn: the list a
    # reader walks is the list of the values built on it now.
    TTreeReaderValue["double"](reader, "x")
    assert reader.Next()
    assert gathered == [0, 1]


def test_a_value_of_a_plain_number_settles_what_class_it_holds_once_not_an_entry(tmp_path):
    """A branch of a number is not a ``TArrayD`` and holds no class of its own, so the
    questions a read asks to find out are answered once for the read, not an entry.

    A branch read from a file carries its ``TBranch``, which is what makes ``TArrayD',
    ``TObject`` and a collection's class worth asking about: the leaf's own class name is a
    constant of the read, and a loop over a reader asks it ten million times.
    """
    x = np.zeros(1)
    t = TTree("t", "t")
    t.Branch("x", x, "x/D")
    for i in range(ENTRIES):
        x[0] = float(i)
        t.Fill()
    with xrdroot.create(str(tmp_path / "plain.root")) as f:
        t.SetDirectory(f)
        t.Write()
    with xrdroot.open_root(str(tmp_path / "plain.root")) as f:
        reader = TTreeReader(wrap(f["t"]))
        value = TTreeReaderValue["double"](reader, "x")
        asked: list[int] = []
        known = value._tarray

        def counted(held: object, spelled: str) -> object:
            asked.append(len(asked))
            return known(held, spelled)

        value._tarray = counted  # type: ignore[method-assign]
        assert [value.__deref__() for _ in range(5) if reader.Next()] == [
            0.0, 1.0, 2.0, 3.0, 4.0]
        assert len(asked) <= 1


def test_a_walk_that_runs_past_the_last_entry_says_so_and_stops(tree):
    """The walk a reader takes when nothing changes an entry is the tree's own count, so the
    entry past its last one is asked about in full and answers as ``SetEntry`` answers."""
    reader = TTreeReader(tree)
    TTreeReaderValue["double"](reader, "x")
    walked = 0
    while reader.Next():
        walked += 1
    assert walked == ENTRIES
    assert (reader.GetEntryStatus(), reader.GetCurrentEntry()) == (
        TTreeReader.kEntryBeyondEnd, ENTRIES)
    assert reader.Next() is False
    assert (reader.GetEntryStatus(), reader.GetCurrentEntry()) == (
        TTreeReader.kEntryBeyondEnd, ENTRIES + 1)
    # A tree that grew after the walk began is walked to its new end: the count is the
    # tree's own, asked at every entry rather than once for the reader.
    x = np.zeros(1)
    t = TTree("grown", "t")
    t.Branch("x", x, "x/D")
    for i in range(3):
        x[0] = float(i)
        t.Fill()
    grown = TTreeReader(t)
    grown_value = TTreeReaderValue["double"](grown, "x")
    assert grown.Next() and grown_value.__deref__() == 0.0
    x[0] = 3.0
    t.Fill()
    read = []
    while grown.Next():
        read.append(grown_value.__deref__())
    assert read == [1.0, 2.0, 3.0]
