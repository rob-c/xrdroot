"""The Files panel: what is in the open files, and what a click on each row does.

Every fixture is written here with xrdroot's own writer, so what is asserted is what the
library wrote and read back: a file of a tree, a folder, a histogram and a graph, and a tree
whose branches are one number, a word, a flag and an array per entry. Each item is held to its
one-line answer, because that line is the whole of what a newcomer is told before clicking.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from xrdroot import create, file
from xrdroot.errors import ROOTError, UnsupportedFeatureError
from xrdroot.graph import Graph
from xrdroot.gui.bench import explorer
from xrdroot.gui.bench.explorer import Explorer
from xrdroot.hist import Histogram

#: The committed file written by real ROOT with a tree whose branches are split objects: the
#: one shape xrdroot's own writer cannot make, and so the only thing here not written by it.
SPLIT = Path(__file__).parent / "data" / "small-evnt-tree-fullsplit.root"

#: How many entries the fixture tree holds.
ENTRIES = 200


def _written(folder: Path, name: str = "sample.root") -> Path:
    """A file of one tree, a second tree, and a folder holding a histogram and a graph."""
    rng = np.random.default_rng(11)
    path = folder / name
    with create(str(path)) as held:
        held["events"] = {
            "m": rng.normal(5.0, 0.3, ENTRIES),
            "n": rng.integers(0, 5, ENTRIES).astype(np.int32),
            "ok": rng.integers(0, 2, ENTRIES) == 1,
            "name": np.array(["a", "b"] * (ENTRIES // 2)),
            "v": [np.arange(one % 3 + 1, dtype=float) for one in range(ENTRIES)],
        }
        held["other"] = {"x": np.arange(10.0)}
        held["dir/h_m"] = Histogram.new(
            "h_m", np.linspace(0.0, 10.0, 11), np.arange(10.0), title="a mass"
        )
        held["dir/g"] = Graph.new("g", np.arange(5.0), np.arange(5.0) ** 2)
        held["note"] = "a word, kept beside the objects"
    return path


@pytest.fixture(scope="module")
def sample(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The fixture file, written once for every test in this module."""
    return _written(tmp_path_factory.mktemp("explorer"))


@pytest.fixture
def files(sample: Path) -> Explorer:
    """An Explorer over a freshly opened fixture file, fresh per test."""
    explorer = Explorer()
    explorer.open(sample)
    return explorer


def test_opening_the_same_file_twice_opens_it_once(files: Explorer, sample: Path) -> None:
    again = files.open(sample)
    assert again.key == "sample.root"
    assert [one.key for one in files.roots()] == ["sample.root"]


def test_a_file_that_cannot_be_read_is_refused_with_the_readers_sentence(
    tmp_path: Path,
) -> None:
    broken = tmp_path / "broken.root"
    broken.write_text("this is not a ROOT file")
    with pytest.raises(ROOTError, match="bytes were expected"):
        Explorer().open(broken)


def test_a_file_lists_its_keys_and_says_what_each_one_is(files: Explorer) -> None:
    top = files.roots()[0]
    assert top.kind == "file" and top.name == "sample.root" and top.expandable
    assert top.detail == "ROOT file · 4 keys"
    listed = {one.name: one for one in files.children(top.key)}
    assert sorted(listed) == ["dir", "events", "note", "other"]
    assert listed["events"].kind == "tree"
    assert listed["events"].detail == "TTree · 200 entries"
    assert listed["events"].expandable and not listed["events"].plottable
    assert listed["dir"].kind == "directory" and listed["dir"].detail == "folder · 2 keys"


def test_an_object_the_window_cannot_draw_is_listed_and_has_no_children(files: Explorer) -> None:
    note = files.item("sample.root:note")
    assert note.kind == "object" and note.detail == "string"
    assert not note.plottable and not note.expandable
    assert files.children(note.key) == []


def test_a_folder_lists_its_histogram_and_its_graph(files: Explorer) -> None:
    listed = {one.name: one for one in files.children("sample.root:dir")}
    assert listed["h_m"].kind == "histogram" and listed["h_m"].plottable
    assert listed["h_m"].detail == "TH1D · 45 entries"
    assert listed["g"].kind == "graph" and listed["g"].plottable
    assert listed["g"].detail == "TGraph · 5 points"
    assert listed["h_m"].expandable is False and listed["g"].expandable is False
    assert files.children("sample.root:dir/h_m") == []


def test_a_tree_lists_its_branches_with_their_types(files: Explorer) -> None:
    listed = {one.name: one for one in files.children("sample.root:events")}
    assert {"m", "n", "name", "ok", "v"} <= set(listed)
    assert listed["m"].detail == "float64" and listed["m"].plottable
    assert listed["n"].detail == "int32"
    assert listed["name"].detail == "str"
    assert listed["v"].detail == "float64 · variable"
    assert all(one.expandable is False for one in listed.values())


def test_a_leaf_has_no_children(files: Explorer) -> None:
    assert files.children("sample.root:events/m") == []


