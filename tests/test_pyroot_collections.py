"""``TList``, ``TObjArray``, ``TIter``, ``TObjString`` and ``TString``."""

from __future__ import annotations

import os

import pytest
from pycxx.runtime.objects import delete
from pycxx.std.cells import Dangling

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def named(*names):
    return [ROOT.TNamed(name, name.upper()) for name in names]


class _Spy(ROOT.TNamed):
    """A named object that says when it is destroyed, which is what ``roottest``'s
    ``TObjectSpy`` asks of the objects a map was told it owns."""

    destroyed = False

    def _destruct(self) -> None:
        self.destroyed = True


def _spy_at(clones, at: int) -> _Spy:
    """A destructor-watching object in one slot of a clones array."""
    held = _Spy(f"spied{at}", "")
    clones.AddAt(held, at)
    return held


def test_an_array_says_how_many_slots_it_has_room_for_which_double_when_they_run_out():
    # As ROOT 6.40.04 printed for the same calls; a list says how many it holds.
    plain, small, none = ROOT.TObjArray(), ROOT.TObjArray(5), ROOT.TObjArray(0)
    sizes = [plain.GetSize(), small.GetSize(), none.GetSize()]
    for name in "abcdef":
        small.Add(ROOT.TNamed(name, ""))
    for name in "abcdefghijklmnopqr":
        plain.Add(ROOT.TNamed(name, ""))
    sizes += [small.GetSize(), plain.GetSize()]
    small.AddAtAndExpand(ROOT.TNamed("far", ""), 30)
    plain.Expand(18)
    assert [*sizes, small.GetSize(), plain.GetSize()] == [16, 5, 16, 10, 32, 31, 18]


def test_a_constant_is_looked_up_by_the_std_string_that_holds_its_name():
    """A C++ program looks one up with a ``std::string`` - ``holder->FindObject(s.c_str())``,
    which roottest's ``execEnumsTest`` does - and a ``std::string`` here is Python's ``str``,
    so the lookup is by the name the object answers with."""
    named_ = named("kLow")
    held = ROOT.TList()
    held.Add(named_[0])
    assert held.FindObject(ROOT.std.string("kLow")) is named_[0]
    assert held.FindObject(ROOT.std.string("kHigh")) is None
    assert held.FindObject(object()) is None  # no name in it, so an object is looked for


def test_a_list_adds_finds_and_removes_as_roots_does():
    a, b, c = named("a", "b", "c")
    held = ROOT.TList()
    held.Add(b)
    held.AddFirst(a)
    held.AddLast(c)
    expect(
        ([item.GetName() for item in held], ["a", "b", "c"]),
        (bool(held.GetSize() == held.GetEntries() == len(held) == 3), True),
        (bool(held.FindObject("b") is b), True),
        (bool(held.FindObject(b) is b), True),
        (bool(held.FindObject("z") is None), True),
        (bool(b in held), True),
        (bool("c" in held), True),
        (held.IndexOf(c), 2),
        (held.IndexOf(ROOT.TObject()), -1),
        (bool(held.Remove(b) is b), True),
        (bool(held.Remove(b) is None), True),
        (bool(held[0] is a), True),
        (bool(bool(ROOT.TList())), True),
        (bool(ROOT.TList().IsEmpty()), True),
    )
    held.AddAll([b])
    held.Clear()
    held.Delete()
    assert held.IsEmpty()


def test_a_sequence_is_indexed_and_walked_both_ways():
    a, b, c = named("b", "a", "c")
    held = ROOT.TList()
    for item in (a, b, c):
        held.Add(item)
    expect(
        (bool(held.At(1) is b), True),
        (bool(held.At(9) is None), True),
        (bool(held.UncheckedAt(0) is a), True),
        (bool(held.First() is a), True),
        (bool(held.Last() is c), True),
        (held.GetLast(), 2),
        (bool(held.After(a) is b), True),
        (bool(held.Before(b) is a), True),
        (bool(held.Before(a) is None), True),
        (bool(held.After(ROOT.TObject()) is None), True),
    )
    d, e, f = named("d", "e", "f")
    held.AddAt(d, 0)
    held.AddBefore(a, e)
    held.AddAfter(c, f)
    held.AddAfter(ROOT.TObject(), ROOT.TNamed("g", ""))
    expect(
        ([item.GetName() for item in held], ["d", "e", "b", "a", "c", "f", "g"]),
        (bool(held.RemoveAt(0) is d), True),
        (bool(held.RemoveAt(99) is None), True),
        (bool(held.RemoveFirst() is e), True),
        (held.RemoveLast().GetName(), "g"),
    )
    held.Sort()
    expect(
        (bool(held.IsSorted()), True),
        ([item.GetName() for item in held], ["a", "b", "c", "f"]),
    )
    held.Sort(False)
    assert not held.IsSorted()


def test_an_add_with_an_option_keeps_the_objects_name_and_its_option_on_its_link():
    held = ROOT.TList()
    held.Add(ROOT.TNamed("old", "Old"), "option_0_option")
    nameless = object()
    held.Add(nameless, "ignored")
    held.Add(ROOT.TNamed("empty", "Empty"), "")
    held.Add(ROOT.TNamed("null", "Null"), None)
    held.Add(ROOT.TNamed("plain", "Plain"))
    links = [held.FirstLink()]
    while links[-1].Next() is not None:
        links.append(links[-1].Next())
    expect(
        (held.GetSize(), 5),
        (held[0].GetName(), "old"),
        (held[0].GetTitle(), "Old"),
        (bool(held[1] is nameless), True),
        (links[0].GetAddOption(), "option_0_option"),
        (isinstance(links[0], ROOT.TObjOptLink), True),
        (isinstance(links[1], ROOT.TObjOptLink), True),
        (links[2].GetAddOption(), ""),
        (isinstance(links[2], ROOT.TObjOptLink), True),
        (isinstance(links[3], ROOT.TObjOptLink), False),
        (links[3].GetAddOption(), ""),
        (isinstance(links[4], ROOT.TObjOptLink), False),
    )


