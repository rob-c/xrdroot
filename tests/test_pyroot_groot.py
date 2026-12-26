"""``gROOT`` and ``gDirectory``: the lists ROOT keeps, memory, and C++ handed to the translator."""

from __future__ import annotations

import sys
import types

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycxx.runtime import objects as cxx_objects
from xrdroot.pyroot.core import directories, troot


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def test_groot_is_the_top_directory_pyroot():
    expect(
        (ROOT.gROOT.GetName(), "PyROOT"),
        (ROOT.gROOT.GetTitle(), "The ROOT of EVERYTHING"),
        (ROOT.gROOT.GetPath(), "PyROOT:/"),
        (ROOT.gDirectory.GetPath(), "PyROOT:/"),
        (ROOT.gDirectory, ROOT.gROOT),
        (ROOT.gDirectory, ROOT.gDirectory),
        (hash(ROOT.gDirectory), id(ROOT.gDirectory)),
        (repr(ROOT.gDirectory), repr(ROOT.gROOT)),
        (bool(ROOT.gROOT._xrd is __import__("xrdroot").gROOT), True),
    )


def test_groot_says_it_is_in_batch_mode_unless_told_otherwise():
    assert ROOT.gROOT.IsBatch()
    ROOT.gROOT.SetBatch(False)
    try:
        assert not ROOT.gROOT.IsBatch()
    finally:  # every other test runs as `-b` does, so the session goes back to it
        ROOT.gROOT.SetBatch(True)
    ROOT.gROOT.SetWebDisplay("off")
    assert not ROOT.gROOT.IsWebDisplay()


def test_groot_names_the_release_it_follows():
    expect(
        (ROOT.gROOT.GetVersion(), "6.40.04"),
        (ROOT.gROOT.GetVersionInt(), 64004),
        (ROOT.gROOT.GetVersionCode(), (6 << 16) + (40 << 8) + 4),
        (ROOT.gROOT.GetGitCommit(), ""),
        (ROOT.gROOT.GetConfigFeatures(), "pyroot"),
        # A date a macro compares with a number, as `GetVersionDate() < 20030406` does.
        (ROOT.gROOT.GetVersionDate(), 20260827),
        (ROOT.gROOT.GetVersionTime(), 0),
        (ROOT.gDebug, 0),
    )


def test_the_tutorial_directory_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("ROOT_TUTORIAL_DIR", "/tut")
    expect(
        (ROOT.gROOT.GetTutorialDir(), "/tut"),
        (ROOT.gROOT.GetTutorialsDir(), "/tut"),
        (ROOT.TROOT.GetTutorialDir(), "/tut"),  # a static, which portfolio.C calls as one
        (ROOT.TROOT.GetTutorialsDir(), "/tut"),
        (ROOT.TROOT.GetDirLevel(), 0),
    )
    monkeypatch.delenv("ROOT_TUTORIAL_DIR")
    monkeypatch.setenv("ROOTSYS", "/opt/root")
    assert ROOT.gROOT.GetTutorialDir() == "/opt/root/tutorials"
    expect(
        (ROOT.gROOT.GetDataDir(), "/opt/root"),
        (ROOT.TROOT.GetDataDir(), "/opt/root"),  # what a macro calls: TROOT::GetDataDir()
    )
    monkeypatch.delenv("ROOTSYS")
    assert ROOT.gROOT.GetDataDir() == "."


def test_every_list_groot_keeps_is_a_tlist():
    for name in ("Files", "Canvases", "Functions", "Styles", "Specials", "Globals", "Browsers",
                 "Geometries", "Colors", "Types", "Cleanups", "ClosedObjects", "DataSets",
                 "MappedFiles", "Sockets", "Tasks"):  # fmt: skip
        assert isinstance(getattr(ROOT.gROOT, f"GetListOf{name}")(), ROOT.TList)


def test_find_object_looks_in_the_lists_then_the_current_directory():
    h = ROOT.TH1D("h", "", 1, 0, 1)
    f = ROOT.TF1("myfunc", "x", 0, 1)
    expect(
        (bool(ROOT.gROOT.FindObject("h") is h), True),
        (bool(ROOT.gROOT.FindObjectAny("myfunc") is f), True),
        (bool(ROOT.gROOT.FindObject(h) is h), True),
        (bool(ROOT.gROOT.FindObject("nothing") is None), True),
    )
    out = ROOT.TFile("f.root", "RECREATE")
    expect(
        (bool(ROOT.gROOT.FindObject("f.root") is out), True),
        (bool(ROOT.gROOT.FindObject("h") is None), True),
    )


