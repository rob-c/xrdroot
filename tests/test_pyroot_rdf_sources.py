"""``RDF.FromCSV``, ``FromSqlite`` and ``MakeLazyDataFrame``, and a macro's lambdas in a frame."""

from __future__ import annotations

import array
import re
import sqlite3
import urllib.request
import weakref
from contextlib import closing
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import websupport
import xrdroot.pyroot as ROOT
from pyrootsupport import expect
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycint.execute import run_source

#: A small ROOT file of the tests' own.
DATA = Path(__file__).parent / "data"


def test_a_csv_file_is_a_frame_by_roots_arguments(tmp_path: Any, capsys: Any) -> None:
    (tmp_path / "a.csv").write_text("x,y,n\n1,2.5,\n2,3.5,4\n")
    (tmp_path / "b.dat").write_text("1 a\n2 b\n")
    default = ROOT.RDF.FromCSV(str(tmp_path / "a.csv"))
    spaced = ROOT.RDF.MakeCsvDataFrame(str(tmp_path / "b.dat"), False, ord(" "), -1,
                                       [("Col0", ord("D"))])  # fmt: skip
    options = ROOT.RDF.RCsvDS.ROptions()
    options.fColumnTypes = {"x": "D"}
    chosen = ROOT.RDF.FromCSV(str(tmp_path / "a.csv"), options)
    expect((default.Sum("y").GetValue(), 6.0), (list(default.GetColumnNames()), ["n", "x", "y"]),
           (spaced.GetColumnType("Col0"), "double"),
           (list(spaced.Take("Col1").GetValue()), ["a", "b"]),
           (chosen.GetColumnType("x"), "double"))  # fmt: skip
    assert "Warning in <RCsvDS>: Column \"n\" of type Long64_t" in capsys.readouterr().err


def test_an_sqlite_query_and_taken_results_are_frames(tmp_path: Any) -> None:
    path = str(tmp_path / "t.sqlite")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE t (a INTEGER, s TEXT)")
        db.executemany("INSERT INTO t VALUES (?, ?)", [(1, "p"), (2, "q"), (3, "r")])
    frame = ROOT.RDF.FromSqlite(path, "SELECT * FROM t")
    also = ROOT.RDF.MakeSqliteDataFrame(path, "SELECT a FROM t WHERE a > 1")
    taken = frame.Take["Long64_t"]("a")
    lazy = ROOT.RDF.MakeLazyDataFrame(("a", taken), ("s", frame.Take("s")), ("d", [0.5, 1.5, 2.5]))
    expect((frame.Count().GetValue(), 3), (also.Sum("a").GetValue(), 5.0),
           (lazy.Sum("d").GetValue(), 4.5), (lazy.GetColumnType("a"), "Long64_t"),
           (lazy.GetColumnType("s"), "std::string"), (lazy.GetColumnType("d"), "double"))


def test_a_reduce_of_a_collection_column_folds_the_vectors_root_gives(tmp_path: Any) -> None:
    """``Reduce(f, column)`` of a collection gives ``f`` the row as the ``std::vector`` its
    column declares, from that type's own ``T()``, which ROOT's does and a translated
    lambda's ``a.insert(a.end(), b.begin(), b.end())`` asks for."""
    path = str(tmp_path / "b.sqlite")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE t (b BLOB)")
        db.executemany("INSERT INTO t VALUES (?)", [(b"1",), (b"2",)])
    frame = ROOT.RDF.FromSqlite(path, "SELECT * FROM t")

    def join(a: Any, b: Any) -> Any:
        assert isinstance(a, ROOT.std.vector["unsigned char"]), type(a)
        assert isinstance(b, ROOT.std.vector["unsigned char"]), type(b)
        a.insert(a.end(), b.begin(), b.end())
        return a

    total = frame.Reduce(join, "b").GetValue()
    expect((total.size(), 2), (list(total), ["1", "2"]))  # an unsigned char is a letter


