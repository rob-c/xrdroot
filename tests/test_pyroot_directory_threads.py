"""A directory changed by two threads at once, which are made to meet in the middle of it."""

from __future__ import annotations

import threading

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.core import directories

#: How long the first thread in waits for a second, which a lock keeps from coming.
MEETING = 0.5


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _together(*calls) -> None:
    threads = [threading.Thread(target=call) for call in calls]
    for each in threads:
        each.start()
    for each in threads:
        each.join(60)


class _Meeting(ROOT.TList):
    """A list whose two first finds wait for each other, if they can be under way at once."""

    def __init__(self) -> None:
        super().__init__()
        self.both = threading.Barrier(2)

    def FindObject(self, name):
        found = super().FindObject(name)
        try:
            self.both.wait(MEETING)
        except threading.BrokenBarrierError:
            pass
        return found


def test_two_threads_replacing_one_object_each_warn_of_the_one_they_replace(monkeypatch) -> None:
    """``TROOT::Append`` holds ROOT's mutex: the second replaces what the first booked."""
    warned: list[str] = []
    monkeypatch.setattr(directories, "message", lambda *said: warned.append(said[-1]))
    home = ROOT.TDirectory("home", "")
    home.Append(ROOT.TNamed("h", "old"))
    held = home.GetList()
    home._list = _Meeting()
    home._list.AddAll(held)
    made = [ROOT.TNamed("h", "one"), ROOT.TNamed("h", "other")]
    _together(*(lambda obj=obj: home.Append(obj, True) for obj in made))
    assert warned == ["h", "h"]
    assert len(home.GetList()) == 1 and home.GetList()[0] in made


class _Slow(ROOT.TList):
    """A list that, between holding an object and indexing it, lets another thread at it."""

    def __init__(self) -> None:
        super().__init__()
        self.held, self.removed = threading.Event(), threading.Event()

    def _included(self, obj) -> None:
        self.held.set()
        self.removed.wait(MEETING)
        super()._included(obj)


def test_an_object_removed_as_it_is_added_is_not_left_in_the_lists_index() -> None:
    held, obj = _Slow(), ROOT.TNamed("h", "")
    held.FindObject("h")  # the index is built, and kept up from here on

    def remove() -> None:
        assert held.held.wait(60)
        held.Remove(obj)
        held.removed.set()

    _together(lambda: held.Add(obj), remove)
    assert len(held) == 0
    assert held.FindObject("h") is None
