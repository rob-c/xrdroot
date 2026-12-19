"""``ROOT::ReadSpeed``: the bytes a tree's branches cost, and the program's arguments.

The two sums ``tree/readspeed``'s test asserts on are ROOT's: the bytes of the
values read, which is ``TBranch::GetEntry``'s arithmetic, and the bytes of the
file's basket records it took, which is what a read of them asks for. Both are
checked against a file this test writes, so that a change in the writer's basket
sizes shows up here rather than only in the gtest.
"""

from __future__ import annotations

import types

import numpy as np
import pytest

from xrdroot.pyroot import TFile, TTree
from xrdroot.pyroot.stl import std
from xrdroot.pyroot.trees import readspeed as speed
from xrdroot.pyroot.trees.readspeed import (
    Args,
    ByteData,
    Data,
    EntryRange,
    EvalThroughput,
    EvalThroughputMT,
    EvalThroughputST,
    GetClusters,
    GetMatchingBranchNames,
    MergeClusters,
    ParseArgs,
    PrintThroughput,
    ReadSpeedRegex,
    ReadTree,
    Result,
)

#: The entries of the tree these tests read: enough for a basket, few enough to fill quickly.
ENTRIES = 50


def _written(directory, name: str = "speed.root", basket_size: int = 0) -> str:
    """A file with a branch of numbers and one of vectors, which is two kinds of basket."""
    path = str(directory / name)
    f = TFile(path, "recreate")
    t = TTree("t", "for reading")
    x, v = np.zeros(1, "i4"), std.vector["float"]()
    branch = t.Branch("x", x, "x/I")
    if basket_size:
        branch.SetBasketSize(basket_size)
    t.Branch("v", v)
    for i in range(ENTRIES):
        x[0] = i
        v.clear()
        v.push_back(float(i))
        t.Fill()
    t.Write()
    f.Close()
    return path


def test_a_branch_read_counts_its_values_and_the_records_that_carried_them(tmp_path):
    """The two numbers are ROOT's: one entry of an ``Int_t`` is four bytes, and the baskets
    that hold them are what the file serves."""
    path = _written(tmp_path)
    f = TFile.Open(path)
    tree, read = f.Get("t"), ReadTree(f, "t", ["x"])
    assert read.fUncompressedBytesRead == ENTRIES * 4
    assert read.fCompressedBytesRead == tree.GetBranch("x").GetZipBytes()
    f.Close()


def test_a_range_counts_only_the_entries_it_asked_for(tmp_path):
    path = _written(tmp_path)
    f = TFile.Open(path)
    read = ReadTree(f, "t", ["x"], EntryRange(1, 3))
    assert read.fUncompressedBytesRead == 8
    whole = ReadTree(f, "t", ["x"])
    assert read.fCompressedBytesRead == whole.fCompressedBytesRead  # one basket holds all of them
    f.Close()


def test_a_range_that_lies_between_baskets_reads_only_the_ones_it_touches(tmp_path):
    """A branch of several baskets: the ones the range misses are neither read nor counted."""
    path = _written(tmp_path, basket_size=40)  # a basket every few entries, so several
    f = TFile.Open(path)
    tree = f.Get("t")
    held = tree._reader_record("x")
    assert len(held.basket_bytes) > 3  # the branch the range is read of is in two of them
    middle = held.basket_entry[2], held.basket_entry[3]
    read = ReadTree(f, "t", ["x"], EntryRange(int(middle[0]), int(middle[1])))
    assert read.fUncompressedBytesRead == (int(middle[1]) - int(middle[0])) * 4
    assert read.fCompressedBytesRead == held.basket_bytes[2]
    f.Close()


def test_a_branch_of_entries_of_their_own_sizes_counts_each_ones_own_bytes(tmp_path):
    """A ``std::vector`` leaf has a table of where each entry begins, so its entries are each
    as long as that entry says rather than all one size."""
    path = _written(tmp_path)
    f = TFile.Open(path)
    read = ReadTree(f, "t", ["v"])
    held = f.Get("t")._reader_branch("v").basket(0)
    assert read.fUncompressedBytesRead == held.last - held.keylen
    assert read.fUncompressedBytesRead > ENTRIES * 4  # each entry carries how many values it has
    f.Close()


