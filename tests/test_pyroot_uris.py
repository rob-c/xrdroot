"""``TUri`` against ROOT 6.40.04's own answers: what its grammar takes, makes and resolves."""

from __future__ import annotations

import contextlib
import io
from pathlib import Path

import pytest

from xrdroot import pyroot as ROOT
from xrdroot.cint import run
from xrdroot.pyroot.core import messages

DATA = Path(__file__).parent / "data"


@pytest.fixture(autouse=True)
def _no_handler_left(monkeypatch: pytest.MonkeyPatch) -> None:
    """The macro prints ROOT's errors by a handler of its own."""
    monkeypatch.setattr(messages, "_ERROR_HANDLER", None)


def test_a_uri_is_taken_apart_checked_and_resolved_as_root_does_it() -> None:
    held = io.StringIO()
    with contextlib.redirect_stdout(held):
        run(DATA / "uri_reference.C")
    assert held.getvalue() == (DATA / "uri-6.40.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("path", "resolved"), [(".", ""), ("..", ""), ("a/.", "a/"), ("a/b/..", "a/"), ("/..", "/")]
)
def test_a_path_of_dots_is_resolved_though_root_never_returns(path: str, resolved: str) -> None:
    """ROOT's loop does not end over the first two; the answers are RFC 3986's."""
    assert ROOT.TUri.RemoveDotSegments(path) == resolved


def test_a_uri_is_equal_to_the_text_that_means_the_same() -> None:
    uri = ROOT.TUri("HTTP://Host/%7Ea/./b")
    assert uri == "http://host/~a/b"
    assert uri == ROOT.TString("http://host/~a/b")
    assert uri != "http://host/~a/c"
    assert uri != 3


def test_a_char_is_the_character_it_is_to_the_encoder() -> None:
    assert ROOT.TUri.PctEncode(ord("/")) == "%2F"


def test_a_string_compared_with_a_char_is_compared_with_the_character() -> None:
    """``TUri::PctDecode(TUri::PctEncode(i)) != i`` makes a ``TString`` of the ``char i``."""
    assert ROOT.TString("/") == ord("/")
    assert ROOT.TString("/") != ord("a")
    assert ROOT.TString("300") == 300  # no char, and so the text of it
