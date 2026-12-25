"""ROOT's messages as a translated program makes them: the handler, and what ``SysError`` adds.

A C++ program says ``Info``/``Error``/``SysError`` where a script says them, and ROOT gives
every one of those to ``gErrorHandler`` - so a test that stands in the handler's place sees a
translated statement's diagnostics, and ``SetErrorHandler`` in a macro changes them. ``SysError``
appends what ``errno`` means, because the words alone do not say why a call failed.
"""

from __future__ import annotations

import errno as numbers
import os
import sys
from typing import Any

import pytest

from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime import adapters, c_errno
from xrdroot.pyroot.core import messages


@pytest.fixture(name="seen")
def a_handler_that_keeps_what_it_is_given(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    """Stand in ROOT's error handler and keep every message it is given."""
    kept: list[tuple[Any, ...]] = []

    def keep(level: int, abort: bool, location: Any, text: str) -> None:
        kept.append((level, abort, location, text))

    monkeypatch.setattr(messages, "_ERROR_HANDLER", keep)
    return kept


@pytest.fixture(name="quiet_errno")
def an_errno_that_goes_back_to_what_it_was(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave ``errno`` as this test set it, not as the next one finds it."""
    monkeypatch.setattr(c_errno, "value", 0)


def test_a_translated_info_reaches_the_handler_with_its_level_and_formatted_text(
    seen: list[tuple[Any, ...]],
) -> None:
    adapters.Info("where", "hello %d", 7)
    assert seen == [(messages.kInfo, False, "where", "hello 7")]


def test_a_translated_warning_and_error_carry_the_levels_root_gives_them(
    seen: list[tuple[Any, ...]],
) -> None:
    adapters.Warning("where", "careful")
    adapters.Error("where", "wrong")
    assert [row[0] for row in seen] == [messages.kWarning, messages.kError]
    assert [row[1] for row in seen] == [False, False]


def test_a_translated_sys_error_names_the_meaning_of_the_errno_it_left_behind(
    seen: list[tuple[Any, ...]], quiet_errno: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(c_errno, "value", numbers.ENOENT)
    adapters.SysError("where", "file %s", "x.root")
    assert seen[-1] == (
        messages.kSysError,
        False,
        "where",
        f"file x.root ({os.strerror(numbers.ENOENT)})",
    )


def test_a_sys_error_made_while_the_session_is_going_names_the_number_alone(
    seen: list[tuple[Any, ...]], quiet_errno: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(messages, "MINIMAL_ERROR_HANDLER", True)
    monkeypatch.setattr(c_errno, "value", 42)
    adapters.SysError("where", "message")
    assert seen[-1] == (messages.kSysError, False, "where", "message (errno: 42)")


def test_a_sys_error_with_nothing_to_format_keeps_its_words_as_written(
    seen: list[tuple[Any, ...]], quiet_errno: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(messages, "MINIMAL_ERROR_HANDLER", True)
    monkeypatch.setattr(c_errno, "value", 2)
    messages.SysError("where", "100% of nothing")
    assert seen[-1][3] == "100% of nothing (errno: 2)"


def test_a_translated_fatal_is_the_default_handlers_to_end_the_process(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        adapters.Fatal("here", "gone")
    assert "Fatal in <here>: gone" in capsys.readouterr().err


def test_a_handler_in_place_stops_a_translated_fatal_from_ending_the_process(
    seen: list[tuple[Any, ...]],
) -> None:
    adapters.Fatal("here", "gone")
    assert seen == [(messages.kFatal, True, "here", "gone")]


def test_the_session_reached_as_grootlocal_is_groot() -> None:
    from xrdroot.pyroot import ROOT, gROOT

    assert ROOT.Internal.gROOTLocal is gROOT


def test_destroying_the_session_leaves_the_minimal_handler_in_place(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from xrdroot.pyroot import ROOT

    monkeypatch.setattr(messages, "MINIMAL_ERROR_HANDLER", False)
    adapters.delete(ROOT.Internal.gROOTLocal)
    assert messages.MINIMAL_ERROR_HANDLER is True


#: A macro of ROOT's own shape for the last thing ``TROOT`` does: ``SysError`` after it, and
#: the number rather than the C library's text, which nothing is left to ask for.
MACRO = """
void cycle()
{
   errno = 42;
   ROOT::Internal::gROOTLocal->~TROOT();
   SysError("cycle", "message");
}
"""


def test_a_macro_that_destroys_the_session_still_says_why_it_failed(
    seen: list[tuple[Any, ...]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(messages, "MINIMAL_ERROR_HANDLER", False)
    run_source(MACRO, file="cycle.C")
    assert seen[-1] == (messages.kSysError, False, "cycle", "message (errno: 42)")


def test_a_macro_that_says_something_while_the_session_stands_asks_the_c_library(
    seen: list[tuple[Any, ...]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(messages, "MINIMAL_ERROR_HANDLER", False)
    run_source('void say() { errno = 2; SysError("say", "message"); }', file="say.C")
    assert seen[-1] == (messages.kSysError, False, "say", f"message ({os.strerror(2)})")


def test_the_default_handler_writes_a_translated_message_as_root_writes_it(
    capsys: pytest.CaptureFixture[str],
) -> None:
    adapters.Warning("TFile::Open", "no file")
    assert capsys.readouterr().err.endswith("Warning in <TFile::Open>: no file\n")
    assert sys.stderr is not None