def test_an_array_and_a_sorted_list_ignore_the_option_their_add_takes():
    array = ROOT.TObjArray()
    held = ROOT.TNamed("old", "Old")
    array.Add(held, "ignored")
    sorted_list = ROOT.TSortedList()
    other = ROOT.TNamed("kept", "Kept")
    sorted_list.Add(other, "also_ignored")
    expect(
        (held.GetName(), "old"),
        (other.GetName(), "kept"),
    )


def test_links_walk_a_list():
    held = ROOT.TList()
    expect(
        (bool(held.FirstLink() is None), True),
        (bool(held.LastLink() is None), True),
    )
    for item in named("a", "b"):
        held.Add(item)
    link = held.FirstLink()
    expect(
        (link.GetObject().GetName(), "a"),
        (link.GetOption(), ""),
        (link.Next().GetObject().GetName(), "b"),
        (bool(link.Next().Next() is None), True),
        (held.LastLink().Prev().GetObject().GetName(), "a"),
        (bool(link.Prev() is None), True),
    )


def test_an_object_array_grows_to_the_slot_asked_for():
    array = ROOT.TObjArray()
    a, b = named("a", "b")
    array.AddAt(a, 3)
    array.AddAtAndExpand(b, 1)
    expect(
        (array.GetEntriesFast(), 4),
        (array.GetEntries(), 2),
        (array.GetLast(), 3),
        (bool(array.At(0) is None), True),
        (array.LowerBound(), 0),
        (bool(array.RemoveAt(3) is a), True),
        (bool(array.RemoveAt(10) is None), True),
        (array.GetLast(), 1),
        (bool(array.Remove(b) is b), True),
        (bool(array.Remove(b) is None), True),
        (array.GetLast(), -1),
    )
    array.Expand(2)
    assert array.GetEntriesFast() == 2
    array.Add(a)
    array.Compress()
    assert list(array) == [a]


def test_print_and_ls_list_every_entry_one_level_in(capsys):
    held = ROOT.TList()
    held.SetName("things")
    held.SetOwner()
    expect(
        (bool(held.IsOwner()), True),
        (held.GetName(), "things"),
    )
    held.Add(ROOT.TNamed("a", "A"))
    held.Print()
    held.ls("noaddr")
    assert capsys.readouterr().out.splitlines() == [
        "Collection name='things', class='TList', size=1",
        " OBJ: TNamed\ta\tA",
        "OBJ: TList\tthings\tDoubly linked list : 0",
        " OBJ: TNamed\ta\tA : 0",
    ]


def test_a_collection_makes_the_iterator_root_gives_it():
    """``MakeIterator`` is what ``TIter`` walks through, and ROOT's collections each make
    their own kind of iterator: a list a ``TListIter``, an array a ``TObjArrayIter`` which
    leaves the array's empty slots out, a map a ``TMapIter`` of its pairs, a hash table a
    ``THashTableIter``."""
    held = ROOT.TList()
    for item in named("a", "b"):
        held.Add(item)
    walked = held.MakeIterator()
    expect(
        (type(walked).__name__, "TListIter"),
        ([item.GetName() for item in walked], ["a", "b"]),
        (type(ROOT.TObjArray().MakeIterator()).__name__, "TObjArrayIter"),
        (type(ROOT.TMap().MakeIterator()).__name__, "TMapIter"),
        (type(ROOT.THashTable().MakeIterator()).__name__, "THashTableIter"),
        (type(ROOT.TClonesArray().MakeIterator()).__name__, "TObjArrayIter"),
        (type(ROOT.TOrdCollection().MakeIterator()).__name__, "TCollectionIter"),
    )


def test_a_collection_begins_the_walk_a_range_for_is_given():
    """``TCollection::begin`` is what a C++ ``for (auto obj : coll)`` stands on, and ROOT
    answers an owning ``TIter`` of the walk the collection itself makes - which is what
    ``roottest``'s ``RangeExpression`` asks every collection it walks for."""
    held = ROOT.TObjArray()
    held.Add(ROOT.TNamed("a", "A"))
    walk = held.begin()
    expect(
        (type(walk).__name__, "TIter"),
        (walk.Next(), held.At(0)),
        (walk.Next(), None),
        (type(ROOT.TList().begin()).__name__, "TIter"),
    )
    mapped = ROOT.TMap()
    mapped.Add(ROOT.TNamed("k", ""), ROOT.TNamed("v", ""))
    assert mapped.begin().Next().GetName() == "k"


def test_an_arrays_iterator_leaves_its_empty_slots_out():
    """An array's empty slot holds nothing to walk, so ROOT's iterator steps over it."""
    held = ROOT.TObjArray()
    held.AddAt(ROOT.TNamed("a", "A"), 0)
    held.AddAt(None, 1)
    held.AddAt(ROOT.TNamed("b", "B"), 2)
    walked = held.MakeIterator()
    expect(
        ([item.GetName() for item in walked], ["a", "b"]),
        (walked.Next(), None),
    )
    backwards = held.MakeIterator(False)
    assert backwards.Next().GetName() == "b"