def test_a_macros_lambdas_are_called_once_per_entry(tmp_path: Any, capsys: Any) -> None:
    (tmp_path / "m.csv").write_text("m,k\n3.0,1\n3.1,2\n5.0,3\n")
    macro = f"""
    using namespace ROOT::RDF;
    void m() {{
       auto df = FromCSV("{tmp_path / 'm.csv'}");
       double low = 2.95, high = 3.25;
       auto cut = [low, high](double m) {{ return m < high && m > low; }};
       auto twice = [](Long64_t k) {{ return 2 * k; }};
       auto both = df.Filter(cut, {{"m"}}).Define("k2", twice, {{"k"}});
       both.Foreach([](Long64_t k2) {{ printf("%lld\\n", k2); }}, {{"k2"}});
       auto h = both.Histo1D<double>({{"h", "", 10, 0, 10}}, "k2");
       printf("%g\\n", h->GetEntries());
    }}
    """
    run_source(macro, "m.C")
    assert capsys.readouterr().out == "2\n4\n2\n"


def test_a_jagged_column_reaches_a_macros_lambda_as_an_rvec() -> None:
    from xrdroot.pyroot.rdf.entrywise import entrywise
    from xrdroot.tree import Jagged

    def sizes(v: Any) -> int:
        return int(v.size())

    sizes.__module__ = "__cint__"
    batch = entrywise(sizes)(Jagged(np.array([1.0, 2.0, 3.0]), np.array([0, 2, 3])))
    assert batch.tolist() == [2, 1]
    assert entrywise(len)(["ab", "c"]).tolist() == [2, 1]


def test_a_root_file_named_by_a_url_is_read_over_http(monkeypatch: Any) -> None:
    monkeypatch.setattr(urllib.request, "getproxies", dict)  # 127.0.0.1 alone, no proxy between
    with websupport.serving(DATA) as served:
        f = ROOT.TFile.Open(served.url("simple.root"))
        assert isinstance(f, ROOT.TWebFile)
        assert f.GetListOfKeys().GetSize() > 0
        f.Close()


def test_a_macros_lambdas_of_no_columns_of_slots_and_of_collections(tmp_path: Any,
                                                                    capsys: Any) -> None:
    (tmp_path / "s.csv").write_text("s,n\na,1\nb,2\n")
    macro = f"""
    void s() {{
       auto df = ROOT::RDF::FromCSV("{tmp_path / 's.csv'}");
       auto d = df.Define("one", [] {{ return 1.0; }})
                  .Define("v", [](Long64_t n) {{ return ROOT::RVecD(n, 0.5); }}, {{"n"}});
       d.ForeachSlot([](unsigned int slot, Long64_t n) {{ printf("%lld\\n", n + slot); }}, {{"n"}});
       d.Foreach([](const std::string &s, ROOT::RVecD v) {{
                    printf("%s %d\\n", s.c_str(), (int)v.size()); }},
                 {{"s", "v"}});
       printf("%g\\n", *d.Sum("one"));
    }}
    """
    run_source(macro, "s.C")
    assert capsys.readouterr().out == "1\n2\na 1\nb 2\n2\n"


