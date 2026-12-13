"""Dictionaries built during a session and classes spread across shared namespaces."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from xrdroot import pyroot as ROOT
from xrdroot.pycint.library import build_dictionary, build_library, loading
from xrdroot.pyroot.core import reflection


@pytest.fixture(autouse=True)
def _session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ROOT.gSystem, "_dynamic_path", "")
    monkeypatch.setattr(ROOT.gSystem, "_include_path", "")
    monkeypatch.setattr(ROOT.gInterpreter, "autoloading", True)
    for variable in loading.ENVIRONMENT:
        monkeypatch.delenv(variable, raising=False)
    loading.forget_all()
    yield
    loading.forget_all()


def test_a_dictionary_translates_multiple_headers_and_concrete_template_types() -> None:
    directory = Path("model headers")
    directory.mkdir()
    first = directory / "row.h"
    first.write_text(
        "namespace digitiser {\n"
        "struct Row { int n; int square() const { return n*n; } };\n"
        "template<class T> struct Box { T value; };\n"
        "struct NotSelected {}; }\n"
    )
    second = directory / "bins.h"
    second.write_text("class Bin { public: double x; char flag; };\n")
    interp = ROOT.gInterpreter
    interp.AddIncludePath(directory)
    request = "digitiser::Row;digitiser::Box<double>;vector<digitiser::Row>;Bin; "
    headers = 'row.h; <vector>; "bins.h";row.h;'
    assert interp.GenerateDictionary(request, headers) == 0
    row = ROOT.digitiser.Row
    assert row(5).square() == 25
    _check_selected_types()
    _check_declaration(first)
    assert interp.GenerateDictionary(request, headers) == 0
    assert ROOT.digitiser.Row is row
    assert len(loading.LOADED) == 1


def _check_selected_types() -> None:
    assert ROOT.TClassTable.GetDict("digitiser::Row").Size() == 4
    assert ROOT.TClassTable.GetDict("digitiser::NotSelected") is None
    assert ROOT.TClassTable.GetDict("vector<digitiser::Row>").Size() == 24
    box = ROOT.TClass.GetClass("digitiser::Box<double>")
    assert box.Size() == 8 and box.GetDataMember("value").GetTypeName() == "double"
    assert ROOT.TClass.GetClass("Bin").Size() == 16


def _check_declaration(first: Path) -> None:
    interp = ROOT.gInterpreter
    cls = ROOT.TClass.GetClass("digitiser::Row")
    assert (cls.GetDeclFileName(), cls.GetDeclFileLine()) == (str(first.resolve()), 2)
    assert cls.GetImplFileLine() == -1
    ci = cls.GetClassInfo()
    assert interp.ClassInfo_FileName(ci) == str(first.resolve())
    assert interp.ClassInfo_Property(ci) == ROOT.kIsStruct
    assert interp.ClassInfo_Size(ci) == 4
    assert interp.ClassInfo_Property(interp.ClassInfo_Factory("Bin")) == ROOT.kIsClass


def test_a_missing_header_and_an_unknown_class_cannot_register_a_dictionary(capsys) -> None:
    generate = ROOT.gInterpreter.GenerateDictionary
    assert generate("Absent", "missing.h") == 1
    assert "missing.h" in capsys.readouterr().err
    Path("present.h").write_text("struct Present {};")
    assert generate("Absent", "present.h") == 1
    assert "Absent" in capsys.readouterr().err
    assert not loading.LOADED and "Absent" not in reflection.GENERATED
    assert generate("std::vector<int>", "vector;ROOT/RVec.hxx;TObject.h") == 0
    assert ROOT.TClass.GetClass("vector<int>").GetState() == ROOT.TClass.kHasTClassInit


def test_a_class_info_handle_distinguishes_global_scope_and_an_invalid_handle() -> None:
    interp = ROOT.gInterpreter
    global_scope = interp.ClassInfo_Factory()
    assert interp.ClassInfo_Property(global_scope) == ROOT.kIsNamespace
    assert interp.ClassInfo_FileName(global_scope) == ""
    assert interp.ClassInfo_FileName(None) == "" and interp.ClassInfo_Property(None) == 0


def _dictionary(name: str) -> None:
    header = Path(f"{name}.h")
    header.write_text(
        f"namespace signals {{ namespace inner {{ struct {name} {{ int y; }}; "
        f"int get{name}() {{ return 42; }} }} }}"
    )
    build_dictionary(name, [header])


def test_members_from_other_libraries_are_autoloaded_in_the_same_namespace() -> None:
    _dictionary("Alpha")
    _dictionary("Beta")
    _dictionary("Gamma")
    _dictionary("Omega")
    interp = ROOT.gInterpreter
    assert interp.AutoLoad("signals::inner::Beta") == 1
    assert interp.IsLoaded("libBeta.so") and not interp.IsLoaded("libAlpha")
    scope = ROOT.signals.inner
    assert scope.Beta(2).y == 2
    assert scope.getAlpha() == 42
    assert interp.IsLoaded("libAlpha")
    assert not hasattr(scope, "Missing")
    assert not hasattr(scope, "_hidden")
    _check_autoloading_toggle()
    _check_missing_names()


def _check_missing_names() -> None:
    assert not ROOT.gInterpreter.IsLoaded("libOmega")
    assert not loading.provides(loading.LOADED[next(iter(loading.LOADED))].library, "A::B")
    assert not loading.autoload("Absent")
    assert not loading.autoload("Unrelated::Thing")


def _check_autoloading_toggle() -> None:
    interp = ROOT.gInterpreter
    scope = ROOT.signals.inner
    interp.SetClassAutoloading(0)
    assert not hasattr(scope, "Gamma")
    ROOT.TClass.GetClass("signals::inner::Gamma")
    assert not interp.IsLoaded("libGamma")
    interp.SetClassAutoloading(1)
    assert ROOT.TClass.GetClass("signals::inner::Gamma").Size() == 4
    assert scope.Gamma(4).y == 4


def test_a_handwritten_map_distinguishes_classes_that_share_a_namespace() -> None:
    for name in ("First", "Second"):
        header = Path(name + ".h")
        header.write_text(f"namespace multi {{ struct {name} {{ double x; }}; }}")
        build_library(name, [header])
    Path("multi.rootmap").write_text(
        "[libFirst.so]\nclass multi::First\n[libSecond.so]\nclass multi::Second\n"
    )
    assert ROOT.gInterpreter.AutoLoad("::multi::Second") == 1
    assert not ROOT.gInterpreter.IsLoaded("libFirst")
    assert ROOT.multi.Second(1.5).x == 1.5
    assert ROOT.multi.First(2.5).x == 2.5


def test_type_information_loads_the_standard_container_dictionary_on_demand() -> None:
    class Given:
        _spelled = "std::set<int>"

    interp = ROOT.gInterpreter
    assert not interp.IsLoaded("libsetDict")
    ROOT.TClass.GetClass(Given(), False)
    assert not interp.IsLoaded("libsetDict")
    assert ROOT.TClass.GetClass(Given()).IsLoaded()
    assert interp.IsLoaded("libsetDict.so")