def test_get_function_makes_a_standard_function_when_first_asked():
    gaus = ROOT.gROOT.GetFunction("gaus")
    expect(
        (gaus.GetNpar(), 3),
        (bool(ROOT.gROOT.GetFunction("gaus") is gaus), True),
        (bool(ROOT.gROOT.GetFunction("not_a_function") is None), True),
    )


def test_force_style_is_noted():
    ROOT.gROOT.ForceStyle()
    assert ROOT.gROOT.GetForceStyle()


def test_reset_forgets_memory_and_goes_back_to_it():
    ROOT.TH1D("h", "", 1, 0, 1)
    ROOT.TFile("f.root", "RECREATE")
    ROOT.gROOT.Reset()
    expect(
        (ROOT.gDirectory, ROOT.gROOT),
        (bool(ROOT.gROOT.FindObject("h") is None), True),
    )
    ROOT.gROOT.CloseFiles()
    ROOT.gROOT.EndOfProcessCleanups()
    assert ROOT.gROOT.GetListOfFiles().IsEmpty()


def test_the_small_session_questions_have_roots_answers():
    ROOT.gROOT.SetMacroPath("/m")
    expect(
        (ROOT.gROOT.GetMacroPath(), "/m"),
        (ROOT.gROOT.GetDirLevel(), 0),
        (bool(ROOT.gROOT.GetFile() is None), True),
        (bool(ROOT.gROOT.GetApplication() is None), True),
        (bool(not ROOT.gROOT.IsInterrupted()), True),
        (bool(ROOT.gROOT.GetSelectedPad() is None), True),
    )
    ROOT.gROOT.Time()
    ROOT.gROOT.RefreshBrowsers()
    ROOT.gROOT.SaveContext()  # ROOT's batch run writes nothing and prints nothing for it


def test_a_kit_without_the_translator_is_running_no_macro(monkeypatch):
    """``GetCurrentMacroName`` is cling's, so without cling nothing is running, as at the prompt."""
    monkeypatch.setitem(sys.modules, "xrdroot.pycint.execute", None)  # not installed
    assert ROOT.gInterpreter.GetCurrentMacroName() is None


def test_cpp_is_refused_by_name_without_the_translator(monkeypatch):
    troot.set_line_processor(None)  # one an earlier test's ProcessLine found and kept
    monkeypatch.setitem(sys.modules, "xrdroot.pycint.execute", None)  # not installed
    with pytest.raises(UnsupportedFeatureError, match=r"xrdroot\.pycint"):
        ROOT.gROOT.ProcessLine("int x = 1;")
    with pytest.raises(UnsupportedFeatureError, match=r"gInterpreter\.Declare"):
        ROOT.gInterpreter.Declare("int f();")


def test_cpp_goes_to_the_translator_when_it_is_installed(monkeypatch, tmp_path):
    seen = []
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ROOT.TROOT, "_macro_path", ".")
    (tmp_path / "m.C").write_text("void m() {}")  # a macro is looked for before it is run
    fake = types.ModuleType("xrdroot.pycint.execute")
    fake.process_line = lambda text: seen.append(text) or 7
    monkeypatch.setitem(sys.modules, "xrdroot.pycint.execute", fake)
    troot.set_line_processor(None)  # one an earlier test's ProcessLine found and kept
    try:
        expect(
            (ROOT.gROOT.ProcessLine("1+1"), 7),
            (ROOT.gROOT.ProcessLineSync("a"), 7),
            (ROOT.gROOT.ProcessLineFast("b"), 7),
            (ROOT.gROOT.Macro("m.C"), 7),
            (ROOT.gROOT.LoadMacro("m.C"), 0),
            (bool(ROOT.gInterpreter.Declare("int y;")), True),
            (ROOT.gInterpreter.ProcessLine("c"), 7),
            (ROOT.gInterpreter.Calc("d"), 7),
        )
    finally:
        troot.set_line_processor(None)
    expect(
        (seen, ["1+1", "a", "b", ".x m.C", ".L m.C", "int y;", "c", "d"]),
        (ROOT.gInterpreter.GenerateDictionary("x"), 1),
    )
    ROOT.gInterpreter.AddIncludePath("-I.")