def test_the_rest_of_roots_csv_options_are_keywords_of_from_csv(tmp_path: Any) -> None:
    """``leftTrim``, ``rightTrim``, ``skipFirstNLines``, ``skipLastNLines``, ``comment`` and
    ``columnNames``: the rest of ``RCsvDS::ROptions``, as the Python tests of ROOT pass them.

    A record with fewer fields than the file has columns is ROOT's: the columns past
    its last field stay empty, which is a "nan" for each.
    """
    (tmp_path / "p.csv").write_text(
        "!other data\n# comment 1\n First Name Last Name\n# comment 2\n\n"
        " Harry Smith\t# comment 3\n! footer 1\n! footer 2\n")
    names = ["FirstName", "LastName", "", ""]
    frame = ROOT.RDF.FromCSV(str(tmp_path / "p.csv"), delimiter=" ", leftTrim=True,
                             rightTrim=True, skipFirstNLines=1, skipLastNLines=2,
                             comment="#", columnNames=names)  # fmt: skip
    assert (frame.Count().GetValue(), list(frame.Take["string"]("FirstName").GetValue())) == (
        1, ["Harry"])  # fmt: skip
    with pytest.raises(TypeError, match="takes readHeaders, delimiter, linesChunkSize, colTypes"):
        ROOT.RDF.FromCSV(str(tmp_path / "p.csv"), nothing=1)
    (tmp_path / "wide.csv").write_text("a,b\n1,2,3\n")
    with pytest.raises(ValueError, match="has 3 fields where the file has 2 columns"):
        ROOT.RDF.FromCSV(str(tmp_path / "wide.csv"))


def test_a_frame_is_built_from_a_pandas_data_frame() -> None:
    """``RDF.FromPandas``: one DataFrame in, one column per column of its own."""
    pandas = pytest.importorskip("pandas")
    frame = ROOT.RDF.FromPandas(pandas.DataFrame({"x": [1.0, 2.0, 3.0], "y": [4, 5, 6]}))
    expect((frame.Count().GetValue(), 3), (frame.Sum("y").GetValue(), 15.0),
           (list(frame.GetColumnNames()), ["x", "y"]))  # fmt: skip


def test_a_progress_bar_ends_a_frames_run_with_a_full_bar_on_cout() -> None:
    """``Experimental::AddProgressBar``: ROOT draws its bar on ``std::cout`` as the loop goes,
    so a run nobody watches prints the line it ends with, in the shape of the lines the bar
    itself prints - bar, elapsed time, entries, rate - which a macro capturing ``std::cout``
    reads, and one line only, as one bar is one run's."""
    std = ROOT.std
    frame = ROOT.RDF.FromNumpy({"x": np.array([1.0, 2.0])})
    assert ROOT.RDF.Experimental.AddProgressBar(frame) is None
    taken = std.ostringstream()
    before = std.cout.rdbuf(taken.rdbuf())
    assert frame.Count().GetValue() == 2 and frame.Sum("x").GetValue() == 3.0
    std.cout.rdbuf(before)
    assert re.fullmatch(
        r"\|={12}\|   \[Elapsed: [0-9]+:[0-9]{2}m  files: 1 / 1  events: 2 / 2  "
        r"[0-9]+\.[0-9]{2}e[+-][0-9]{2} evt/s  remaining ca\.: 0:00m\]\n",
        taken.str(),
    )


def test_a_long_runs_bar_says_its_hours_and_a_result_without_a_bar_says_nothing() -> None:
    """``prettyPrint`` puts a run's hours before its minutes when it has any, as
    ``RDFHelpers.cxx`` does, and a result whose frame was never asked for a bar
    prints nothing of one."""
    from types import SimpleNamespace

    from xrdroot.pyroot.rdf.frame import _draw_progress, _pretty

    class Frame:
        """A frame's graph, weakly held as the bar's table holds one."""

    expect((_pretty(0), "0:00m"), (_pretty(65), "1:05m"), (_pretty(3725), "1:02:05h"))
    _draw_progress(SimpleNamespace())  # no graph: nothing printed
    _draw_progress(SimpleNamespace(_graph=Frame()))  # no bar asked for: nothing printed


def test_threads_per_th3_is_a_setting_about_how_the_filling_is_split() -> None:
    """``Experimental::ThreadsPerTH3``: ROOT's number of partial ``TH3``s changes how the
    filling is split, not what is filled, which is the one histogram xrdroot fills."""
    assert ROOT.RDF.Experimental.ThreadsPerTH3(8) is None
    frame = ROOT.RDF.FromNumpy({"x": np.array([0.5, 0.5]), "y": np.array([0.5, 0.5])})
    cube = frame.Histo3D(("h", "h", 2, 0, 1, 2, 0, 1, 2, 0, 1), "x", "y", "x").GetValue()
    assert cube.GetEntries() == 2