def test_a_maps_iterator_hands_out_the_pairs_and_their_values():
    """A map's walk gives the ``TPair``s a map holds, which is what ``TMapIter::GetValue``
    reads the value of."""
    held = ROOT.TMap()
    held.Add(ROOT.TNamed("k", ""), ROOT.TNamed("v", ""))
    walked = held.MakeIterator()
    pair = walked.Next()
    expect(
        (pair.GetName(), "k"),
        (walked.GetValue().GetName(), "v"),
        (bool(walked.Next() is None), True),
        (walked.GetValue(), None),
    )


def test_an_iterator_answers_its_place_steps_and_the_object_it_is_at():
    """``operator*`` is the object the walk is at, ``Skip`` passes over one without keeping
    it, ``Reset`` starts again, and two walks at the same place are equal."""
    held = ROOT.TList()
    for item in named("a", "b", "c"):
        held.Add(item)
    walked = held.MakeIterator()
    expect(
        (walked(), None),
        (walked.Next().GetName(), "a"),
        (walked().GetName(), "a"),
        (walked.GetOption(), ""),
    )
    walked.Skip(2)
    assert walked().GetName() == "c"
    walked.Reset()
    twin = held.MakeIterator()
    expect(
        (bool(walked == twin), True),
        (bool(walked != twin), False),
        (bool(walked == "a"), False),
        (bool(walked != "a"), True),
    )


def test_an_iterator_is_deleted_with_the_titer_that_holds_it():
    """ROOT's ``TIter`` owns the iterator its collection made and deletes it as it is
    destroyed - which is what a macro's scoped ``TIter`` relies on, and what a class
    derived from ``TIterator`` sees its destructor run for."""

    class Counted(ROOT.TListIter):
        destroyed = 0

        def _destruct(self) -> None:
            Counted.destroyed += 1

    held = ROOT.TList()
    held.Add(ROOT.TNamed("a", "A"))
    walk = ROOT.TIter(Counted(held))
    expect((type(walk._iterator).__name__, "Counted"))
    walk._destruct()
    expect((Counted.destroyed, 1))
    del walk
    expect((Counted.destroyed, 1), (bool(ROOT.TIter(None).Next() is None), True))
    empty = ROOT.TIter(None)
    empty.Reset()
    empty._destruct()
    released = ROOT.TIter(Counted(held))
    released._cxx_released = True
    del released
    expect((Counted.destroyed, 1))


def test_a_titer_walks_a_python_list_and_a_collections_own_iterator():
    """A ``TIter`` is given a collection, an iterator it takes as it is, or - as the macros
    that walk a list of things here do - anything else iterable."""
    items = named("a", "b")
    expect(
        ([item.GetName() for item in ROOT.TIter(items)], ["a", "b"]),
        ([item.GetName() for item in ROOT.TIter(items, False)], ["b", "a"]),
        (ROOT.TIter(None).GetCollection(), None),
    )
    held = ROOT.TList()
    held.Add(ROOT.TNamed("only", ""))
    own = held.MakeIterator()
    walk = ROOT.TIter(own)
    expect(
        (walk.Next().GetName(), "only"),
        (bool(walk.GetCollection() is held), True),
        (bool(walk._iterator is own), True),
    )


def test_an_iterator_hands_out_none_at_the_end():
    held = ROOT.THashList()
    for item in named("a", "b"):
        held.Add(item)
    walk = ROOT.TIter(held)
    expect(
        (walk.Next().GetName(), "a"),
        (walk().GetName(), "b"),
        (bool(walk.Next() is None), True),
    )
    walk.Reset()
    assert [item.GetName() for item in walk] == ["a", "b"]
    backwards = held.MakeIterator(False)
    expect(
        (backwards.Next().GetName(), "b"),
        (bool(backwards.GetCollection() is held), True),
        (bool(ROOT.TIter(None).Next() is None), True),
        (ROOT.TOrdCollection().GetSize(), 0),
    )


def test_an_obj_string_is_a_string_in_a_list():
    text = ROOT.TObjString("hello")
    assert text.GetString() == text.String() == str(text) == "hello"
    text.SetString("bye")
    expect(
        (text, "bye"),
        (hash(text), hash("bye")),
    )


def test_an_obj_string_prints_the_one_line_root_prints(capsys):
    """ROOT overrides ``Print`` for a ``TObjString`` - measured on the 6.40 oracle, which answers
    ``TObjString = two`` where its ``TNamed`` parent lists ``OBJ: TNamed\tn\tt``. A directory's
    ``Get`` handed a ``TObjString`` is printed by ``roottest/root/io/directory/execRecursiveGet``,
    so the parent's listing is a reference difference, not a detail.
    """
    ROOT.TObjString("two").Print()
    ROOT.TNamed("n", "t").Print()
    assert capsys.readouterr().out == "TObjString = two\nOBJ: TNamed\tn\tt\n"


def test_a_tstring_of_a_number_is_empty_with_room_and_of_a_macros_char_is_its_text() -> None:
    """``TString(Ssiz_t)`` is a capacity, so a script's ``TString(0)`` is the null string."""
    assert [str(ROOT.TString(n)) for n in (0, 80)] == ["", ""]
    assert ROOT.TString(0).IsNull()
    assert str(ROOT.TString("abc", 2)) == "ab"