def test_a_declaration_puts_what_it_declares_in_the_namespace(monkeypatch):
    def declared():
        return 42

    declared.__module__ = "__cint__"
    execute = types.ModuleType("xrdroot.pycint.execute")
    execute.run_source = lambda code, file, call: {"answer": declared, "_hidden": declared, "np": 1}
    execute.process_line = lambda text: 7
    monkeypatch.setitem(sys.modules, "xrdroot.pycint.execute", execute)
    monkeypatch.setattr(troot, "_PRELUDE", {})  # the translator's own names, learnt once
    troot.set_line_processor(None)  # one an earlier test's ProcessLine found and kept
    try:
        expect(
            (bool(ROOT.gInterpreter.Declare("int answer() { return 42; }")), True),
            (bool(ROOT.gInterpreter.Declare("int again() { return 42; }")), True),
            (ROOT.answer(), 42),
            (bool("_hidden" not in ROOT.__dict__), True),
            (ROOT.gROOT.ProcessLine("x"), 7),
        )
    finally:
        troot.set_line_processor(None)
        ROOT.__dict__.pop("answer", None)


def test_a_declared_name_is_bound_without_searching_the_namespace(monkeypatch):
    """``Declare`` publishes its name in the namespace's own dictionary, without autoloading it."""

    def declared():
        return 42

    def autoload(name):
        raise AssertionError(f"declaring searched the namespace for {name!r}")

    monkeypatch.setitem(troot._PROVIDED, "autoload", lambda: autoload)
    assert "declared_probe" not in ROOT.__dict__
    try:
        troot._name_declared("declared_probe", declared)
        assert ROOT.declared_probe is declared
    finally:
        ROOT.__dict__.pop("declared_probe", None)


def test_a_declared_name_hides_a_macro_variable_of_the_same_name(monkeypatch):
    """A declaration the namespace does not hold itself replaces a macro variable of its name."""
    from xrdroot.pycxx.variables import VARIABLES, Variable

    monkeypatch.setitem(VARIABLES, "declared_probe", Variable({"held": 7}, "held"))

    def declared():
        return 42

    try:
        troot._name_declared("declared_probe", declared)
        assert ROOT.declared_probe is declared
    finally:
        ROOT.__dict__.pop("declared_probe", None)


def test_load_text_declares_what_the_text_declares(monkeypatch):
    """ROOT's ``LoadText`` is the text of a file the interpreter now holds: what it
    declares is callable at once, which is what roottest's regression tests ask of it."""

    def takesref(*args):
        return bool(args[0])

    takesref.__module__ = "__cint__"
    execute = types.ModuleType("xrdroot.pycint.execute")
    execute.run_source = lambda code, file, call: {"takesref": takesref}
    execute.process_line = lambda text: 7
    monkeypatch.setitem(sys.modules, "xrdroot.pycint.execute", execute)
    monkeypatch.setattr(troot, "_PRELUDE", {})
    troot.set_line_processor(None)
    try:
        expect(
            (ROOT.gInterpreter.LoadText("bool takesref(const int& arg) { return arg; }"), None),
            (ROOT.takesref(0), False),
            (ROOT.takesref(1), True),
        )
    finally:
        troot.set_line_processor(None)
        ROOT.__dict__.pop("takesref", None)


def test_load_text_is_refused_by_its_own_name_without_the_translator(monkeypatch):
    troot.set_line_processor(None)  # one an earlier test's ProcessLine found and kept
    monkeypatch.setitem(sys.modules, "xrdroot.pycint.execute", None)  # not installed
    with pytest.raises(UnsupportedFeatureError, match=r"gInterpreter\.LoadText"):
        ROOT.gInterpreter.LoadText("int f();")


def test_load_text_is_read_as_one_line_by_a_translator_that_declares_nothing(monkeypatch):
    """A translator that only processes lines still reads the text, as ``ProcessLine`` would."""
    seen = []
    fake = types.ModuleType("xrdroot.pycint.execute")
    fake.process_line = lambda text: seen.append(text) or 7
    monkeypatch.setitem(sys.modules, "xrdroot.pycint.execute", fake)
    troot.set_line_processor(None)
    try:
        expect(
            (ROOT.gInterpreter.LoadText("int x = 1;"), None),
            (seen, ["int x = 1;"]),
        )
    finally:
        troot.set_line_processor(None)


def test_the_translator_is_not_looked_for_without_it(monkeypatch):
    monkeypatch.setitem(sys.modules, "xrdroot.pycint.execute", None)  # not installed
    assert troot._translator("run_source") is None