def test_a_split_object_lists_its_members_under_it() -> None:
    explorer = Explorer()
    explorer.open(SPLIT)
    tree_key = "small-evnt-tree-fullsplit.root:tree"
    split = explorer.item(f"{tree_key}/evt")
    assert split.detail.startswith("split object · ")
    assert split.expandable and not split.plottable
    members = explorer.children(split.key)
    assert "I32" in [one.name for one in members]
    assert all(one.key.startswith(f"{tree_key}/") for one in members)
    assert all(one.plottable for one in members if one.name != "P3")
    nested = explorer.item(f"{tree_key}/P3")
    assert [one.name for one in explorer.children(nested.key)] == ["P3.Px", "P3.Py", "P3.Pz"]
    assert explorer.tree(f"{tree_key}/I32").num_entries == 100


def test_a_key_no_open_file_has_names_nothing(files: Explorer) -> None:
    with pytest.raises(UnsupportedFeatureError, match="names nothing"):
        files.children("elsewhere.root:events")


def test_the_sentence_about_no_open_file_says_there_are_none() -> None:
    with pytest.raises(UnsupportedFeatureError, match="none yet"):
        Explorer().children("sample.root:events")


def test_a_key_that_is_not_in_its_file_is_refused_by_name(files: Explorer) -> None:
    with pytest.raises(UnsupportedFeatureError, match="holds no key called 'nope'"):
        files.children("sample.root:nope")


def test_a_key_inside_an_object_that_holds_nothing_is_refused(files: Explorer) -> None:
    with pytest.raises(UnsupportedFeatureError, match="holds nothing inside it"):
        files.children("sample.root:dir/h_m/x")


def test_a_branch_a_tree_does_not_have_is_refused_by_name(files: Explorer) -> None:
    with pytest.raises(UnsupportedFeatureError, match="has no branch called 'nope'"):
        files.children("sample.root:events/nope")


def test_find_searches_every_open_file_through_every_level(files: Explorer) -> None:
    found = [one.key for one in files.find("M")]
    assert "sample.root:events/m" in found and "sample.root:dir/h_m" in found
    assert "sample.root:dir/g" not in found
    assert [one.key for one in files.find("nothing at all")] == []


def test_the_tree_of_a_branch_is_the_tree_the_branch_belongs_to(files: Explorer) -> None:
    assert files.tree("sample.root:events/m").num_entries == ENTRIES
    assert files.tree("sample.root:events").num_entries == ENTRIES


def test_the_tree_of_something_that_is_not_one_is_refused(files: Explorer) -> None:
    with pytest.raises(UnsupportedFeatureError, match="not a tree or a branch of one"):
        files.tree("sample.root:dir")


def test_a_histogram_and_a_graph_are_read_from_their_file(files: Explorer) -> None:
    histogram = files.object("sample.root:dir/h_m")
    assert isinstance(histogram, Histogram) and histogram.title == "a mass"
    graph = files.object("sample.root:dir/g")
    assert isinstance(graph, Graph) and list(graph.x) == [0.0, 1.0, 2.0, 3.0, 4.0]


def test_an_object_that_is_not_a_histogram_or_a_graph_is_refused(files: Explorer) -> None:
    with pytest.raises(UnsupportedFeatureError, match="reads histograms and graphs"):
        files.object("sample.root:events/m")


def test_closing_a_file_drops_it_and_everything_inside_it(files: Explorer) -> None:
    files.tree("sample.root:events")
    files.close("sample.root:events/m")
    assert files.roots() == []
    assert files.find("m") == []
    with pytest.raises(UnsupportedFeatureError, match="names nothing"):
        files.tree("sample.root:events")


def test_closing_a_file_that_is_not_open_is_refused(files: Explorer) -> None:
    with pytest.raises(UnsupportedFeatureError, match="nothing to close"):
        files.close("elsewhere.root")


def test_a_second_file_of_the_same_name_keeps_its_own_key(tmp_path: Path) -> None:
    explorer = Explorer()
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    first = _written(tmp_path / "one")
    second = _written(tmp_path / "two")
    explorer.open(first)
    other = explorer.open(second)
    assert other.key == str(second)
    assert [one.key for one in explorer.roots()] == ["sample.root", str(second)]
    assert explorer.children(other.key)[0].key.startswith(str(second))


# -- the folders ------------------------------------------------------------------------------


def _folded(folder: Path) -> Path:
    """A file kept as a real analysis file is: a tree two folders in, and a histogram beside it.

    An LHCb ntuple holds ``Btree/DecayTree`` with nothing but the folders above it at the top
    level, which is the shape that made a window listing one level of a file show two dead
    folders and no data.
    """
    path = folder / "folded.root"
    with create(str(path)) as held:
        held["Btree/DecayTree"] = {"m": np.arange(40.0)}
        held["Btree/Lumi"] = {"l": np.arange(4.0)}
        held["a/b/h"] = Histogram.new("h", np.linspace(0.0, 10.0, 6), np.arange(5.0))
    return path


