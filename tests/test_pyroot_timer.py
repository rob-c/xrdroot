"""``TTimer`` and the event loop's round, which ``gSystem.ProcessEvents()`` goes once.

Each case was run in ROOT 6.40 as a macro calling ``ProcessEvents`` in a loop.
"""

from __future__ import annotations

import time

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.core import events


@pytest.fixture(autouse=True)
def alone(monkeypatch):
    """A round nobody else is in, and nobody is left in."""
    monkeypatch.setattr(events, "ROUND", {})


class Counter(ROOT.TObject):
    """Counts the timers it is told of."""

    def __init__(self):
        super().__init__()
        self.told = []

    def HandleTimer(self, timer):
        self.told.append(timer)
        return True


def test_a_timer_fires_when_it_is_due_and_not_before():
    counter = Counter()
    timer = ROOT.TTimer(counter, 60000)
    timer.Start()
    ROOT.gSystem.ProcessEvents()
    assert counter.told == [] and not timer.HasTimedOut()
    timer.Start(0)
    ROOT.gSystem.ProcessEvents()
    ROOT.gSystem.ProcessEvents()
    assert counter.told == [timer, timer]
    timer.Stop()
    ROOT.gSystem.ProcessEvents()
    assert len(counter.told) == 2 and not timer.IsRunning()


def test_the_time_is_counted_from_when_the_timer_was_made_and_then_from_each_firing():
    counter = Counter()
    timer = ROOT.TTimer(counter, 30)
    timer.TurnOn()
    ROOT.gSystem.ProcessEvents()
    assert counter.told == []
    time.sleep(0.04)
    ROOT.gSystem.ProcessEvents()
    ROOT.gSystem.ProcessEvents()
    assert len(counter.told) == 1
    timer.TurnOff()


def test_a_single_shot_fires_once_and_a_timer_on_the_stack_goes_with_its_block():
    counter = Counter()
    once, stack = ROOT.TTimer(counter, 0), ROOT.TTimer(counter, 0)
    once.Start(0, True)
    stack.TurnOn()
    stack._destruct()
    ROOT.gSystem.ProcessEvents()
    ROOT.gSystem.ProcessEvents()
    assert counter.told == [once]


def test_a_timers_command_is_run_as_c_plus_plus(capsys):
    timer = ROOT.TTimer('printf("tick\\n");', 0)
    timer.TurnOn()
    ROOT.gSystem.ProcessEvents()
    timer.TurnOff()
    assert capsys.readouterr().out == "tick\n"


def test_a_timer_whose_work_asks_for_events_does_not_fire_inside_itself():
    class Busy(ROOT.TTimer):
        fired = 0

        def Notify(self):
            self.fired += 1
            assert self.HasTimedOut()
            ROOT.gSystem.ProcessEvents()
            self.Reset()
            return True

    busy = Busy(0)
    busy.TurnOn()
    ROOT.gSystem.ProcessEvents()
    assert (busy.fired, busy.HasTimedOut()) == (1, False)
    busy.TurnOff()


def test_one_turn_may_take_another_out_of_the_round():
    second = Counter()
    later = ROOT.TTimer(second, 0)

    class First(Counter):
        def HandleTimer(self, timer):
            later.TurnOff()
            return True

    first = ROOT.TTimer(First(), 0)
    first.TurnOn()
    later.TurnOn()
    ROOT.gSystem.ProcessEvents()
    assert second.told == []
    first.TurnOff()
    assert events.ROUND == {}