def test_a_translator_that_fails_to_load_is_not_taken_for_a_missing_one(monkeypatch):
    def broken():
        raise ModuleNotFoundError("No module named 'needed'", name="needed")

    monkeypatch.setitem(troot._PROVIDED, "run_source", broken)
    with pytest.raises(ModuleNotFoundError, match="needed"):
        troot._translator("run_source")


def test_a_translator_module_without_process_line_is_still_refused(monkeypatch):
    monkeypatch.setitem(sys.modules, "xrdroot.pycint.execute", types.ModuleType("execute"))
    with pytest.raises(UnsupportedFeatureError):
        ROOT.gROOT.ProcessLine("1")


def test_memory_directories_nest_and_are_walked(capsys):
    top = ROOT.gROOT.mkdir("a/b", "the b")
    expect(
        (top.GetName(), "b"),
        (top.GetPath(), "PyROOT:/a/b"),
        (bool(ROOT.gROOT.mkdir("a") is None), True),
        (ROOT.gROOT.mkdir("a", "", True).GetName(), "a"),
        (bool(ROOT.gROOT.GetDirectory("a/b") is top), True),
        (bool(ROOT.gROOT.GetDirectory("a/../a/./b") is top), True),
        (bool(ROOT.gROOT.GetDirectory("zz") is None), True),
        (bool(ROOT.gROOT.GetDirectory("a/zz/q") is None), True),
        (bool(top.cd()), True),
        (ROOT.gDirectory.GetName(), "b"),
        (top.GetMother().GetName(), "a"),
    )
    ROOT.gDirectory.pwd()
    expect(
        (bool(ROOT.gROOT.cd("a")), True),
        (bool(not ROOT.gROOT.cd("zz")), True),
    )
    out = capsys.readouterr()
    expect(
        (out.out, "PyROOT:/a/b\n"),
        (bool("Unknown directory zz" in out.err), True),
        (top.GetMotherDir().GetName(), "a"),
        (bool(top.GetFile() is None), True),
        (bool(not top.IsWritable()), True),
    )


def test_a_directory_keeps_what_is_made_in_it_and_replaces_by_name(capsys):
    ROOT.gROOT.mkdir("d").cd()
    first = ROOT.TH1D("h", "", 1, 0, 1)
    second = ROOT.TH1D("h", "", 1, 0, 1)
    here = ROOT.gDirectory.__real__()
    expect(
        (bool(here.Get("h") is second), True),
        (bool(here.Get("h;1") is second), True),
        (bool(ROOT.gROOT.Get("d/h") is second), True),
        (bool(ROOT.gROOT.Get("zz/h") is None), True),
        (
            bool("Replacing existing TH1: h (Potential memory leak)." in capsys.readouterr().err),
            True,
        ),
        (bool(first.GetDirectory() is None), True),
        (bool(second.GetDirectory() is here), True),
    )
    here.Add(ROOT.TNamed("n", ""))
    expect(
        (ROOT.gROOT.FindObjectAny("n").GetName(), "n"),
        (here.GetObject("n").GetName(), "n"),
    )
    here.Delete("n")
    expect(
        (bool(here.FindObject("n") is None), True),
        (len(here.GetList()), 1),
    )
    here.ReadAll()
    here.SaveSelf()
    here.DeleteAll()
    expect(
        (bool(here.GetList().IsEmpty()), True),
        (bool(here.GetListOfKeys().IsEmpty()), True),
    )


def test_a_memory_directory_lists_its_objects_one_level_in(capsys):
    ROOT.TH1D("h1", "one", 1, 0, 1)
    ROOT.TH1D("x2", "two", 1, 0, 1)
    ROOT.gROOT.ls()
    ROOT.gDirectory.ls("-mh*")
    ROOT.gROOT.ls("noaddr")
    lines = capsys.readouterr().out.splitlines()
    expect(
        (bool(lines[0].startswith(" OBJ: TH1D\th1\tone : 0 at: 0x")), True),
        (bool(lines[1].startswith(" OBJ: TH1D\tx2")), True),
        (len(lines), 3),
        (bool(lines[2].startswith(" OBJ: TH1D\th1")), True),
    )