def test_a_folder_holds_folders_and_a_folder_s_keys_are_its_own(files: Explorer) -> None:
    inside = files.item("sample.root:dir")
    assert inside.kind == "directory" and inside.expandable
    assert [one.name for one in files.children(inside.key)] == ["h_m", "g"]


def test_the_trees_of_a_file_are_found_however_deep_they_sit(tmp_path: Path) -> None:
    explorer = Explorer()
    explorer.open(_folded(tmp_path))
    search = explorer.trees("folded.root")
    assert search.keys() == ["folded.root:Btree/DecayTree", "folded.root:Btree/Lumi"]
    assert search.paths() == ["Btree/DecayTree", "Btree/Lumi"]  # largest first
    assert search.looked == 6 and not search.stopped


def test_a_file_of_one_tree_two_folders_in_finds_it_and_nothing_else() -> None:
    explorer = Explorer()
    explorer.open(SPLIT)
    search = explorer.trees("small-evnt-tree-fullsplit.root")
    assert search.paths() == ["tree"]  # the one tree is at the top of that file
    assert not search.stopped


def test_looking_for_trees_reads_directory_keys_and_never_a_basket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The whole point of the search is that a two-gigabyte file answers it: what it reads is
    each folder's own key list and each tree's one record, and never a basket of entries, so
    the cost is a few kilobytes whatever the tree holds."""
    path = tmp_path / "big.root"
    with create(str(path)) as held:
        held["a/b/t"] = {"x": np.arange(200_000.0), "y": np.arange(200_000.0)}
    sizes: list[int] = []
    original = file.Source.read

    def counted(source: Any, offset: int, size: int) -> bytes:
        sizes.append(size)
        return original(source, offset, size)

    monkeypatch.setattr(file.Source, "read", counted)
    explorer = Explorer()
    explorer.open(path)
    before = sum(sizes)
    search = explorer.trees("big.root")
    assert search.keys() == ["big.root:a/b/t"]
    assert sum(sizes) - before < 20_000  # the file is a megabyte, and one basket is most of it


def test_the_search_stops_at_depth_and_says_so(tmp_path: Path, monkeypatch: pytest.MonkeyPatch
                                              ) -> None:  # fmt: skip
    path = tmp_path / "deep.root"
    with create(str(path)) as held:
        held["/".join(["d"] * 4) + "/t"] = {"x": np.arange(3.0)}
    monkeypatch.setattr(explorer, "MAX_DEPTH", 3)
    files = Explorer()
    files.open(path)
    search = files.trees("deep.root")
    assert search.trees == () and search.stopped
    assert search.looked == 3  # three folders, and the fourth was not looked in


def test_the_search_stops_at_its_key_budget_and_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "wide.root"
    with create(str(path)) as held:
        for at in range(6):
            held[f"w/t{at}"] = {"x": np.arange(float(at))}
    monkeypatch.setattr(explorer, "MAX_KEYS", 3)
    files = Explorer()
    files.open(path)
    search = files.trees("wide.root")
    assert search.looked == 3 and search.stopped
    assert len(search.trees) < 6


def test_the_limits_are_the_ones_the_note_names() -> None:
    assert explorer.MAX_DEPTH == 8 and explorer.MAX_KEYS == 5_000
    assert explorer.LISTED == 200


def test_a_folder_of_more_than_two_hundred_keys_lists_two_hundred_and_a_last_row(
    tmp_path: Path,
) -> None:
    path = tmp_path / "many.root"
    with create(str(path)) as held:
        for at in range(250):
            held[f"many/h{at}"] = Histogram.new(f"h{at}", np.linspace(0.0, 4.0, 3),
                                                np.arange(2.0))  # fmt: skip
    files = Explorer()
    files.open(path)
    listed = files.children("many.root:many")
    assert len(listed) == explorer.LISTED + 1
    assert [one.name for one in listed[:2]] == ["h0", "h1"]
    last = listed[-1]
    assert last.kind == "more"
    assert last.name == "\u2026 50 more - type in the filter to find one"
    assert not last.expandable and not last.plottable
    assert files.children("many.root:many")[0].name == "h0"  # a lid on the listing, not a cut


def test_the_filter_finds_a_key_the_listing_left_out(tmp_path: Path) -> None:
    path = tmp_path / "many.root"
    with create(str(path)) as held:
        for at in range(250):
            held[f"many/h{at}"] = Histogram.new(f"h{at}", np.linspace(0.0, 4.0, 3),
                                                np.arange(2.0))  # fmt: skip
    files = Explorer()
    files.open(path)
    assert [one.key for one in files.find("h249")] == ["many.root:many/h249"]


def test_find_reaches_into_every_folder_of_every_file(tmp_path: Path) -> None:
    files = Explorer()
    files.open(_folded(tmp_path))
    assert [one.key for one in files.find("lumi")] == ["folded.root:Btree/Lumi"]
    assert [one.key for one in files.find("h")] == ["folded.root:a/b/h"]