def test_save_graph_writes_dot_text_and_a_file_when_named(tmp_path: Any) -> None:
    """``RDF.SaveGraph``: the computation as DOT, and the same text on disk."""
    frame = ROOT.RDF.FromNumpy({"x": np.array([1.0, 2.0])}).Filter("x > 0", "positive")
    text = ROOT.RDF.SaveGraph(frame)
    assert text.startswith("digraph {") and '"positive"' in text
    target = tmp_path / "graph.dot"
    written = ROOT.RDF.SaveGraph(frame, str(target))
    assert written == text and target.read_text() == text


def test_several_named_pandas_frames_are_refused_in_a_sentence() -> None:
    """``FromPandas`` of a dict of samples is not supported: say so, and name the way round it."""
    pandas = pytest.importorskip("pandas")
    frames = {"one": pandas.DataFrame({"x": [1.0]}), "two": pandas.DataFrame({"x": [2.0]})}
    with pytest.raises(UnsupportedFeatureError, match="FromPandas of several named"):
        ROOT.RDF.FromPandas(frames)


def test_a_tree_is_read_from_a_tfile_given_as_the_source(tmp_path):
    """``RDataFrame(treename, TFile*)``: ROOT reads the file the object names."""
    path = tmp_path / "from_tfile.root"
    ROOT.RDataFrame(10).Define("x", "rdfentry_").Snapshot("t", str(path), ["x"])
    as_file = ROOT.TFile(str(path))
    assert ROOT.RDataFrame("t", as_file).Count().GetValue() == 10


def test_a_frame_of_a_file_that_is_not_there_is_refused_in_roots_words(tmp_path, capsys):
    """ROOT opens a file a frame names when the frame is made, and says `file <path> does not
    exist` before it throws; a chain's member is found missing when the loop reads it."""
    missing = str(tmp_path / "nothere.root")
    with pytest.raises(RuntimeError, match=r"the file .*nothere\.root does not exist"):
        ROOT.RDataFrame("t", missing)
    assert f"file {missing} does not exist" in capsys.readouterr().err
    good = tmp_path / "here.root"
    ROOT.RDataFrame(2).Define("x", "1.").Snapshot("t", str(good), ["x"])
    chained = ROOT.RDataFrame("t", [str(good), str(tmp_path / "gone.root")])
    with pytest.raises(RuntimeError, match="TTreeReader status code is: 5"):
        chained.Count().GetValue()
    said = capsys.readouterr()
    assert "There was an issue opening the last file associated to the TChain" in said.err


def test_a_failed_loop_does_not_keep_a_chain_s_file_open(tmp_path):
    """The loop's error must not leave a traceback cycle around the frame's chain."""
    good = tmp_path / "here.root"
    ROOT.RDataFrame(2).Define("x", "1.").Snapshot("t", str(good), ["x"])
    chained = ROOT.RDataFrame("t", [str(good), str(tmp_path / "gone.root")])
    source = weakref.ref(chained._inner._graph.source)
    with pytest.raises(RuntimeError, match="TTreeReader status code is: 5"):
        chained.Count().GetValue()
    del chained
    assert source() is None


def test_a_files_query_is_read_as_root_reads_one(tmp_path):
    """ROOT's ``ExpandGlob`` splits a name at its ``.root`` and hands the expanded path and the
    ``?``-options to ``TFile::Open``, so ``regress?on_file.root?myq=xyz`` names one file - the
    pattern before the query - and not a file with a ``?`` in its name."""
    written = tmp_path / "regress_on_file.root"
    ROOT.RDataFrame(10).Define("x", "1.").Snapshot("t", str(written), ["x"])
    asked = str(tmp_path / "regress?on_file.root?myq=xyz")
    assert ROOT.RDataFrame("t", asked).Count().GetValue() == 10
    no_extension = tmp_path / "noext"
    ROOT.RDataFrame(4).Define("x", "1.").Snapshot("t", str(no_extension), ["x"])
    assert ROOT.RDataFrame("t", f"{no_extension}?myq=xyz").Count().GetValue() == 4