def test_writing_a_memory_directory_writes_nothing(capsys):
    ROOT.TH1D("h", "", 1, 0, 1)
    expect(
        (ROOT.gROOT.Write(), 0),
        (ROOT.gROOT.WriteObject(ROOT.TNamed("n", ""), "m"), 0),
        (bool("The object (m) has not been written" in capsys.readouterr().err), True),
    )
    ROOT.gROOT.Close()
    assert ROOT.gROOT.GetList().IsEmpty()


def test_a_context_goes_back_to_the_directory_it_was_made_in():
    below = ROOT.gROOT.mkdir("below")
    with ROOT.TDirectory.TContext(below):
        assert ROOT.gDirectory == below
    assert ROOT.gDirectory == ROOT.gROOT
    with ROOT.TDirectory.TContext() as context:
        below.cd()
        assert context is not None
    assert ROOT.gDirectory == ROOT.gROOT
    directories.forget(ROOT.TNamed("n", ""))


def test_an_object_written_without_a_name_goes_under_its_own(tmp_path):
    """hsimple.py: PyROOT's ``WriteObject(obj)``; and ``gObjectTable``, ROOT's session census."""
    path = str(tmp_path / "named.root")
    with ROOT.TFile(path, "RECREATE") as out:
        out.WriteObject(ROOT.TH1D("kept", "its title", 2, 0, 1))
    with ROOT.TFile(path) as back:
        assert back.Get("kept").GetTitle() == "its title"
    assert type(ROOT.gObjectTable) is ROOT.TObjectTable


def test_a_context_given_nullptr_leaves_no_directory_current_until_it_ends():
    """``TContext(nullptr)``: ROOT's own - the current directory is null inside the block,
    which is what PyROOT's lazy ``gDirectory`` reports, and where it was afterwards."""
    below = ROOT.gROOT.mkdir("nullbelow")
    with ROOT.TDirectory.TContext(below):
        with ROOT.TDirectory.TContext(ROOT.nullptr):
            assert ROOT.gDirectory == ROOT.nullptr
            assert ROOT.gDirectory != below
        assert ROOT.gDirectory == below
    assert ROOT.gDirectory == ROOT.gROOT
    # ``TContext(previous, nullptr)``: gone back to ``previous`` when the block ends.
    with ROOT.TDirectory.TContext(below, ROOT.nullptr):
        assert ROOT.gDirectory == ROOT.nullptr
    assert ROOT.gDirectory == below
    ROOT.gROOT.cd()


def test_the_system_loads_no_libraries_a_rootmap_names_because_it_keeps_none() -> None:
    """``LoadAllLibraries`` of a rootmap this has none of: nothing to load, and 0 - which is
    what roottest/root/core/StatusBitsCheck asks before it walks a map that is null."""
    assert ROOT.gSystem.LoadAllLibraries() == 0
    assert ROOT.gInterpreter.GetMapfile() is None


def test_the_heuristic_memory_policy_is_off_and_says_what_it_was(monkeypatch):
    """``ROOT.SetHeuristicMemoryPolicy``: deprecated since 6.40, off by default, and it answers
    with the policy in force before the call - which roottest/python/memory/memory needs, so
    that the policy it saves and restores around its heuristics is the one it wrote."""
    monkeypatch.setattr(cxx_objects, "HEURISTIC", False)
    assert troot._heuristic_policy is False
    with pytest.warns(FutureWarning) as warned:
        expect(
            (troot.SetHeuristicMemoryPolicy(True), False),
            (troot.SetHeuristicMemoryPolicy(1), True),
            (troot.SetHeuristicMemoryPolicy(False), True),
        )
    assert [str(each.message) for each in warned.list] == [troot._HEURISTIC_DEPRECATED] * 3
    assert troot._heuristic_policy is False  # the translator holds it, not this namespace


def test_a_translator_with_no_policy_switch_is_answered_from_the_value_kept_here(monkeypatch):
    """The switch belongs to the translator, since it is what runs destructors; a translator
    without one still reads the sequence of policies a script wrote, so a namespace whose
    binding was split out of the package keeps ``ROOT.SetHeuristicMemoryPolicy`` working."""
    monkeypatch.setattr(troot, "_HEURISTIC_SWITCH", ("xrdroot.pycxx.runtime", "no_such_switch"))
    monkeypatch.setattr(troot, "_heuristic_policy", False)
    with pytest.warns(FutureWarning):
        expect(
            (troot.SetHeuristicMemoryPolicy(True), False),
            (troot.SetHeuristicMemoryPolicy(0), True),
        )
    assert troot._heuristic_policy is False


