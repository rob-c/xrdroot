"""``import xrdroot.pyroot as ROOT``: the namespace, ROOT's enumerations and printf's formats."""

from __future__ import annotations

import importlib
import os
from typing import Any

import pytest
from pycxx.std.cerrno import c_errno

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.cppstd.buffers import CharBuffer, text_into
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.core import cformat


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def test_the_namespace_holds_roots_classes_by_their_names():
    for name in ("TH1F", "TFile", "TGraph", "TF1", "TMath", "Math", "gROOT", "gRandom", "kRed"):
        expect(
            (bool(name in ROOT.__all__), True),
            (bool(hasattr(ROOT, name)), True),
        )


def test_stat_says_whether_a_path_exists(tmp_path):
    """C++'s ``struct stat buffer; stat(name, &buffer)`` reads both calls as ``ROOT.stat``:
    the declaration asks for an empty buffer and the call answers zero or minus one."""
    buffer = ROOT.stat()
    assert ROOT.stat(tmp_path, buffer) == 0
    assert ROOT.stat(tmp_path / "missing", buffer) == -1


def test_a_name_root_has_and_this_does_not_is_refused_by_that_name():
    with pytest.raises(AttributeError, match=r"TNoSuchThing; xrdroot\.pyroot does not yet"):
        ROOT.TNoSuchThing  # noqa: B018


def test_a_module_gathered_later_cannot_change_a_name_the_macro_already_has():
    """``ROOT.EnableImplicitMT`` and its kin are exported by ``core`` and by ``rdf``: the two
    are the one function, which is what lets ``rdf`` be gathered after the namespace is made
    without a macro's name meaning something else than it would have."""
    eager_names: dict[str, Any] = {}
    for name in ROOT.EAGER:
        module = importlib.import_module(f"xrdroot.pyroot.{name}")
        for exported in getattr(module, "__all__", ()):
            eager_names.setdefault(exported, getattr(module, exported))
    for name in ROOT.LATER:
        module = importlib.import_module(f"xrdroot.pyroot.{name}")
        for exported in getattr(module, "__all__", ()):
            if exported in eager_names:
                assert getattr(module, exported) is eager_names[exported], (name, exported)


def test_a_name_of_a_namespace_not_gathered_yet_is_gathered_when_it_is_asked_for(monkeypatch):
    """The modules a macro rarely names are gathered when one of their names is asked for,
    so that importing the namespace costs what a macro that reads a tree and draws pays."""
    monkeypatch.setattr(ROOT, "_gathered_all", False)
    monkeypatch.delitem(ROOT.__dict__, "TProfile2Poly", raising=False)
    assert ROOT._gathered_all is False
    assert ROOT.TProfile2Poly.__name__ == "TProfile2Poly"
    assert ROOT._gathered_all is True  # and they are gathered for good
    assert "TProfile2Poly" in ROOT.__all__


def test_a_name_no_namespace_offers_is_refused_after_gathering_them_all(monkeypatch):
    monkeypatch.setattr(ROOT, "_gathered_all", False)
    with pytest.raises(AttributeError, match=r"TNoSuchThing; xrdroot\.pyroot does not yet"):
        ROOT.TNoSuchThing  # noqa: B018
    assert ROOT._gathered_all is True


def test_a_listed_module_that_is_not_installed_is_passed_over(monkeypatch):
    monkeypatch.setattr(ROOT, "SUBMODULES", ["core", "no_such_module"])
    namespace: dict = {}
    names = ROOT._gather(namespace)
    expect(
        (bool("TH1D" in names), True),
        (bool("TH1D" in namespace), True),
    )


def test_the_core_gathers_every_family_again_the_same():
    core = importlib.import_module("xrdroot.pyroot.core")
    namespace: dict = {}
    assert set(core._gather(namespace)) <= set(core.__all__)


def test_colours_are_ints_and_add_as_roots_do():
    expect(
        (ROOT.kRed + 2, 634),
        (ROOT.kBlue - 9, 591),
        (ROOT.kOrange, 800),
        (ROOT.kWhite, 0),
        (bool(ROOT.kTRUE is True), True),
        (bool(ROOT.kFALSE is False), True),
    )


def test_the_styles_and_palettes_are_roots_numbers():
    expect(
        ((ROOT.kSolid, ROOT.kDashed, ROOT.kDotted), (1, 2, 3)),
        (ROOT.kFullCircle, 20),
        (ROOT.kOpenSquare, 25),
        (ROOT.kBird, 57),
        (bool(ROOT.kRainbow == ROOT.kRainBow == 55), True),
        (ROOT.kCividis, 113),
        (ROOT.kFSolid, 1),
        (ROOT.kFHatched1, 3004),
        (ROOT.kCanDelete, 1),
        (ROOT.kOverwrite, 2),
    )


def test_form_fills_a_format_as_printf_does():
    expect(
        (ROOT.Form("h%d", 3), "h3"),
        (ROOT.Form("%5.2lf|%lld|%lu|%zu", 3.14159, 7, 8, 9), " 3.14|7|8|9"),
        (ROOT.Form("%s=%g", ROOT.TString("x"), 0.5), "x=0.5"),
        (ROOT.Form("%d%%", True), "1%"),
        (ROOT.Form("plain"), "plain"),
        (ROOT.Form("%p", 255), "0xff"),
        (ROOT.Form("%*d|%6p|%%|%s", 4, 7, None, None), "   7|   0x0|%|(null)"),
        (ROOT.Form("%p", ROOT.gStyle), hex(id(ROOT.gStyle))),
        (ROOT.Form("one %d", 1, 2, 3), "one 1"),  # C reads no argument the format has no use for
    )