def test_a_glob_that_matches_nothing_is_the_invalid_argument_root_throws(tmp_path):
    """ROOT's loop manager refuses a pattern before it opens anything at all, in the
    ``std::invalid_argument`` its ``RLoopManager`` makes - and an empty list of files as the
    same kind of throw."""
    asked = str(tmp_path / "nothere_[0-9].root")
    with pytest.raises(ValueError, match=re.escape(f"The glob expression '{asked}' did not")):
        ROOT.RDataFrame("t", asked)
    with pytest.raises(ValueError, match=re.escape("RDataFrame: empty list of input files.")):
        ROOT.RDataFrame("t", [])


def test_a_column_of_an_alias_is_of_the_type_of_the_column_it_names(tmp_path):
    """``GetColumnType`` of an alias answers the type of the column the alias points at,
    whether a branch of a tree or what a ``Define`` gives."""
    path = tmp_path / "aliased.root"
    ROOT.RDataFrame(2).Define("x", "rdfentry_").Snapshot("t", str(path), ["x"])
    assert ROOT.RDataFrame("t", str(path)).Alias("y", "x").GetColumnType("y") == "ULong64_t"
    assert ROOT.RDataFrame(1).Define("x", "1").Alias("y", "x").GetColumnType("y") == "int"


class _Arrays(ROOT.RDF.RDataSource):
    """``RArraysDS``: a program's own data source, as ROOT's ``datasource_more`` test writes
    one - a ``std::vector<int>`` column and the ``R_rdf_sizeof_var`` its frame knows as
    ``#var`` - offering one range once, and one reader per column."""

    def __init__(self) -> None:
        super().__init__()
        self._var = ROOT.std.vector["int"]([42])
        self._size = 1
        self._offered = False

    def GetColumnNames(self) -> Any:
        return ROOT.std.vector["string"](["R_rdf_sizeof_var", "var"])

    def HasColumn(self, name: Any) -> bool:
        return str(name) in ("var", "R_rdf_sizeof_var")

    def GetTypeName(self, name: Any) -> str:
        return "std::size_t" if str(name).startswith("R_rdf_sizeof_") else "std::vector<int>"

    def GetEntryRanges(self) -> Any:
        ranges = ROOT.std.vector["std::pair<unsigned long long,unsigned long long>"]
        if self._offered:
            return ranges([])
        self._offered = True
        return ranges([(0, 1)])

    def SetEntry(self, slot: Any, entry: Any) -> bool:
        return True

    def Initialize(self) -> None:
        self._offered = False

    def GetLabel(self) -> str:
        return "ArraysDS"

    def GetColumnReaders(self, slot: Any, name: Any, kind: Any) -> Any:
        value = self._size if str(name).startswith("R_rdf_sizeof_") else self._var

        class _Reader(ROOT.Detail.RDF.RColumnReaderBase):
            def GetImpl(self, entry: Any) -> Any:
                return value

        return _Reader()


def test_a_frame_is_driven_over_a_programs_own_data_source() -> None:
    """``RDataFrame(source)`` for a C++ class of a macro's own: ROOT's loop protocol - the
    ranges the source offers, ``SetEntry`` per entry and the reader's value - gives the columns
    a frame reads, and ``#var`` is the size column ROOT hides from ``GetColumnNames``."""
    source = _Arrays()
    frame = ROOT.RDataFrame(source)
    expect((frame.GetColumnNames(), ["var"]),
           (frame.GetColumnType("var"), "std::vector<int>"),
           (frame.GetColumnType("#var"), "std::size_t"),
           (frame.Count().GetValue(), 1),
           (list(frame.Take["std::size_t"]("#var").GetValue()), [1]),
           (frame.Take["std::vector<int>"]("var").GetValue()[0][0], 42))


