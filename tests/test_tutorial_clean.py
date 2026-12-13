"""The harness runs each side in a clean copy of the tutorials: xrdroot in one, ROOT in another."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from tools.tutorials import clean, cli, compare
from tools.tutorials.environment import Oracle


def _tutorials(root: Path) -> Path:
    """A checkout's tutorials, with what a run of its Python tutorials left behind."""
    tutorials = root / "tutorials"
    (tutorials / "io").mkdir(parents=True)
    (tutorials / "io" / "importCode.C").write_text("void importCode() {}\n")
    (tutorials / "analysis" / "__pycache__").mkdir(parents=True)
    (tutorials / "analysis" / "__pycache__" / "df.cpython-313.pyc").write_bytes(b"\0")
    (tutorials / "analysis" / "df.py").write_text("print(1)\n")
    (tutorials / "analysis" / "stray.pyc").write_bytes(b"\0")
    return tutorials


def _installation(root: Path) -> Path:
    """A ROOT installation: the parts it finds itself by, the rest, and its own tutorials."""
    rootsys = root / "root"
    for part in ("bin", "lib", "etc"):
        (rootsys / part).mkdir(parents=True)
        (rootsys / part / f"{part}.txt").write_text(part)
    (rootsys / "tutorials" / "__pycache__").mkdir(parents=True)
    (rootsys / "tutorials" / "hsimple.root").write_bytes(b"root")
    return rootsys


def _files(directory: Path) -> list[str]:
    return sorted(str(path.relative_to(directory)) for path in directory.rglob("*"))


def test_a_clean_copy_leaves_out_pythons_caches_and_adds_what_root_builds(tmp_path):
    source = _tutorials(tmp_path / "checkout")
    built = tmp_path / "hsimple.root"
    built.write_bytes(b"root")
    copy = clean.clean_copy(source, tmp_path / "xrdroot", [built, tmp_path / "absent.root"])
    assert copy == tmp_path / "xrdroot" / "tutorials"
    assert _files(copy) == [
        "analysis",
        "analysis/df.py",
        "hsimple.root",
        "io",
        "io/importCode.C",
    ]
    assert (source / "analysis" / "__pycache__").is_dir()  # the checkout itself is untouched


def test_a_copy_made_inside_what_it_copies_leaves_itself_out(tmp_path):
    source = _tutorials(tmp_path / "checkout")
    copy = clean.clean_copy(source, source / "out" / "clean" / "xrdroot")
    assert _files(copy) == ["analysis", "analysis/df.py", "io", "io/importCode.C"]


def test_a_clean_copy_is_made_afresh_each_run(tmp_path):
    source = _tutorials(tmp_path / "checkout")
    copy = clean.clean_copy(source, tmp_path / "xrdroot")
    (copy / "left-by-a-run.root").write_bytes(b"x")
    copy = clean.clean_copy(source, tmp_path / "xrdroot")
    assert not (copy / "left-by-a-run.root").exists()


def test_root_is_installed_again_around_a_clean_copy_of_the_tutorials(tmp_path):
    source = _tutorials(tmp_path / "checkout")
    rootsys = _installation(tmp_path / "install")
    prefix = clean.oracle_prefix(rootsys, tmp_path / "run" / "root", source, ["hsimple.root"])
    for part in clean.LOCATED:  # copied, so ROOT finds its prefix here and not through a link
        assert (prefix / part).is_dir() and not (prefix / part).is_symlink()
        assert (prefix / part / f"{part}.txt").read_text() == part
    assert (prefix / "etc").is_symlink() and (prefix / "etc").resolve() == rootsys / "etc"
    assert _files(prefix / "tutorials") == [
        "analysis",
        "analysis/df.py",
        "hsimple.root",
        "io",
        "io/importCode.C",
    ]
    # A second run keeps the installed parts and makes the tutorials afresh.
    (prefix / "tutorials" / "left.root").write_bytes(b"x")
    again = clean.oracle_prefix(rootsys, tmp_path / "run" / "root", source, ["hsimple.root"])
    assert again == prefix and not (prefix / "tutorials" / "left.root").exists()