def test_a_translator_that_owns_the_policy_switch_is_the_one_asked(monkeypatch):
    """A translator that runs destructors is where the answer belongs, so the name hands the
    value over rather than keeping a second copy of it."""
    told = []
    fake = types.ModuleType("xrdroot.pycxx.runtime.objects")
    fake.set_heuristic = lambda enabled: told.append(enabled) or True  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "xrdroot.pycxx.runtime.objects", fake)
    with pytest.warns(FutureWarning):
        assert troot.SetHeuristicMemoryPolicy(1) is True
    assert told == [True]
    assert troot._heuristic_policy is False  # the translator holds it, not this namespace


def test_the_memory_policy_is_reached_by_root_s_name_as_well(monkeypatch):
    """ROOT has the call on its namespace, not on ``gROOT``: ``ROOT.SetHeuristicMemoryPolicy``
    is the one function, so a script may import it either way."""
    assert ROOT.SetHeuristicMemoryPolicy is troot.SetHeuristicMemoryPolicy
    assert "SetHeuristicMemoryPolicy" in ROOT.__all__
    monkeypatch.setattr(cxx_objects, "HEURISTIC", False)
    with pytest.warns(FutureWarning):
        assert ROOT.SetHeuristicMemoryPolicy(False) is False


def test_the_interpreter_is_gathered_when_a_script_first_touches_it() -> None:
    """ROOT initialises its C++ side - and cppyy with it - on the first touch of
    ``gInterpreter``, not on ``import ROOT``; a name read afterwards is the same interpreter."""
    import sys

    interpreter = ROOT.gInterpreter
    assert type(interpreter).__name__ == "TInterpreter"
    assert ROOT.gInterpreter is interpreter
    assert "cppyy" in sys.modules and sys.modules["cppyy"].__name__ == "xrdroot.cppyy"


def test_a_kit_without_the_binding_still_answers_with_its_interpreter(monkeypatch) -> None:
    """The namespace asks its registry for cppyy; a kit that has no such provider still gets an
    interpreter, and nothing is registered that is not there."""
    import sys

    from xrdroot import plugins

    monkeypatch.setattr(plugins, "lookup", lambda point, key="default": None)
    monkeypatch.delitem(sys.modules, "gInterpreter-probe", raising=False)
    import importlib

    import xrdroot.pyroot as namespace

    monkeypatch.setitem(namespace.__dict__, "gInterpreter", None)  # so __getattr__ runs
    monkeypatch.delitem(namespace.__dict__, "gInterpreter")
    monkeypatch.delitem(sys.modules, "cppyy", raising=False)
    assert type(importlib.import_module("xrdroot.pyroot").gInterpreter).__name__ == "TInterpreter"


def test_the_tutorials_are_found_where_a_macro_looks_for_them_under_rootsys(monkeypatch):
    monkeypatch.setenv("ROOT_TUTORIAL_DIR", "/tut")
    monkeypatch.delenv("ROOTSYS", raising=False)
    under = "$ROOTSYS/tutorials/hist/a.C"
    expect(
        (str(ROOT.gSystem.ExpandPathName(under)), "/tut/hist/a.C"),
        (str(ROOT.gSystem.ExpandPathName("$ROOTSYS/tutorialsetc")), "$ROOTSYS/tutorialsetc"),
        (ROOT.TROOT.GetTutorialDir(), "/tut"),
    )
    monkeypatch.setenv("ROOTSYS", "/opt/root")
    assert str(ROOT.gSystem.ExpandPathName(under)) == "/opt/root/tutorials/hist/a.C"


def test_the_class_answers_what_root_keeps_in_statics(monkeypatch):
    """``static`` in ROOT 6.40's ``TROOT.h``, so a script asks ``ROOT.TROOT`` itself, as
    ``csv2tntuple.py`` does for the tutorials; ``gROOT`` answers the same."""
    monkeypatch.setenv("ROOT_TUTORIAL_DIR", "/tut")
    monkeypatch.setattr(ROOT.TROOT, "_macro_path", ".")
    assert ROOT.TROOT.GetTutorialDir() == ROOT.TROOT.GetTutorialsDir() == "/tut"
    ROOT.TROOT.SetMacroPath("/macros")
    assert (ROOT.TROOT.GetMacroPath(), ROOT.gROOT.GetMacroPath()) == ("/macros", "/macros")
    assert ROOT.TROOT.GetDirLevel() == ROOT.gROOT.GetDirLevel()