def test_a_tree_a_branch_and_a_range_that_is_not_there_are_each_refused(tmp_path, capsys):
    path = _written(tmp_path)
    f = TFile.Open(path)
    with pytest.raises(RuntimeError, match="Could not retrieve tree 't2' from file"):
        ReadTree(f, "t2", ["x"])
    with pytest.raises(RuntimeError, match="Could not retrieve branch 'z' from tree 't'"):
        ReadTree(f, "t", ["z"])
    with pytest.raises(RuntimeError, match=r"Range end \(99\) is beyond the end of tree 't'"):
        ReadTree(f, "t", ["x"], EntryRange(0, 99))
    f.Close()
    assert capsys.readouterr().err == ""


def test_a_branch_of_no_record_answers_no_bytes():
    """A branch a tree has no record of - one being filled, say - is no bytes of any kind."""
    nothing = types.SimpleNamespace(_reader_branch=lambda _: None, _reader_record=lambda _: None)
    assert speed._branch_bytes(nothing, "x", EntryRange(0, 1)) == ByteData(0, 0)
    assert speed._entries_bytes(types.SimpleNamespace(nevbuf=0), 0, 5) == 0


def test_a_pattern_names_the_branches_it_matches_and_the_file_is_shut(tmp_path):
    path = _written(tmp_path)
    assert GetMatchingBranchNames(path, "t", [ReadSpeedRegex("x", speed.re.compile("x"))]) == ["x"]
    both = [ReadSpeedRegex(".*", speed.re.compile(".*"))]
    assert GetMatchingBranchNames(path, "t", both) == ["x", "v"]


def test_a_pattern_that_matched_nothing_ends_the_program_saying_so(tmp_path, capsys):
    path = _written(tmp_path)
    with pytest.raises(SystemExit):
        GetMatchingBranchNames(path, "t", [ReadSpeedRegex("z_.*", speed.re.compile("z_.*"))])
    said = capsys.readouterr().err
    assert "Provided branch regexes didn't match any branches in tree 't'" in said


def test_a_pattern_one_file_matched_nothing_of_is_named(tmp_path, capsys):
    """One pattern matching and another not is nearly always a mistyped name, so ROOT ends
    the program listing the ones that matched nothing."""
    path = _written(tmp_path)
    wanted = [ReadSpeedRegex(text, speed.re.compile(text)) for text in (".*", "z_.*")]
    with pytest.raises(SystemExit):
        GetMatchingBranchNames(path, "t", wanted)
    said = capsys.readouterr().err
    assert "following regexes didn't match any branches" in said and "\tz_.*" in said


def test_every_file_is_read_in_turn_and_the_bytes_added_up(tmp_path):
    first, second = _written(tmp_path, "one.root"), _written(tmp_path, "two.root")
    data = Data(["t"], [first, second], ["x", "v"])
    result = EvalThroughputST(data)
    assert result.fUncompressedBytesRead > 2 * ENTRIES * 4
    assert result.fCompressedBytesRead > 0
    assert (result.fThreadPoolSize, result.fMTSetupRealTime) == (0, 0.0)
    assert result.fRealTime > 0.0 and result.fCpuTime > 0.0


def test_a_file_that_is_not_there_is_no_file_to_open(tmp_path, capsys):
    missing = tmp_path / "nowhere.root"
    with pytest.raises(RuntimeError, match=f"Could not open file '{missing}'"):
        EvalThroughputST(Data(["t"], [str(missing)], ["x"]))
    assert "Error in <TFile::TFile>: " in capsys.readouterr().err


def test_the_files_are_cut_into_clusters_and_lumped_into_tasks(tmp_path):
    path = _written(tmp_path)
    clusters = GetClusters(Data(["t"], [path], ["x"]))
    assert clusters == [[EntryRange(0, ENTRIES)]]
    few = [EntryRange(0, 10), EntryRange(10, 20)]
    assert MergeClusters([few], 10) == [few]  # fewer clusters than tasks: taken as they are
    five = [EntryRange(i, i + 1) for i in range(5)]
    assert MergeClusters([five], 2) == [[EntryRange(0, 3), EntryRange(3, 5)]]