def test_a_disk_that_cannot_clone_copies_and_a_stopped_copy_is_not_taken_for_a_whole_one(
    tmp_path, monkeypatch
):
    source = tmp_path / "lib"
    source.mkdir()
    (source / "libCore.so").write_bytes(b"core")
    target = tmp_path / "prefix" / "lib"
    target.parent.mkdir()
    stale = target.with_name("lib.partial")
    stale.mkdir()
    (stale / "half").write_bytes(b"x")

    def refuses(command, **_):
        Path(command[-1]).mkdir()  # cp may leave part of a copy before it fails
        return subprocess.CompletedProcess(command, 1)

    monkeypatch.setattr(clean.subprocess, "run", refuses)
    clean._clone(source, target)
    assert _files(target) == ["libCore.so"] and not stale.exists()


def test_a_disk_that_clones_leaves_no_partial_copy(tmp_path, monkeypatch):
    source = tmp_path / "bin"
    source.mkdir()
    (source / "root").write_text("root")

    def clones(command, **_):
        shutil.copytree(command[-2], command[-1])
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(clean.subprocess, "run", clones)
    clean._clone(source, tmp_path / "prefix-bin")
    assert _files(tmp_path / "prefix-bin") == ["root"]
    assert not (tmp_path / "prefix-bin.partial").exists()


def _args(tmp_path: Path, root_python: str | None) -> Any:
    source = _tutorials(tmp_path / "checkout")
    argv = ["run", "--tutorials", str(source), "--out", str(tmp_path / "out")]
    return cli.parser().parse_args(argv + (["--root-python", root_python] if root_python else []))


def test_a_run_points_xrdroot_and_root_at_two_clean_copies(tmp_path, monkeypatch):
    rootsys = _installation(tmp_path / "install")
    python = rootsys / "bin" / "python3"
    python.write_text("")
    oracle = Oracle(root=str(rootsys / "bin" / "root"), version="6.40/04", rootsys=str(rootsys))
    monkeypatch.setattr(cli, "find_oracle", lambda config, python: oracle)
    args = _args(tmp_path, str(python))
    source = args.tutorials.resolve()
    cli._clean(args)
    clean_root = tmp_path / "out" / "clean"
    assert args.tutorials_source == source
    assert args.tutorials == clean_root / "xrdroot" / "tutorials"
    assert (args.tutorials / "hsimple.root").read_bytes() == b"root"
    assert args.oracle_prefix == clean_root / "root"
    assert (args.oracle_prefix / "tutorials" / "io" / "importCode.C").is_file()
    assert args.root_python == str(clean_root / "root" / "bin" / "python3")


def test_a_run_with_no_root_still_gives_xrdroot_a_clean_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "find_oracle", lambda config, python: None)
    args = _args(tmp_path, "/usr/bin/python3")
    cli._clean(args)
    assert args.tutorials == tmp_path / "out" / "clean" / "xrdroot" / "tutorials"
    assert not (args.tutorials / "analysis" / "__pycache__").exists()
    assert args.oracle_prefix is None and args.root_python == "/usr/bin/python3"


def test_a_python_outside_the_installation_is_left_as_it_was(tmp_path, monkeypatch):
    rootsys = _installation(tmp_path / "install")
    oracle = Oracle(root=str(rootsys / "bin" / "root"), version="6.40/04", rootsys=str(rootsys))
    monkeypatch.setattr(cli, "find_oracle", lambda config, python: oracle)
    args = _args(tmp_path, "/usr/bin/python3")
    cli._clean(args)
    assert args.root_python == "/usr/bin/python3"


@pytest.mark.parametrize("in_place", [True, False])
def test_in_place_runs_where_it_is_told_and_otherwise_cleans(tmp_path, monkeypatch, in_place):
    cleaned = []
    monkeypatch.setattr(cli, "_clean", cleaned.append)
    monkeypatch.setattr(cli, "_catalogue", lambda args: (_ for _ in ()).throw(SystemExit(0)))
    argv = ["run", "--tutorials", str(tmp_path), *(["--in-place"] if in_place else [])]
    with pytest.raises(SystemExit):
        cli._run(cli.parser().parse_args(argv))
    assert bool(cleaned) is not in_place


def test_a_copy_leaves_out_what_an_earlier_runs_builds_left_in_the_checkout(tmp_path):
    source = _tutorials(tmp_path / "checkout")
    for name in ("JetEvent_cxx.xrdlib", "demo_C.so", "demo_C.d", "demo_C_ACLiC_dict_rdict.pcm"):
        (source / "io" / name).write_bytes(b"x")
    copy = clean.clean_copy(source, tmp_path / "xrdroot")
    assert sorted(path.name for path in (copy / "io").iterdir()) == ["importCode.C"]


