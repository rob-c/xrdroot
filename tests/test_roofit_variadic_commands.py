"""Variadic RooFit command arguments keep every object PyROOT hands them."""

from __future__ import annotations

from xrdroot.pyroot.roofit.commands import RooFit
from xrdroot.roofit.variables import RooRealVar


def test_a_variadic_command_collects_every_object_it_is_given() -> None:
    first = RooRealVar("first", "first", 1.0)
    second = RooRealVar("second", "second", 2.0)
    names = (
        "ConditionalObservables",
        "Constrain",
        "ExternalConstraints",
        "GlobalObservables",
    )
    for name in names:
        command = getattr(RooFit, name)(first, second)
        assert [one.GetName() for one in command.value(0)] == ["first", "second"]
    single = RooFit.GlobalObservables(first)
    assert single.value(0) is first