def test_a_file_that_is_not_there_has_no_clusters(tmp_path):
    missing = str(tmp_path / "gone.root")
    with pytest.raises(RuntimeError, match="There was a problem opening file"):
        GetClusters(Data(["t"], [missing], ["x"]))


def test_a_threaded_run_reads_every_task_and_adds_the_same_bytes(tmp_path, capsys):
    path = _written(tmp_path)
    data = Data(["t"], [path], ["x", "v"])
    threaded = EvalThroughputMT(data, 2)
    assert capsys.readouterr().out.startswith("Total number of tasks: ")
    single = EvalThroughputST(data)
    assert threaded.fUncompressedBytesRead == single.fUncompressedBytesRead
    assert threaded.fCompressedBytesRead == single.fCompressedBytesRead
    assert threaded.fThreadPoolSize == 2 and threaded.fMTSetupRealTime > 0.0


def test_a_run_with_two_files_reads_each_on_the_thread_that_has_it(tmp_path):
    """A worker keeps the file it opened until a span of another file comes to it."""
    first, second = _written(tmp_path, "one.root"), _written(tmp_path, "two.root")
    data = Data(["t"], [first, second], ["x"])
    result = EvalThroughputMT(data, 2)
    assert result.fUncompressedBytesRead == 2 * ENTRIES * 4


def test_a_worker_keeps_the_file_it_opened_until_another_comes(tmp_path):
    """ROOT's slot stack hands a worker the file it last opened; so does this."""
    path = _written(tmp_path)
    with speed._Handles() as handles:
        first = handles.for_file(path)
        assert handles.for_file(path) is first
        assert str(first.GetName()) == path


def test_a_pool_larger_than_the_machine_says_what_it_really_ran_with(tmp_path, monkeypatch, capsys):
    path = _written(tmp_path)
    monkeypatch.setattr(speed, "_MACHINE_THREADS", 2)
    result = EvalThroughputMT(Data(["t"], [path], ["x"]), 8)
    assert result.fThreadPoolSize == 2
    assert "Running with 2 threads even though 8 were requested." in capsys.readouterr().err


def test_a_tree_with_no_entries_has_no_task_to_run(tmp_path, capsys):
    path = str(tmp_path / "empty.root")
    f = TFile(path, "recreate")
    t = TTree("t", "empty")
    t.Branch("x", np.zeros(1, "i4"), "x/I")
    t.Write()
    f.Close()
    result = EvalThroughputMT(Data(["t"], [path], ["x"]), 2)
    assert result.fUncompressedBytesRead == 0
    assert "Total number of tasks: 0" in capsys.readouterr().out


@pytest.mark.parametrize(
    "given, said",
    [
        (Data([], ["f.root"], ["x"]), "Please provide at least one tree name"),
        (Data(["t"], [], ["x"]), "Please provide at least one file name"),
        (Data(["t"], ["f.root"], []), "Please provide at least one branch name"),
        (
            Data(["t", "t2"], ["f.root"], ["x"]),
            "Please provide either one tree name or as many as the file names",
        ),
    ],
)
def test_what_a_run_was_given_is_checked_before_anything_is_read(given, said, capsys):
    with pytest.raises(SystemExit):
        EvalThroughput(given)
    assert said in capsys.readouterr().err


def test_the_aggregate_a_cxx_caller_builds_is_read_as_the_data_it_stands_for(tmp_path):
    """``EvalThroughput({{"t"}, {"f.root"}, {"x"}}, 0)`` reaches here as the lists in order."""
    path = _written(tmp_path)
    assert EvalThroughput([["t"], [path], ["x"]], 0).fUncompressedBytesRead == ENTRIES * 4
    both = EvalThroughput([["t"], [path], ["x", "v"], True], 0)  # four, the last the regex flag
    assert both.fUncompressedBytesRead > ENTRIES * 4
    same = Data(["t"], [path], ["x"])
    assert speed._data(same) is same


def test_the_names_the_program_was_run_with_are_read_into_what_it_will_do():
    args = ParseArgs(["root-readspeed", "--files", "a.root", "b.root", "--trees", "t1", "t2",
                      "--branches", "x", "y", "--threads", "4"])  # fmt: skip
    assert args.fShouldRun and not args.fData.fUseRegex and args.fNThreads == 4
    assert args.fData.fFileNames == ["a.root", "b.root"]
    assert args.fData.fTreeNames == ["t1", "t2"] and args.fData.fBranchNames == ["x", "y"]
    assert not args.fAllBranches