ROOT_RUN = {"/run/clean/root/tutorials": "<tutorials>", "/tmp/w1": "<workdir>"}
XRDROOT_RUN = {"/run/clean/xrdroot/tutorials": "<tutorials>", "/tmp/w2": "<workdir>"}


@pytest.mark.parametrize(
    ("line", "same"),
    [
        # importCode.C titles each file it stores with its full path, under each run's copy.
        ("demos.C.TNamed.fTitle: '/run/clean/root/tutorials/demos.C' and "
         "'/run/clean/xrdroot/tutorials/demos.C'", True),
        ('x.fTitle: "/tmp/w1/it\'s.C" and "/tmp/w2/it\'s.C"', True),
        # A different file under the same copy is a difference all the same.
        ("demos.C.TNamed.fTitle: '/run/clean/root/tutorials/demos.C' and "
         "'/run/clean/xrdroot/tutorials/hsimple.C'", False),
        ("h.fTitle: 'a title' and 'another'", False),
        ("h: entries 3 and 4", False),
    ],
)
def test_a_string_that_differs_only_by_each_runs_directory_is_no_difference(line, same):
    assert compare.same_once_masked(line, (ROOT_RUN, XRDROOT_RUN)) is same


def test_with_no_directories_to_mask_two_strings_are_compared_as_they_are():
    assert compare.same_once_masked("t: '/a/x' and '/b/x'", ({}, {})) is False


def test_a_root_file_difference_that_is_only_the_runs_directories_is_dropped(
    tmp_path, monkeypatch
):
    said = [
        "demos.C.TNamed.fTitle: '/run/clean/root/tutorials/demos.C' and "
        "'/run/clean/xrdroot/tutorials/demos.C'",
        "h: entries 3 and 4",
    ]
    monkeypatch.setattr(compare, "compare_root_files", lambda *_: said)
    one, two = tmp_path / "a.root", tmp_path / "b.root"
    one.write_bytes(b"1")
    two.write_bytes(b"2")
    found = compare.compare_file(
        "code.root", one, two, ("s1", "s2"), compare.Tolerance(), (ROOT_RUN, XRDROOT_RUN)
    )
    assert found.differences == ["code.root: h: entries 3 and 4"]


def test_a_root_file_by_another_name_is_compared_as_one(tmp_path):
    """Its UUID and dates are each run's own, so ROOT's own two runs never make the same bytes."""
    from xrdroot.pyroot import TH1D, TFile

    paths = [tmp_path / name for name in ("first", "second", "other")]
    for path, content in zip(paths, (1.0, 1.0, 2.0), strict=True):
        file = TFile(str(path), "RECREATE")
        hist = TH1D("h", "", 2, 0, 2)
        hist.SetBinContent(1, content)
        hist.Write()
        file.Close()

    def compared(against: Path) -> compare.FileComparison:
        return compare.compare_file("made", paths[0], against, ("a", "b"), compare.Tolerance())

    same, other = compared(paths[1]), compared(paths[2])
    assert (same.kind, same.differences) == ("root", [])
    assert other.kind == "root" and other.differences
    text = tmp_path / "text"
    text.write_text("not one of them")
    plain = compared(text)
    assert (plain.kind, plain.differences) == ("bytes", ["made: contents differ"])


def test_a_copy_has_the_class_roots_build_brings_in_from_its_tests(tmp_path) -> None:
    """``tree108_tree.C`` compiles the ``Event`` beside it, which is kept in ``test/``."""
    source = tmp_path / "root" / "tutorials"
    (source / "io" / "tree").mkdir(parents=True)
    (tmp_path / "root" / "test").mkdir()
    (tmp_path / "root" / "test" / "Event.h").write_text("class Event;")
    (tmp_path / "root" / "test" / "Event.cxx").write_text('#include "Event.h"')
    copied = clean.clean_copy(source, tmp_path / "run")
    assert (copied / "io" / "tree" / "Event.h").read_text() == "class Event;"
    assert (copied / "io" / "tree" / "Event.cxx").is_file()


def test_a_copy_without_the_tree_tutorials_or_roots_tests_is_made_all_the_same(tmp_path) -> None:
    (tmp_path / "root" / "tutorials" / "hist").mkdir(parents=True)
    (tmp_path / "root" / "test").mkdir()
    (tmp_path / "root" / "test" / "Event.h").write_text("class Event;")
    copied = clean.clean_copy(tmp_path / "root" / "tutorials", tmp_path / "run")
    assert [path.name for path in copied.iterdir()] == ["hist"]