def test_a_program_sources_size_column_is_written_through_an_alias_only() -> None:
    """ROOT writes a collection and never the count it derives: ``#var`` is no column of a
    ``Snapshot`` or a ``Cache``, which refuse it in ROOT's words, and an ``Alias`` of it is."""
    frame = ROOT.RDataFrame(_Arrays())
    for asked in (lambda: frame.Cache["std::size_t"](["#var"]),
                  lambda: frame.Snapshot("t", "/tmp/x3_no_write.root", ["#var"])):
        with pytest.raises(RuntimeError, match=r"Column name\(s\) \{#var\} will be ignored"):
            asked()


def test_a_size_column_is_named_by_its_shorthand_wherever_a_column_is_named() -> None:
    """``#var`` is ROOT's shorthand for ``R_rdf_sizeof_var`` - an action's column, an
    ``Alias``'s, a ``Define``'s column list, and a name inside a jitted expression - while a
    ``#`` that begins no size column (``#ifdef``) stays the preprocessor directive it is."""
    frame = ROOT.RDataFrame(1).Define("R_rdf_sizeof_x", lambda: 42)
    expect((frame.Max["int"]("#x").GetValue(), 42),
           (frame.Max("#x").GetValue(), 42.0),
           (frame.Define("y", lambda xs: xs, ["#x"]).Sum("y").GetValue(), 42),
           (frame.Filter("2 + pow(#x, 2) > 0").Count().GetValue(), 1),
           (frame.Alias("szx", "#x").Max["int"]("szx").GetValue(), 42))
    # a shorthand with no size column behind it is left as it was, so the name that is
    # refused is the one the macro wrote
    with pytest.raises(RuntimeError, match=r'Unknown column: "#nothing"'):
        frame.Alias("nothing_here", "#nothing")


def test_an_rntuple_is_a_data_source_a_frame_and_a_chain_are_made_of(tmp_path: Any) -> None:
    """``ROOT.RDF.RNTupleDS(name, files)``: ROOT's own data source over an RNTuple, which
    ``ROOT.RDataFrame(ds)`` reads and which answers how many files it is a chain of.

    ``datasource_ntuple.cxx`` makes its frames this way - ``ColTypeNames``, ``NFiles`` and
    ``Chain`` - and a data source is not a function of the frame, so it is exported beside
    ``RCsvDS`` and ``RTrivialDS`` rather than with ``FromRNTuple``.
    """
    path = str(tmp_path / "ds.root")
    model = ROOT.RNTupleModel.Create()
    pt = model.MakeField["float"]("pt")
    with ROOT.RNTupleWriter.Recreate(model, "nt", path) as writer:
        pt[0] = 1.5
        writer.Fill()
        pt[0] = 2.5
        writer.Fill()
    source = ROOT.RDF.RNTupleDS("nt", [path])
    expect((source.GetLabel(), "RNTupleDS"), (list(source.GetColumnNames()), ["pt"]),
           (source.GetNFiles(), 1),
           (ROOT.RDataFrame(source).Sum["float"]("pt").GetValue(), 4.0))  # fmt: skip


def test_a_name_a_file_holds_as_something_else_is_not_a_dataset(tmp_path: Any) -> None:
    """ROOT's ``CreateLMFromFile`` looks for a ``TTree`` and then an ``RNTuple`` of the name in
    the frame's first file, and refuses the rest in the ``std::invalid_argument`` its loop
    manager makes: a name the file holds as something else - a ``TNamed`` here - is an
    unsupported data format, and one it does not hold at all is a dataset it cannot find."""
    path = tmp_path / "datasets.root"
    ROOT.RDataFrame(10).Define("x", "rdfentry_").Snapshot("events", str(path), ["x"])
    written = ROOT.TFile(str(path), "update")
    ROOT.TNamed("tnamed", "tnamed").Write()
    written.Close()
    with pytest.raises(ValueError, match=re.escape(
            'RDataFrame: cannot find dataset "nonExisting" in file')):  # fmt: skip
        ROOT.RDataFrame("nonExisting", str(path))
    with pytest.raises(ValueError, match=re.escape(
            'RDataFrame: unsupported data format for dataset "tnamed" in file')):  # fmt: skip
        ROOT.RDataFrame("tnamed", str(path))
    assert ROOT.RDataFrame("events", str(path)).Count().GetValue() == 10