def test_a_tstring_changes_in_place_as_roots_does():
    s = ROOT.TString("Hello World")
    s.ReplaceAll("o", "0")
    expect(
        (s, "Hell0 W0rld"),
        (s.Data(), "Hell0 W0rld"),
        (bool(s.Length() == len(s) == 11), True),
    )
    s.ToUpper()
    assert str(s) == "HELL0 W0RLD"
    s.ToLower().Append("!").Prepend(">")
    assert s == ">hell0 w0rld!"
    s.Insert(1, "[").Remove(1, 1)
    s.Replace(0, 1, "<")
    s.Chop()
    assert s == "<hell0 w0rld"
    s.Remove(5)
    expect(
        (s, "<hell"),
        (s.Capacity(), 5),
        (s.Sizeof(), 6),
    )
    s.Append(ord("x"), 2).Prepend(ord("y"))
    assert s == "y<hellxx"
    s.Replace(0, 1, "abc", 1)
    s.Resize(3)
    assert s == "a<h"
    s.Clear()
    expect(
        (bool(s.IsNull()), True),
        (bool(TStringEquality()), True),
    )


def TStringEquality():
    a = ROOT.TString("b")
    return a > "a" and a >= "b" and a < "c" and a <= "b" and a != "c" and not (a == "c")


def test_a_tstring_is_searched_as_roots_is():
    s = ROOT.TString("Some Text")
    expect(
        (bool(s.Contains("text", ROOT.TString.kIgnoreCase)), True),
        (bool(not s.Contains("text")), True),
        (bool(s.BeginsWith("some", 1)), True),
        (bool(s.EndsWith("Text")), True),
        (s.Index("e"), 3),
        (s.Index("x", 0), 7),
        (bool(s.Index("zz") == ROOT.kNPOS == -1), True),
        (s.First("e"), 3),
        (s.Last(ord("e")), 6),
        (s.First(ord("S")), 0),
        (s.Last("x"), 7),
        (s.CountChar("e"), 2),
        (s.CountChar(ord("T")), 1),
        (s.CompareTo("some text", 1), 0),
        (s.CompareTo("A"), 1),
        (bool(s.EqualTo("Some Text")), True),
        (s(0), "S"),
        (s(5, 4), "Text"),
        (s[0], "S"),
        (list(s)[:2], ["S", "o"]),
        (bool("Text" in s), True),
        (s.upper(), "SOME TEXT"),
        (s.Hash(), s.Hash(0)),
    )


def test_a_string_and_what_it_names_have_the_hash_root_works_out():
    expect(
        (ROOT.TString("surf1").Hash(), 3461266013),
        (ROOT.TString("abc").Hash(), 6382083),
        (ROOT.TString("").Hash(), 0),
        (ROOT.TString("ABC").Hash(ROOT.TString.kIgnoreCase), 35843),
        (ROOT.TString("abc").Hash(ROOT.TString.kIgnoreCase), 35843),
        (ROOT.TNamed("abc", "d").Hash(), 6382083),
    )


def test_a_tstring_reads_as_numbers():
    expect(
        (ROOT.TString("42").Atoi(), 42),
        (ROOT.TString("x").Atoi(), 0),
        (ROOT.TString("2.5").Atof(), 2.5),
        (ROOT.TString("x").Atof(), 0.0),
        (ROOT.TString("7").Atoll(), 7),
        (bool(ROOT.TString("12").IsDigit()), True),
        (bool(ROOT.TString("12").IsDec()), True),
        (bool(not ROOT.TString("").IsDigit()), True),
        (bool(ROOT.TString("ab").IsAlpha()), True),
        (bool(ROOT.TString("a1").IsAlnum()), True),
        (bool(ROOT.TString("ab").IsAscii()), True),
        (bool(ROOT.TString("  ").IsWhitespace()), True),
        (bool(ROOT.TString("1e3").IsFloat()), True),
        (bool(not ROOT.TString("e").IsFloat()), True),
    )


def test_a_tstring_strips_splits_formats_and_copies():
    s = ROOT.TString("  pad  ")
    expect(
        (s.Strip(), "  pad"),
        (s.Strip(ROOT.TString.kBoth), "pad"),
        (s.Strip(ROOT.TString.kLeading), "pad  "),
        (ROOT.TString("xxa").Strip(1, ord("x")), "a"),
    )
    tokens = ROOT.TString("a,b;;c").Tokenize(",;")
    assert [str(item) for item in tokens] == ["a", "b", "c"]
    made = ROOT.TString.Format("%d-%s", 3, "x")
    expect(
        (bool(isinstance(made, ROOT.TString)), True),
        (made, "3-x"),
    )
    made.Form("%.1f", 2.25)
    expect(
        (made, "2.2"),
        (made.Copy(), "2.2"),
        (ROOT.TString.Itoa(255, 16), "ff"),
        (ROOT.TString.Itoa(-5, 2), "-101"),
        (ROOT.TString.UItoa(0, 10), "0"),
    )


def test_a_tstring_stands_in_for_a_python_string():
    s = ROOT.TString("abcdef", 3)
    expect(
        (s, "abc"),
        (repr(s), "'abc'"),
        (f"{s:>5}", "  abc"),
        (os.fspath(s), "abc"),
        (s + "d", "abcd"),
        ("z" + s, "zabc"),
        (bool(bool(ROOT.TString(""))), True),
    )
    s += "d"
    expect(
        (s, "abcd"),
        (len({ROOT.TString("q"), ROOT.TString("q")}), 1),
        (ROOT.TString(None), ""),
    )
    with pytest.raises(AttributeError):
        s._missing  # noqa: B018


def _histograms(name, weight):
    """A list of a histogram filled twice with ``weight``, and a list holding a profile."""
    h = ROOT.TH1D(name, name, 4, 0, 4)
    h.Fill(1.5, weight)
    h.Fill(2.5, weight)
    p = ROOT.TProfile(f"p{name}", "p", 4, 0, 4)
    p.Fill(0.5, weight)
    inner = ROOT.TList()
    inner.Add(p)
    outer = ROOT.TList()
    outer.Add(h)
    outer.Add(inner)
    return outer