def test_printf_prints_without_a_newline_of_its_own(capsys):
    cformat.printf("a=%d\n", 1)
    cformat.printf("b")
    assert capsys.readouterr().out == "a=1\nb"


def test_printf_with_its_newline_is_rooot_printf(capsys):
    ROOT.Printf("%s and %d", "x", 2)
    assert capsys.readouterr().out == "x and 2\n"


def test_messages_go_to_standard_error_in_roots_words(capsys):
    # ROOT reads errno when the message is made, so a fresh zero is what a caller who set none
    # leaves behind; the reason is strerror's, whatever this platform calls it.
    c_errno.value = 0
    ROOT.Info("here", "value %d", 3)
    ROOT.Warning("There::fn", "careful")
    ROOT.Error("", "plain %s", "text")
    ROOT.SysError("sys", "oops")
    ROOT.Break("brk", "stop")
    err = capsys.readouterr().err.splitlines()
    assert err == [
        "Info in <here>: value 3",
        "Warning in <There::fn>: careful",
        "Error: plain text",
        f"SysError in <sys>: oops {os.strerror(0)}",
        "Break in <brk>: stop",
    ]


def test_messages_below_the_ignore_level_are_not_printed(capsys):
    ROOT.gErrorIgnoreLevel = ROOT.kWarning
    ROOT.Info("here", "hidden")
    ROOT.Warning("here", "shown")
    assert capsys.readouterr().err == "Warning in <here>: shown\n"


def test_a_message_below_the_ignore_level_still_goes_to_the_handler_in_place(capsys):
    """ROOT gives every message to ``gErrorHandler`` and its own handler is what drops the
    ones below ``gErrorIgnoreLevel``, so a handler a test put in that one's place - a
    ``CheckDiagsRAII``, say - is given them, and prints nothing here only because it is the
    default handler itself."""
    said = []
    ROOT.gErrorIgnoreLevel = ROOT.kError
    ROOT.SetErrorHandler(lambda *about: said.append(about))
    try:
        ROOT.Warning("here", "said to whoever listens")
    finally:
        ROOT.SetErrorHandler(None)
    assert said == [(ROOT.kWarning, False, "here", "said to whoever listens")]
    assert capsys.readouterr().err == ""


def test_a_fatal_message_ends_the_program(capsys):
    with pytest.raises(SystemExit):
        ROOT.Fatal("f", "the end")
    assert "Fatal in <f>: the end" in capsys.readouterr().err


def test_ownership_and_addresses_are_what_python_keeps():
    thing = ROOT.TNamed("n", "t")
    ROOT.SetOwnership(thing, False)
    expect(
        (ROOT.addressof(thing), id(thing)),
        (bool(ROOT.nullptr is None), True),
    )


def test_memset_fills_the_memory_a_char_pointer_points_into_in_place():
    """``memset(buf, 0, n)`` over memory ``new char[n]`` handed out: the bytes are written
    where they lie, so every pointer into them sees the fill, as in C."""
    memory = CharBuffer(6)
    text_into(memory, "abc")
    assert ROOT.memset(memory, ord("x"), 3) is memory
    assert str(memory) == "xxx"
    assert ROOT.memset(memory, 0xFF, 99).tolist() == [-1] * 6  # a signed char, and no further
    assert ROOT.memset(memory, 0, 0).tolist() == [-1] * 6


def test_memset_hands_back_the_text_a_char_array_would_hold():
    """A ``char name[N]`` is a Python ``str``, which no write reaches in place: the text the
    fill leaves is what is returned for the variable to keep - here the ``''`` a zeroed
    buffer holds, which is what ``TJsonEx4``'s constructor asks for."""
    assert ROOT.memset("", 0, 100) == ""
    assert ROOT.memset("abc", 0, 100) == ""
    assert ROOT.memset("abc", ord("y"), 2) == "yyc"


def test_memset_refuses_a_fill_that_runs_past_the_characters_it_has():
    """A ``str`` keeps no capacity, so a fill past the characters it holds has no memory to
    land in; guessing at the length would write a shorter string than ROOT's."""
    with pytest.raises(UnsupportedFeatureError, match=r"keeps no capacity"):
        ROOT.memset("abc", ord("y"), 10)


def test_a_name_the_session_declared_is_found_before_a_histogram_called_the_same(monkeypatch):
    """PyROOT asks C++'s global scope before ``gROOT``, as C++ itself does: the function
    declared is the one ROOT 6.40 gives for a name a histogram has too, and the histogram is
    what the name finds while nothing declares it."""
    from xrdroot.pycxx.runtime.namespace import DECLARED

    held = ROOT.TH1F("counted_twice", "", 1, 0, 1)
    assert ROOT.counted_twice is held
    monkeypatch.setitem(DECLARED, "counted_twice", lambda x: 2 * x)
    assert ROOT.counted_twice(3.0) == 6.0
    assert ROOT.gROOT.FindObject("counted_twice") is held