def test_a_frame_takes_its_files_from_any_iterable_as_roots_does(tmp_path):
    """``RDataFrame``'s files are any range of names in C++ - a generator or a tuple as
    much as a list, as df104 and df103 hand them over."""
    one, two = tmp_path / "one.root", tmp_path / "two.root"
    for path in (one, two):
        ROOT.RDataFrame(10).Define("x", "1.").Snapshot("t", str(path), ["x"])
    assert ROOT.RDataFrame("t", (str(p) for p in (one, two))).Count().GetValue() == 20
    assert ROOT.RDataFrame("t", (str(one), str(two))).Count().GetValue() == 20


def test_a_tree_description_names_its_friends_and_no_file(tmp_path: Any, monkeypatch: Any) -> None:
    """ROOT's ``RTTreeDS::DescribeDataset`` says ``(in-memory)`` for a tree in no file and
    lists a tree's friends by name, alias and files, as ``GetFriendInfo`` gives them."""
    monkeypatch.chdir(tmp_path)
    assert ROOT.RDataFrame(ROOT.TTree("someName", "someTitle")).Describe().AsString(True) == (
        "Dataframe from TTree someName (in-memory)"
    )
    for number in (1, 2, 3):
        folder = ROOT.TFile(f"testDescribeDataset{number}.root", "recreate")
        ROOT.TTree("myTree", "foo").Write()
        folder.Close()
    first = ROOT.TFile("testDescribeDataset1.root")
    tree = first.Get("myTree")
    second = ROOT.TFile("testDescribeDataset2.root")
    third = ROOT.TFile("testDescribeDataset3.root")
    chain = ROOT.TChain("myTree")
    chain.AddFile("testDescribeDataset2.root")
    chain.AddFile("testDescribeDataset3.root")
    tree.AddFriend(second.Get("myTree"))
    tree.AddFriend(third.Get("myTree"), "myAlias")
    tree.AddFriend(chain, "myAlias2")
    assert ROOT.RDataFrame(tree).Describe().AsString(True) == (
        "Dataframe from TTree myTree in file testDescribeDataset1.root\n"
        "with friends\n"
        "  myTree testDescribeDataset2.root\n"
        "  myTree (myAlias) testDescribeDataset3.root\n"
        "  myTree (myAlias2)\n"
        "    myTree testDescribeDataset2.root\n"
        "    myTree testDescribeDataset3.root"
    )


def test_a_describe_prints_to_the_cout_a_macro_captures() -> None:
    """``RDFDescription::Print`` writes to ``std::cout`` as ROOT's ``operator<<`` does, not to
    Python's ``sys.stdout`` - so a macro redirecting ``std::cout.rdbuf`` reads the text."""
    std = ROOT.std
    frame = ROOT.RDataFrame(1)
    taken = std.ostringstream()
    before = std.cout.rdbuf(taken.rdbuf())
    try:
        frame.Describe().Print(shortFormat=True)
    finally:
        std.cout.rdbuf(before)
    assert taken.str() == "Empty dataframe filling 1 row"