def test_a_list_merges_each_object_with_those_at_its_place_in_the_others(capsys):
    """ROOT's ``TSeqCollection::Merge``: a histogram, and a list's profile in turn, merged with
    those at the same place; what has no ``Merge`` gains copies of the others' at the end."""
    target = _histograms("a", 1.0)
    target.Add(ROOT.TObjString("kept"))
    inputs = ROOT.TList()
    inputs.Add(_histograms("b", 2.0))
    inputs.Add(_histograms("c", 3.0))
    inputs.At(0).Add(ROOT.TObjString("copied"))
    assert target.Merge(inputs) == 4
    h = target.At(0)
    assert (h.GetEntries(), h.GetBinContent(2), h.GetName()) == (6.0, 6.0, "a")
    assert target.At(1).At(0).GetEntries() == 3.0
    assert [str(one) for one in list(target)[2:]] == ["kept", "copied"]
    assert ROOT.TList().Merge(inputs) == 0 and target.Merge(ROOT.TList()) == 0
    wrong = ROOT.TList()
    wrong.Add(ROOT.TNamed("n", "n"))
    assert target.Merge(wrong) == 0
    assert capsys.readouterr().err == (
        "Warning in <TList::Merge>: list is empty - nothing to merge\n"
        "Warning in <TList::Merge>: input list is empty - nothing to merge with\n"
        "Error in <TList::Merge>: some objects in the input list are not collections - "
        "merging aborted\n"
    )


def test_a_collection_that_owns_its_entries_deletes_them_with_it():
    """``Delete``: ROOT deletes what an owning collection holds, so a macro's ``~MyClass`` runs,
    where ``Clear`` only forgets them - the difference roottest's ``collection/ROOT-7249``
    watches for. A collection that owns nothing deletes nothing."""
    made = ROOT.TList()
    made.SetOwner()
    made.Add(ROOT.TNamed("a", "A"))
    made.Add(None)
    made.Delete()  # no error on the null, as ROOT's Delete leaves it be
    assert len(made) == 0 and made.IsOwner()
    kept = ROOT.TList()
    kept.Add(ROOT.TNamed("b", "B"))
    kept.Delete()  # not an owner: nothing deleted, nothing to delete
    assert len(kept) == 0


def test_a_map_holds_a_pair_per_key_and_finds_it_from_either_side():
    held = ROOT.TMap()
    key, value = ROOT.TNamed("key", "KEY"), ROOT.TNamed("value", "VALUE")
    held.Add(key, value)
    assert held.GetSize() == 1
    assert held.GetValue("key") is value
    assert held.GetValue(key) is value
    assert held["key"] is value
    assert held("key") is value
    assert held.FindObject("key").Key() is key
    assert held.FindObject(key).Value() is value
    assert held.GetName() == "TMap"


def test_a_map_finds_the_key_of_a_value_either_way_it_is_named():
    held = ROOT.TMap()
    key, value = ROOT.TNamed("key", "KEY"), ROOT.TNamed("value", "VALUE")
    held.Add(key, value)
    assert held.GetKey(value) is key
    assert held.GetKey("value") is key


def test_a_map_added_a_key_it_already_holds_replaces_that_entry():
    held = ROOT.TMap()
    key, first, second = (ROOT.TNamed("key", "KEY"), ROOT.TNamed("first", ""),
                          ROOT.TNamed("second", ""))
    held.Add(key, first)
    held.Add(key, second)
    assert held.GetSize() == 1
    assert held.GetValue(key) is second
    assert held.Remove("none") is None
    assert held.GetValue("none") is None
    assert held.GetKey("none") is None
    assert held.FindObject("none") is None


def test_a_map_a_key_not_held_is_none_whichever_way_it_is_looked_up():
    held = ROOT.TMap()
    stranger = ROOT.TNamed("key", "KEY")
    held.Add(ROOT.TNamed("key", "KEY"), ROOT.TNamed("value", "VALUE"))
    assert held.GetValue(stranger) is None
    assert held.GetKey(stranger) is None
    assert held.FindObject(stranger) is None


def test_a_map_removes_a_key_handing_that_key_back():
    held = ROOT.TMap()
    key = ROOT.TNamed("key", "KEY")
    held.Add(key, ROOT.TNamed("value", "VALUE"))
    assert held.Remove("key") is key
    assert held.GetSize() == 0


def test_a_map_is_named_after_the_object_it_is_given():
    assert ROOT.TMap(ROOT.TNamed("mapped", "")).GetName() == "mapped"
    assert ROOT.TMap("mapped").GetName() == "mapped"
    held = ROOT.TMap()
    held.SetName("again")
    assert held.GetName() == "again"


def test_a_map_deletes_the_keys_and_values_it_holds():
    held = ROOT.TMap()
    key = _Spy("key", "KEY")
    held.Add(key, ROOT.TNamed("value", "VALUE"))
    held.Add(ROOT.TNamed("bare", ""), None)
    held.SetOwnerKeyValue()
    held.Delete()
    assert (key.destroyed, held.GetSize()) == (True, 0)


def test_a_map_is_told_which_of_its_keys_and_values_it_deletes():
    """``SetOwnerKeyValue(ownKeys, ownValues)``: ROOT keeps the two apart, since a map is
    often keyed by an object it made and valued by one somebody else owns. ``roottest``'s
    ``TMap`` deletes a map all four ways a map can be told and asks afterwards whether the
    key and the value are still there."""
    for own_keys, own_values in ((False, False), (False, True), (True, False), (True, True)):
        held = ROOT.TMap("mapped")
        key, value = _Spy("key", "KEY"), _Spy("value", "VALUE")
        held.Add(key, value)
        held.SetOwnerKeyValue(own_keys, own_values)
        delete(held)
        assert (key.destroyed, value.destroyed) == (own_keys, own_values)
        assert held.GetSize() == 0


