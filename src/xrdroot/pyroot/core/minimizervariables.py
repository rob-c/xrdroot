"""What ``ROOT::Math::Minimizer`` lets a program change of a variable it has already set.

A variable is set with its name, value and step; its limits, its value and whether it varies at
all are then asked for by its number. ROOT answers ``false`` for a number no variable has, and
for an initial range, which none of its minimisers keeps.
"""

from __future__ import annotations

from typing import Any

__all__ = ["VariableSettings"]


class VariableSettings:
    """The part of a minimiser that changes its variables: ``_variables`` holds a list of name,
    value, step and limits for each number, and ``_fixed`` the numbers of those that stay."""

    _variables: dict[int, list[Any]]
    _fixed: set[int]
    _changed = True

    def _with(self, index: int, at: int, value: Any) -> bool:
        """One thing of one variable changed, if there is that variable."""
        found = self._variables.get(int(index))
        if found is None:
            return False
        found[at] = value
        self._changed = True
        return True

    def SetVariableValue(self, index: int, value: float) -> bool:
        """``SetVariableValue``: where the variable starts from."""
        return self._with(index, 1, float(value))

    def SetVariableValues(self, values: Any) -> bool:
        """``SetVariableValues``: where every variable starts from."""
        done = [self.SetVariableValue(at, values[at]) for at in sorted(self._variables)]
        return all(done)

    def SetVariableStepSize(self, index: int, step: float) -> bool:
        """``SetVariableStepSize``: the first step taken along the variable."""
        return self._with(index, 2, float(step))

    def SetVariableLowerLimit(self, index: int, low: float) -> bool:
        """``SetVariableLowerLimit``: a least value alone, as Minuit2 takes it."""
        return self._with(index, 3, (float(low), None))

    def SetVariableUpperLimit(self, index: int, high: float) -> bool:
        """``SetVariableUpperLimit``: a greatest value alone, as Minuit2 takes it."""
        return self._with(index, 3, (None, float(high)))

    def SetVariableLimits(self, index: int, low: float, high: float) -> bool:
        """``SetVariableLimits``: the two values the variable stays between."""
        return self._with(index, 3, (float(low), float(high)))

    def SetVariableInitialRange(self, index: int, minimum: float, maximum: float) -> bool:
        """``SetVariableInitialRange``: a range the search is to start inside - which no
        minimiser here has, because ROOT's own ``Minimizer`` answers ``false`` for it and
        leaves the variable where it was, and its Minuit2 is not an override of that.

        A caller that reads the answer learns nothing was set, which is how a ``stressFit``
        loop over the variables keeps the unchecked ones it set up itself.
        """
        return False

    def FixVariable(self, index: int) -> bool:
        """``FixVariable``: the variable kept where it is."""
        return self._kept(index, True)

    def ReleaseVariable(self, index: int) -> bool:
        """``ReleaseVariable``: the variable let go again."""
        return self._kept(index, False)

    def _kept(self, index: int, fixed: bool) -> bool:
        if int(index) not in self._variables:
            return False
        (self._fixed.add if fixed else self._fixed.discard)(int(index))
        self._changed = True
        return True

    def IsFixedVariable(self, index: int) -> bool:
        """``IsFixedVariable``: is the variable kept where it is?"""
        return int(index) in self._fixed

    def VariableName(self, index: int) -> str:
        """``VariableName``: what a variable is called, or nothing for a number none has."""
        found = self._variables.get(int(index))
        return str(found[0]) if found is not None else ""

    def VariableIndex(self, name: Any) -> int:
        """``VariableIndex``: the number of the variable of a name, or -1."""
        return next((at for at, held in self._variables.items() if held[0] == str(name)), -1)