def test_a_chain_description_names_each_file_and_a_single_file_chain_fits_one_line(
    tmp_path: Any, monkeypatch: Any
) -> None:
    """A chain's files are one per line, or on one line when there is only one; a single-file
    chain friend likewise is one line, with its alias where it has one."""
    monkeypatch.chdir(tmp_path)
    for number in (1, 2, 3):
        folder = ROOT.TFile(f"testDescribeDataset{number}.root", "recreate")
        ROOT.TTree("myTree", "foo").Write()
        folder.Close()
    one = ROOT.TChain("myTree")
    one.AddFile("testDescribeDataset1.root")
    assert ROOT.RDataFrame(one).Describe().AsString(True) == (
        "Dataframe from TChain myTree in file testDescribeDataset1.root"
    )
    two = ROOT.TChain("myTree")
    two.AddFile("testDescribeDataset2.root")
    two.AddFile("testDescribeDataset3.root")
    assert ROOT.RDataFrame(two).Describe().AsString(True) == (
        "Dataframe from TChain myTree in files\n"
        "  testDescribeDataset2.root\n"
        "  testDescribeDataset3.root"
    )
    first = ROOT.TFile("testDescribeDataset1.root")
    tree = first.Get("myTree")
    tree.AddFriend(one, "single")
    assert ROOT.RDataFrame(tree).Describe().AsString(True) == (
        "Dataframe from TTree myTree in file testDescribeDataset1.root\n"
        "with friend\n"
        "  myTree (single) testDescribeDataset1.root"
    )


def test_an_in_memory_friend_leaves_its_description_line_empty() -> None:
    """A friend in no file has no path to add, and ROOT's text ends the line there."""
    main = ROOT.TTree("memMain", "x")
    main.AddFriend(ROOT.TTree("memFriend", "x"), "memAlias")
    assert ROOT.RDataFrame(main).Describe().AsString(True) == (
        "Dataframe from TTree memMain (in-memory)\n"
        "with friend\n"
        "  memFriend (memAlias)\n"
    )


def test_an_indexed_friend_keeps_the_trees_description_and_a_patchworks_its_own(
    tmp_path: Any,
) -> None:
    """A friend indexed by ``BuildIndex`` is read as a ``_FriendSource``; a tree main gets
    ROOT's tree text with its friends, while a patchwork of different tree names keeps the
    source's own description."""
    main = ROOT.TChain("events")
    folder = ROOT.TFile(str(tmp_path / "m.root"), "recreate")
    events = ROOT.TTree("events", "events")
    index = array.array("i", [0])
    events.Branch("idx", index, "idx/I")
    for value in (1, 2, 3):
        index[0] = value
        events.Fill()
    events.Write()
    folder.Close()
    main.Add(str(tmp_path / "m.root") + "?#events")
    aux = ROOT.TChain("aux")
    folder = ROOT.TFile(str(tmp_path / "x.root"), "recreate")
    aux_tree = ROOT.TTree("aux", "aux")
    aux_index = array.array("i", [0])
    aux_tree.Branch("idx", aux_index, "idx/I")
    for value in (1, 3):
        aux_index[0] = value
        aux_tree.Fill()
    aux_tree.Write()
    folder.Close()
    aux.Add(str(tmp_path / "x.root") + "?#aux")
    aux.BuildIndex("idx")
    main.AddFriend(aux)
    assert ROOT.RDataFrame(main).Describe().AsString(True) == (
        f"Dataframe from TChain events in file {tmp_path / 'm.root'}\n"
        "with friend\n"
        f"  aux {tmp_path / 'x.root'}"
    )
    patched = ROOT.TChain()
    for name, tree in (("a", "t1"), ("b", "t2")):
        folder = ROOT.TFile(str(tmp_path / f"{name}.root"), "recreate")
        part = ROOT.TTree(tree, tree)
        cell = array.array("i", [1])
        part.Branch("idx", cell, "idx/I")
        part.Fill()
        part.Write()
        folder.Close()
        patched.Add(str(tmp_path / f"{name}.root") + f"?#{tree}")
    patched.AddFriend(aux)
    assert ROOT.RDataFrame(patched).Describe().AsString(True) == (
        f"Dataframe from TChain of {tmp_path / 'a.root'}?#t1, {tmp_path / 'b.root'}?#t2, "
        "with friends aux"
    )