def test_a_pair_is_called_and_compared_by_its_keys_name():
    one = ROOT.TPair(ROOT.TNamed("a", ""), None)
    other = ROOT.TPair(ROOT.TNamed("b", ""), None)
    assert (one.GetName(), one.GetTitle()) == ("a", "a")
    assert one.IsSortable() is True
    assert one.Compare(other) < 0
    assert other.Compare(one) > 0
    assert one.Compare(one) == 0
    assert ROOT.TPair().GetName() == ""


def test_a_pair_holds_what_it_is_given_and_that_can_be_changed():
    pair = ROOT.TPair()
    key, value = ROOT.TNamed("key", ""), ROOT.TNamed("value", "")
    pair.SetKey(key)
    pair.SetValue(value)
    assert (pair.Key(), pair.Value()) == (key, value)


def test_a_map_puts_a_value_as_its_add_does():
    held = ROOT.TMap()
    key, value = ROOT.TNamed("key", ""), ROOT.TNamed("value", "")
    held.Put(key, value)
    assert held.GetValue("key") is value


def test_a_clones_array_is_told_the_class_its_slots_hold():
    clones = ROOT.TClonesArray("TBox", 3)
    clones.SetClass("TLine")
    assert clones.GetClass().GetName() == "TLine"
    clones.SetClass(ROOT.TNamed("TH1F", ""))
    assert clones.GetClass().GetName() == "TH1F"


def test_a_clones_array_slot_asked_for_by_new_is_constructed_at_it() -> None:
    """``TClonesArray::New(index)`` is ``ConstructedAt(index)`` - ROOT's own spelling unless
    ``fgAlwaysReorder`` was asked for - so the slot is made once and handed back again."""
    clones = ROOT.TClonesArray("TBox", 3)
    made = clones.New(1)
    assert made is clones.ConstructedAt(1)
    assert made is clones.New(1)


def test_a_clones_array_expands_to_the_objects_asked_for_keeping_the_ones_it_holds():
    """``ExpandCreate(n)``: ROOT makes the objects of the slots that were not filled yet and
    leaves the ones it holds alone, which is how ``roottest``'s ``writeclass`` grows an array
    from one object to two between two fills and still writes what it put in slot 0."""
    clones = ROOT.TClonesArray("TNamed", 5)
    clones.ExpandCreate(3)
    assert (clones.GetEntries(), clones.GetSize()) == (3, 5)
    kept = clones.At(0)
    kept.SetName("kept")
    clones.ExpandCreate(5)
    expect(
        (clones.At(0), kept),
        ([obj.GetName() for obj in clones], ["kept", "", "", "", ""]),
        (len(list(clones)), 5),
    )
    # Past the room it has the array grows, and ROOT's growth is its own: six slots wanted of
    # five make ten, which is the count the array keeps afterwards for the slot asked of it.
    clones.ExpandCreate(6)
    assert (clones.GetEntries(), clones.GetSize(), clones.At(5).GetName()) == (6, 10, "")
    clones.ExpandCreate(0)
    assert (clones.GetEntries(), clones.GetSize(), list(clones)) == (0, 10, [])


def test_a_clones_array_made_shorter_destroys_the_objects_it_stops_holding():
    """The objects past ``n`` are destroyed, and the empty slots among them hold nothing to
    destroy - a branch that shrinks its array between two fills gets the memory back."""
    clones = ROOT.TClonesArray("TNamed", 3)
    kept, gone = _spy_at(clones, 0), _spy_at(clones, 2)
    clones.ExpandCreate(1)
    expect(
        ((kept.destroyed, gone.destroyed), (False, True)),
        ((clones.GetEntries(), clones.At(0)), (1, kept)),
    )
    grown = clones.ConstructedAt(2)
    assert (type(grown).__name__, grown.GetName(), grown is gone) == ("TNamed", "", False)


def test_a_clones_array_expanded_to_a_negative_number_says_root_s_error(capfd):
    clones = ROOT.TClonesArray("TNamed", 2)
    clones.ExpandCreate(2)
    clones.ExpandCreate(-1)
    said = capfd.readouterr().err
    assert "Error in <TClonesArray::ExpandCreate>: n must be positive (-1)" in said
    assert clones.GetEntries() == 2


def test_a_containers_member_is_asked_for_the_class_of_the_container_itself():
    """``TStreamerElement::GetClass`` - ``GetClassPointer``'s answer - is the class of the
    member's own type name, so a container's is the container's and not the held type's.
    ``roottest``'s ``cling/stl/map`` asks it of a ``map<int,map<int,int> >`` member to show
    that map has a collection proxy of its own and is not emulated."""
    from xrdroot.pyroot.core import reflection

    def element(kind: str, typename: str, extras: tuple[int, ...]):
        made = (kind, "member", "", 300, 24, 1, 0, (0,) * 5, typename, extras)
        return reflection.element_of(made)

    nested = element("TStreamerSTL", "map<int,map<int,int> >", (4, 61))
    held = nested.GetClass()
    proxy = held.GetCollectionProxy()
    expect(
        (held.GetName(), "map<int,map<int,int> >"),
        (proxy is not None, True),
        (bool(proxy.GetProperties() & ROOT.TVirtualCollectionProxy.kIsEmulated), False),
        (element("TStreamerSTL", "vector<TNamed>", (1, 61)).GetClass().GetName(), "vector<TNamed>"),
        (element("TStreamerBasicType", "int", ()).GetClass(), None),
    )


