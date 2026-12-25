"""``(T *)0`` is a null pointer to ``T``: the class it names is what an overload is chosen by.

roottest's ``io/newstl`` declares two ``createDerived`` functions - one taking a ``THelper *``,
one a ``HelperClassDef *`` - and its fill template calls ``T *val = createDerived((T *)0)``. A
bare ``None`` is a null pointer to every class at once, so a call with one had nothing to choose
by and ran the first declaration: the object it made had none of the members the macro read next.
"""

from __future__ import annotations

from typing import Any

from pycxx.execute import run_source

from xrdroot.pycint import ROOT, translate

#: Two overloads of one name, both taking a class pointer, called with a cast null.
TWO_CLASS_POINTERS = r"""
#include <cstdio>
struct First { int one; };
struct Second { int two; };
First *create(const First *) { First *made = new First(); made->one = 1; return made; }
Second *create(const Second *) { Second *made = new Second(); made->two = 2; return made; }
void rv()
{
   Second *made = create((Second *)0);
   printf("%d\n", made->two);
}
"""


def test_the_null_a_cast_names_is_the_argument_the_overload_is_chosen_by() -> None:
    python = translate(TWO_CLASS_POINTERS, "rv.C")
    assert "create(null_of('Second'))" in python


def test_the_overload_of_the_class_the_null_names_is_the_one_that_runs(capsys: Any) -> None:
    run_source(TWO_CLASS_POINTERS, "rv.C", dialect=ROOT)
    assert capsys.readouterr().out == "2\n"
