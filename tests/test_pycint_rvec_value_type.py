"""``typename T::value_type`` of a template over ``ROOT::RVec<T>`` is the argument itself.

roottest's ``io/newstl`` fill is declared once over a container and run over ``ROOT::RVec<T>``,
``ROOT::RVec<T *>`` and ``std::vector<T>`` alike, naming its element through the parameter:
``typename T::value_type val``. Nothing in the macro declares that name - the argument of the
instantiation is the only thing that says what the element is - so the ROOT dialect answers it,
and a body that named it would otherwise be left calling a ``value_type`` nothing has.
"""

from __future__ import annotations

from pycxx.execute import run_source

from xrdroot.pycint import ROOT, translate

#: The fill of roottest's ``newstl``, reduced: an element named through the container's parameter.
A_FILL_NAMED_THROUGH_THE_PARAMETER = r"""
#include <iostream>
template <typename T>
void fillIt(const T &v)
{
   typename T::value_type val = v[0];
   std::cout << "val " << val << std::endl;
}
void rv()
{
   ROOT::RVec<int> v{7};
   fillIt(v);
}
"""


def test_the_element_of_a_template_over_an_rvec_is_the_arguments_type() -> None:
    """``fillIt``'s instance over ``ROOT::RVec<int>`` declares ``int val``, so what reads the
    element reads a number - ``int(v[0])`` - not a member of a name nothing declares."""
    python = translate(A_FILL_NAMED_THROUGH_THE_PARAMETER, "rv.C")
    assert "val = int(v[0])" in python


def test_a_template_over_an_rvec_runs_with_the_element_it_names(capsys) -> None:
    run_source(A_FILL_NAMED_THROUGH_THE_PARAMETER, "rv.C", dialect=ROOT)
    assert capsys.readouterr().out == "val 7\n"