def test_a_bare_std_name_is_the_std_template_pyroot_gives():
    """PyROOT resolves a bare ``list``, ``map`` and their kin to the ``std::`` template of
    that name, which is how a translated macro's ``list<Track>`` reaches the namespace."""
    from xrdroot.cppstd.containers import TEMPLATES

    held = ROOT.list[int]()
    held.push_back(3)
    held.push_front(1)
    expect(
        (list(held), [1, 3]),
        (ROOT.list[int] is TEMPLATES["list"][int], True),
        (ROOT.map[str, int] is TEMPLATES["map"][str, int], True),
        (ROOT.vector[float] is TEMPLATES["vector"][float], True),
        (ROOT.pair[int, int].__cpp_name__, "pair<int,int>"),
    )


def test_a_name_that_is_no_std_template_is_not_here():
    """Every other name is an ``AttributeError``, which is how the namespace reads "not
    here" - a refusal would turn each lookup of it into a failure."""
    import xrdroot.pyroot.core.collections as collections

    for missing in ("no_such_template", "_private"):
        with pytest.raises(AttributeError, match="has no attribute"):
            getattr(collections, missing)


def test_an_object_is_found_by_name_however_the_list_has_changed():
    """``FindObject`` reads an index by name that every mutation - and every rename anywhere -
    makes stale, so what it finds is what a scan of the list finds, after any change."""
    held = ROOT.TList()
    other = ROOT.TList()
    operations = (
        lambda: held.Add(ROOT.TNamed("a", "")),
        lambda: held.Add(ROOT.TNamed("b", "")),
        lambda: held.AddFirst(ROOT.TNamed("c", "")),
        lambda: held.AddLast(ROOT.TNamed("d", "")),
        lambda: held.AddAt(ROOT.TNamed("e", ""), 1),
        lambda: held.AddBefore(held.First(), ROOT.TNamed("f", "")),
        lambda: held.AddAfter(held.First(), ROOT.TNamed("g", "")),
        lambda: held.insert(2, ROOT.TNamed("h", "")),
        lambda: held.reverse(),
        lambda: held.Sort(),
        lambda: held.Sort(False),
        lambda: held.pop(0),
        lambda: held.RemoveAt(1),
        lambda: held.Remove(held.At(0)),
        lambda: held.__setitem__(0, ROOT.TNamed("i", "")),
        lambda: held.__delitem__(1),
        lambda: held.AddAll(other),
        lambda: held.At(0).SetName("renamed"),
        lambda: other.Add(ROOT.TNamed("renamed", "")),
        lambda: held.Clear(),
    )
    for at, operation in enumerate(operations):
        operation()
        for name in ("a", "b", "c", "d", "e", "f", "g", "h", "i", "renamed"):
            scanned = next(
                (item for item in list(held) if item is not None and item.GetName() == name), None
            )
            assert held.FindObject(name) is scanned, (at, name)


def test_an_object_that_cannot_say_its_name_yet_is_indexed_when_it_can():
    """A histogram is appended to its directory while it is still being made, and a file's
    objects are in its list while they are torn down: one that cannot say its name is left
    out of the index by name until it can, and is found once it can."""
    class _Mute:
        named = False

        def GetName(self):
            if not self.named:
                raise AttributeError("not made yet")
            return "mute"

    held = ROOT.TList()
    mute = _Mute()
    held.Add(mute)  # no name to give: nothing to index it under
    assert held.FindObject("mute") is None
    held.Add(_Mute())  # and one that is still being made: it stays waiting
    assert held.FindObject("mute") is None
    mute.named = True
    assert held.FindObject("mute") is mute  # settled into the index as soon as it has one
    assert held.FindObject("nothing") is None
    held.Remove(mute)
    assert held.FindObject("mute") is None
    # an index that is stale already settles nothing into it: the build that follows finds
    # the object by reading the list, as it always can
    held.reverse()
    late = _Mute()
    held.Add(late)
    late.GetName = lambda: "late"
    assert held.FindObject("late") is late


def test_an_obj_strings_string_is_a_tstring_that_adds_and_answers_data():
    """ROOT's ``String()`` is a ``const TString &``, which ROOT's own ``Tokenize`` loop
    relies on: ``(osBranch->String() + "*").Data()`` is the branch-status wildcard."""
    text = ROOT.TObjString("r1")
    assert (text.String() + "*").Data() == "r1*"


def test_a_proxy_allocates_and_a_guard_points_it_at_one_collection() -> None:
    """ROOT fills a collection of a basic type through the address ``At`` gives, inside a
    ``TVirtualCollectionProxy::TPushPop`` - roottest's generator does both - so ``Allocate`` leaves
    the container holding zeros, ``At`` answers a slot a write lands in, and the guard is what makes
    the proxy see that collection while it lives.
    """
    import xrdroot.pyroot as ROOT

    proxy = ROOT.TVirtualCollectionProxy(ROOT.TClass("vector<int>"))
    made: list[int] = []
    with_proxy = ROOT.TVirtualCollectionProxy.TPushPop(proxy, made)
    proxy.Allocate(3, False)
    assert proxy.Size() == 3
    for index in range(proxy.Size()):
        proxy.At(index)[0] = index + 1
    with_proxy._destruct()
    assert list(made) == [1, 2, 3]  # the container keeps the numbers, not cells
    assert proxy.Size() == 0  # the guard restored what the proxy held, which is nothing
    with_proxy._destruct()  # a second end is nothing: the guard has already restored it
    assert proxy.Size() == 0
    # a proxy holding nothing allocates nothing, and the guard of a null collection pushes no scope
    proxy.Allocate(2, True)
    assert proxy.Size() == 0
    nothing = ROOT.TVirtualCollectionProxy.TPushPop(proxy, None)
    nothing._destruct()
    assert proxy.Size() == 0


