"""``ROOT::Math::KahanSum``: a sum that keeps the rounding it lost, and gives it back.

Adding a small number to a large one loses the low bits; Kahan's compensation keeps them in a
carry beside the sum, so ``Result()`` is the sum plus what the additions dropped. ROOT's
``Math/Util.h`` is the reference for every operation here, including the one that looks
surprising: combining two compensated sums corrects the right-hand sum by **both** carries and
then keeps only the rounding of that addition, so the carries of the pair are spent rather than
added. ``KahanAddSubtractAssignTest.BelowFloatPrecision`` in ROOT's ``testKahan`` is the test
that pins it, and a carry added to a carry answers a different number.

``KahanSum<T>`` here is one class: the element type and the unroll width of
``KahanSum<double, 4>`` say which template a macro meant, not how the sum is kept.
"""

from __future__ import annotations

from typing import Any

__all__ = ["KahanSum"]


def _deref(value: Any) -> Any:
    """The element an iterator is at, or the value itself when it is no iterator."""
    deref = getattr(value, "__deref__", None)
    return deref() if callable(deref) else value


def _is_container(value: Any) -> bool:
    """Is this value ROOT's ``Add(const Container_t&)`` argument - something with a size and
    index access, which is what the template's ``inputs[i]`` needs of it?"""
    return callable(getattr(value, "size", None)) and hasattr(value, "__getitem__")


class KahanSum:
    """``ROOT::Math::KahanSum<T>``: a compensated sum with its carry.

    ``KahanSum<double, 4>`` is the same class - the width says how many accumulators that
    template unrolls in C++, which changes the rounding but not the interface - so a macro's
    subscript reaches this one class and ``Accumulate`` is its own.
    """

    #: The running sum and the carry C++ keeps beside it; both are ``T`` in ROOT's template.
    fSum: Any
    fCarry: Any

    def __init__(self, initialValue: Any = 0.0, carry: Any = None) -> None:
        """``KahanSum(initialValue = T{})`` - and ``KahanSum(other)``, which C++ reads as the
        copy constructor, since a sum is the exact match a ``T`` conversion never wins."""
        if carry is None and isinstance(initialValue, KahanSum):
            self.fSum, self.fCarry = initialValue.fSum, initialValue.fCarry
            return
        self.fSum = initialValue
        self.fCarry = 0.0 if carry is None else carry

    @classmethod
    def __class_getitem__(cls, arguments: Any) -> type[KahanSum]:
        """``KahanSum<double>``, ``KahanSum<double, 4>``: the one class of a compensated sum."""
        return cls

    def Add(self, x: Any, end: Any = None) -> KahanSum:
        """``Add(value)``, ``Add(container)``, or ``Add(begin, end)`` - ROOT's three overloads.

        A container is added element by element as ROOT's ``Add(const Container_t&)`` does, since
        a ``std::vector`` has no arithmetic of its own; an iterator range is walked; anything else
        is the single value the compensated step takes.
        """
        if end is not None:
            at = x
            index = 0
            while at != end:
                self.AddIndexed(_deref(at), index)
                at += 1
                index += 1
            return self
        if _is_container(x):
            for index in range(x.size()):
                self.AddIndexed(x[index], index)
            return self
        corrected = x - self.fCarry
        total = self.fSum + corrected
        self.fCarry = (total - self.fSum) - corrected
        self.fSum = total
        return self

    def AddIndexed(self, input: Any, index: Any) -> None:
        """``AddIndexed(input, index)``: ROOT's vectorisable form, which chooses an
        accumulator by ``index % N``. The one accumulator here keeps the same arithmetic
        as ``Add``, as the class docstring records for every width."""
        self.Add(input)

    def Sum(self) -> Any:
        return self.fSum

    def Carry(self) -> Any:
        return self.fCarry

    def Result(self) -> Any:
        return self.fSum

    def _combined(self, other: Any, add: bool) -> KahanSum:
        """``other`` folded in as ROOT's ``operator+=``/``operator-=`` do it.

        ``Math/Util.h`` corrects the right-hand sum by the sum **and** the carry of both sides,
        then keeps only what the addition of the corrected value lost - the carries are spent,
        not added - and it writes ``-=`` with both signs flipped, which is why this is one
        function with a sign. ROOT's header calls the result consistent even where a
        zero-initialised sum swallows ``other``'s carry, and ``testKahan`` pins exactly that.
        """
        sign = 1 if add else -1
        corrected = sign * other.Sum() - (self.fCarry + sign * other.Carry())
        total = self.fSum + corrected
        return KahanSum(total, (total - self.fSum) - corrected)

    def _with(self, other: Any, add: bool) -> KahanSum:
        """A copy of this sum with one value folded in - a sum by KahanIncrement, a number by
        ``Add``, as ``operator+=(T)`` holds the whole of ROOT's arithmetic for a bare value.

        A plain number is no operand of ``operator+`` in C++, which has the two ``KahanSum``
        arguments only; the translator writes a C++ ``sum += 2.0`` of a variable whose type it
        cannot know as ``sum = sum + 2.0``, so both spellings reach this class here.
        """
        made = KahanSum(self.fSum, self.fCarry)
        if isinstance(other, KahanSum):
            folded = self._combined(other, add)
            made.fSum, made.fCarry = folded.fSum, folded.fCarry
        else:
            made.Add(other if add else -other)
        return made

    def __add__(self, other: Any) -> KahanSum:
        return self._with(other, True)

    def __sub__(self, other: Any) -> KahanSum:
        return self._with(other, False)

    def __neg__(self) -> KahanSum:
        """``operator-()``: both the sum and the carry negated, as ROOT writes it."""
        return KahanSum(-self.fSum, -self.fCarry)

    def __iadd__(self, other: Any) -> KahanSum:
        """``operator+=``: a sum as ROOT's KahanIncrement, a number as ``Add``."""
        made = self._with(other, True)
        self.fSum, self.fCarry = made.fSum, made.fCarry
        return self

    def __isub__(self, other: Any) -> KahanSum:
        """``operator-=``: ROOT declares it for a sum only, so a value is subtracted as ``Add``
        subtracts one - which is what a translated ``sum -= 2.0`` asks of this class."""
        made = self._with(other, False)
        self.fSum, self.fCarry = made.fSum, made.fCarry
        return self

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, KahanSum):
            return NotImplemented
        return (self.fSum, self.fCarry) == (other.fSum, other.fCarry)

    __hash__ = None  # type: ignore[assignment]

    @staticmethod
    def Accumulate(begin: Any, end: Any, initialValue: Any = 0.0) -> KahanSum:
        """``KahanSum<T>::Accumulate(begin, end, initial)``: the range's compensated sum."""
        made = KahanSum(initialValue)
        made.Add(begin, end)
        return made

    def __repr__(self) -> str:
        return f"<ROOT::Math::KahanSum sum={self.fSum!r} carry={self.fCarry!r}>"