def test_every_branch_switch_and_the_two_numbers_are_read():
    regex = ParseArgs(["root-readspeed", "--files", "a.root", "--branches-regex", "x.*"])
    assert regex.fShouldRun and regex.fData.fUseRegex and regex.fData.fBranchNames == ["x.*"]
    everything = ParseArgs(["root-readspeed", "--files", "a.root", "--all-branches"])
    assert everything.fAllBranches and everything.fData.fBranchNames == [".*"]
    hint = ParseArgs(["root-readspeed", "--files", "a.root", "--branches", "x",
                      "--tasks-per-worker", "7"])  # fmt: skip
    assert hint.fShouldRun
    from xrdroot.pyroot.trees.processors import TTreeProcessorMT

    assert TTreeProcessorMT.GetTasksPerWorkerHint() == 7
    TTreeProcessorMT.SetTasksPerWorkerHint(10)


def test_help_and_no_arguments_at_all_print_the_usage_and_do_not_run(capsys):
    for words in (["root-readspeed"], ["root-readspeed", "-h"], ["root-readspeed", "--help"]):
        args = ParseArgs(words)
        assert not args.fShouldRun
        assert "Usage:" in capsys.readouterr().out
    long_help = ParseArgs(["root-readspeed", "--help"])
    assert not long_help.fShouldRun and "Specifying branches:" in capsys.readouterr().out


def test_arguments_that_make_no_sense_end_the_reading_of_them(capsys):
    unknown = ParseArgs(["root-readspeed", "--files", "a.root", "--fake-flag"])
    assert not unknown.fShouldRun
    assert "Unrecognized option '--fake-flag'" in capsys.readouterr().err
    stray = ParseArgs(["root-readspeed", "a.root"])
    assert not stray.fShouldRun
    assert "Unrecognized option 'a.root'" in capsys.readouterr().err
    both = ParseArgs(["root-readspeed", "--branches", "x", "--all-branches"])
    assert not both.fShouldRun
    assert "are mutually exclusive" in capsys.readouterr().err


def test_a_run_is_printed_with_its_throughputs_and_what_it_was_bound_by(capsys):
    PrintThroughput(Result(0.5, 1.0, 0.1, 0.2, 8_000_000, 1_000_000, 2))
    said = capsys.readouterr().out
    assert "Real time to setup MT run:\t0.1 s" in said
    assert "MB/s/thread for 2 threads" in said
    assert "Reading data is likely CPU bound (decompression)." in said  # 1.0/2/0.5 == 1.0
    PrintThroughput(Result(10.0, 1.0, 0.0, 0.0, 8_000_000, 1_000_000, 0))
    assert "Reading data is likely I/O bound." in capsys.readouterr().out  # 0.1
    PrintThroughput(Result(1.0, 1.0, 0.0, 0.0, 8_000_000, 1_000_000, 2))
    assert "Reading data is likely balanced" in capsys.readouterr().out  # 0.5


def test_a_stopwatch_adds_up_the_real_and_cpu_time_of_several_starts():
    clock = speed._Clock()
    with clock:
        sum(range(1000))
    spent = clock.real
    clock.start()
    clock.stop()
    assert clock.real >= spent and clock.cpu >= 0.0


def test_the_types_the_program_answers_are_printed_as_roots_are():
    as_regex = repr(Data(["t"], ["f"], ["x"], True))
    assert as_regex == "<Data ['t'] of ['f'] branches ['x'] as regexes>"
    assert repr(EntryRange()) == "<EntryRange -1 to -1>"
    assert EntryRange(0, 1) != "an entry range" and EntryRange(0, 1) == EntryRange(0, 1)
    assert repr(Args()) == "<Args <Data [] of [] branches []> 0 threads, running: False>"
    assert repr(Result()) == "<Result 0 bytes uncompressed, 0 compressed, 0 threads>"
    assert GetClusters.__module__ == "xrdroot.pyroot.trees.readspeed"
