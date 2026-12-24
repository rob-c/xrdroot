"""ROOT 7's file, ``ROOT.Experimental.RFile``: objects put at a path and got back from it."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.rfile import RFileError, RKeyInfo

RFile = ROOT.Experimental.RFile


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _hist(name: str = "hist", entries: int = 3) -> object:
    made = ROOT.TH1D(name, "a title", 10, 0, 10)
    for value in range(entries):
        made.Fill(value)
    return made


def test_objects_put_at_paths_are_listed_depth_first_and_got_back_detached() -> None:
    hist = _hist()
    with RFile.Recreate("f.root") as out:
        out.Put("hist", hist)
        out.Put("a/hist", hist)
        out.Put("/a//b/hist", hist)
        out.Flush()
    assert hist.GetDirectory() is not None  # Put leaves the object's owner alone
    with RFile.Open("f.root") as read:
        keys = read.ListKeys()
        assert [(key.GetPath(), key.GetClassName(), key.GetCycle()) for key in keys] == [
            ("hist", "TH1D", 1), ("a/hist", "TH1D", 1), ("a/b/hist", "TH1D", 1)]  # fmt: skip
        assert keys[0].GetTitle() == "a title" and keys[0].GetCategory() == RKeyInfo.kObject
        got = read.Get["TH1D"]("a/b/hist")
        assert got.GetEntries() == 3 and got.GetDirectory() is None
        assert read.Get("a/b/nothing") is None and read.Get("x/hist") is None
        assert read.Get[ROOT.TH1D]("hist") is not None
        assert read.Get[ROOT.TGraph]("hist") is None and read.Get["TGraph"]("hist") is None
        assert read.Get("a").ClassName() == "TDirectoryFile"


def test_listing_takes_a_base_path_and_flags_for_directories_and_depth() -> None:
    with RFile.Recreate("f.root") as out:
        out.Put("top", _hist("top"))
        out.Put("a/b/deep", _hist("deep"))
    read = RFile.Open("f.root")
    dirs = read.ListKeys("", listObjects=False, listDirs=True)
    assert [(key.GetPath(), key.GetCategory()) for key in dirs] == [
        ("a", RKeyInfo.kDirectory), ("a/b", RKeyInfo.kDirectory)]  # fmt: skip
    assert [key.GetPath() for key in read.ListKeys("a/b")] == ["a/b/deep"]
    assert [key.GetPath() for key in read.ListKeys("/", listRecursive=False)] == ["top"]
    assert read.ListKeys("nowhere") == []
    assert repr(read.GetKeyInfo("a/b/deep")) == "<RKeyInfo a/b/deep;1 of TH1D>"
    assert read.GetKeyInfo("top").GetPath() == "top"
    assert read.GetKeyInfo("a/none") is None and read.GetKeyInfo("x/top") is None
    read.Flush()  # a file opened to read has nothing to write out
    read.Close()


def test_an_object_is_written_over_only_when_asked_and_its_older_cycle_kept_if_wanted() -> None:
    out = RFile.Recreate("f.root")
    out.Put("h", _hist("h", 1))
    with pytest.raises(RFileError, match="trying to overwrite the object at 'h', of class TH1D"):
        out.Put("h", _hist("h", 2))
    out.Overwrite("h", _hist("h", 2))
    out.Overwrite("h", _hist("h", 3), False)
    out._destruct()
    read = RFile.Open("f.root")
    assert [(key.GetPath(), key.GetCycle()) for key in read.ListKeys()] == [("h", 3), ("h", 1)]
    assert read.Get("h").GetEntries() == 3


def test_a_bad_path_a_read_only_file_and_a_missing_one_are_refused() -> None:
    out = RFile.Recreate("f.root")
    out.Put("h", _hist("h"))
    out.Put("d/h", _hist("h"))
    for path in ("", "/", "a/../h", "./h"):
        with pytest.raises(RFileError, match="names no object"):
            out.Put(path, _hist())
    with pytest.raises(RFileError, match="goes through 'h', which is an object"):
        out.Put("h/x", _hist())
    with pytest.raises(RFileError, match="'d' is a directory"):
        out.Put("d", _hist())
    out.Close()
    with pytest.raises(RFileError, match="was opened to read"):
        RFile.Open("f.root").Put("x", _hist())
    with pytest.raises(RFileError, match=r"failed to open the file 'missing\.root'"):
        RFile.Open("missing.root")


def test_an_updated_file_is_added_to_and_print_lists_what_it_holds(capsys) -> None:
    with RFile.Update("f.root") as made:
        made.Put("one", _hist("one"))
    with RFile.Update("f.root") as added:
        added.Put("dir/two", _hist("two"))
    RFile.Open("f.root").Print()
    assert capsys.readouterr().out == "one;1 TH1D\ndir/two;1 TH1D\n"


def test_the_experimental_namespace_has_the_file_and_rntuple_processor() -> None:
    assert ROOT.Experimental.RKeyInfo is RKeyInfo
    assert ROOT.Experimental.RNTupleProcessor is ROOT.RNTupleProcessor
    assert ROOT.Experimental.RNTupleOpenSpec is ROOT.RNTupleOpenSpec


def test_a_value_no_dictionary_describes_is_put_only_with_its_class_named() -> None:
    with RFile.Recreate("f.root") as out:
        for untyped in (2, [2, 3], {"a": 1}):
            with pytest.raises(TypeError, match="is not supported by ROOT I/O"):
                out.Put("foo", untyped)
        out.Put["std::vector<int>"]("bar", [2, 3])
        out.Put("str", "foobar")
    with RFile.Open("f.root") as read:
        assert [(key.GetPath(), key.GetClassName()) for key in read.ListKeys()] == [
            ("bar", "std::vector<int>"), ("str", "std::string")]  # fmt: skip
        # A ``std::string`` read back compares with the bytes it was written from, as cppyy's.
        text = read.Get("str")
        assert text == b"foobar" and text == "foobar"


def test_a_refusal_from_the_file_layer_is_an_r_exception_a_script_can_catch() -> None:
    with RFile.Recreate("f.root") as out:
        out.Put("h", _hist("h"))
    with pytest.raises(ROOT.RException, match="was opened to read"):
        RFile.Open("f.root").Put("x", _hist())
    assert issubclass(RFileError, ROOT.RException)