def test_a_proxy_allocates_a_pointers_slot_a_class_object_and_a_keyed_item() -> None:
    """A collection of pointers holds addresses, a class's proxy makes its value class's objects,
    and a keyed container answers its n-th item rather than indexing by key."""
    import xrdroot.pyroot as ROOT

    pointers = ROOT.TVirtualCollectionProxy(ROOT.TClass("vector<TNamed*>"))
    pointed = ROOT.std.vector["TNamed*"]()
    pointed_guard = ROOT.TVirtualCollectionProxy.TPushPop(pointers, pointed)
    pointers.Allocate(1, False)
    pointed_guard._destruct()
    assert len(pointed) == 1 and pointed[0] is None  # a pointer slot, empty until filled
    # a keyed container answers its n-th item, which is the pair it holds
    mapped = ROOT.TVirtualCollectionProxy(ROOT.TClass("map<int,double>"))
    table = ROOT.std.map["int", "double"]()
    table[1] = 2.0
    mapped.PushProxy(table)
    assert mapped.At(0) == (1, 2.0)
    mapped.PopProxy()
    # a collection of objects answers the object itself, which is what a walker fills member by
    # member; an item reference answers the value it points at, a pair as the two it holds
    named = ROOT.TVirtualCollectionProxy(ROOT.TClass("vector<TNamed>"))
    objects: list[object] = []
    guard = ROOT.TVirtualCollectionProxy.TPushPop(named, objects)
    named.Allocate(2, False)
    assert named.At(0) is objects[0]  # a collection of objects answers the object itself
    guard._destruct()
    assert [type(one).__name__ for one in objects] == ["TNamed", "TNamed"]
    from xrdroot.cppstd.cells import ItemRef
    from xrdroot.cppstd.objects import Pair

    assert ItemRef([Pair(1, 2.0)], 0) == (1, 2.0)



def test_an_iterator_category_starts_an_algorithm_at_the_object_it_is_at():
    """``TIterCategory<TList>`` is what ``std::find_if`` is handed: ``Begin`` is the first
    object, not the place before it, and ``End`` is a walk over nothing."""
    held = ROOT.TList()
    for text in ("a", "b", "c"):
        held.Add(ROOT.TObjString(text))
    walk = ROOT.TIterCategory["TList"](held)
    assert [str(item) for item in walk.Begin()] == ["a", "b", "c"]
    walk.Begin()
    walk.Next()
    assert [str(item) for item in walk] == ["b", "c"]
    assert list(ROOT.TIterCategory.End()) == []


def test_a_macro_finds_an_object_of_a_list_with_the_standard_algorithms(capsys):
    from xrdroot.pycint.execute import run_source

    run_source(
        "struct Is { TString fWhat; Is(const TString &s) : fWhat(s) {}\n"
        "  bool operator()(TObject *o) { return fWhat == o->GetName(); } };\n"
        'void f() { TList l; l.Add(new TNamed("a", "one")); l.Add(new TNamed("b", "two"));\n'
        "  TIterCategory<TList> it(&l);\n"
        '  auto found = std::find_if(it.Begin(), TIterCategory<TList>::End(), Is("b"));\n'
        '  printf("%s\\n", (*found)->GetTitle()); }\n',
        "f.C",
    )
    assert capsys.readouterr().out == "two\n"
def test_a_sorted_list_puts_each_object_in_its_place_and_equals_in_the_order_they_came(capfd):
    """The orders are the ones ROOT 6.40.04 printed for the same four objects."""
    up, down = ROOT.TSortedList(), ROOT.TSortedList(False)
    for at, name in enumerate("bcab"):
        up.Add(ROOT.TNamed(name, str(at)))
        down.Add(ROOT.TNamed(name, str(at)))
    expect(
        (" ".join(each.GetName() + each.GetTitle() for each in up), "a2 b0 b3 c1"),
        (" ".join(each.GetName() + each.GetTitle() for each in down), "c1 b0 b3 a2"),
        (up.IsAscending(), True),
        (down.IsAscending(), False),
    )
    up.Add(ROOT.TObject())
    assert up.GetSize() == 4
    assert "Error in <TSortedList::Add>: object must be sortable" in capfd.readouterr().err


def test_a_string_is_added_to_by_so_many_characters_of_another():
    """``Append(text, n)`` is ``n`` of the text's own characters, and of one character ``n``."""
    s = ROOT.TString()
    s.Append("hello", 3).Append("x", 3).Append(b"abc").Prepend(ROOT.TString("hello"), 2)
    s.Prepend("y", 2).Insert(2, "defg", 1)
    assert s == "yydhehelxxxabc"


def test_a_pointer_made_from_a_number_is_kept_as_the_pointer_it_is():
    """``roottest``'s ``datamodelevolution/misc/writeTree.C`` fills a list with ``(TObject *)1``,
    which is never read through. A pointer C++ made from a number names no object here, so a
    list keeps it as the pointer it is rather than refusing what ROOT holds all the same."""
    place = Dangling(1)
    held = ROOT.TList()
    held.Add(place)
    assert held.GetEntries() == 1
    assert held.At(0) is place
    assert "naming no object here" in repr(held.At(0))
