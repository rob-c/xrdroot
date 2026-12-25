"""A ``typedef`` of a function type, and a ``friend`` that names its template's arguments.

ROOT's own headers write both, and the translator read each as a declaration that had
lost its ``;``: ``typedef const BaseInfoBase* init_func_t();`` in
``roottest/cling/staticinit/ROOT-7775`` and ``friend vec2 operator + <> (...)`` in
``roottest/cling/dict/algebra3``. What a macro gets from them here is the call through
the pointer and the comparison through the friend.
"""

from __future__ import annotations

from typing import Any

from pycxx.execute import run_source

from xrdroot.pycint import ROOT

#: A member typedef naming a function type, and a pointer to one calling the function.
FUNCTION_TYPE = r"""
#include <iostream>
struct Holder {
    typedef int init_func_t();
};
int three() { return 3; }
void rv()
{
    Holder::init_func_t *f = three;
    std::cout << f() << std::endl;
}
"""

#: A friend that names the namespace-scope template with its own argument written.
FRIEND_OPERATOR = r"""
#include <iostream>
template <class T> class Box {
public:
    Box(T v) : fValue(v) {}
    T fValue;
    friend bool operator< <T>(const Box<T> & a, const Box<T> & b);
};
template <class T> bool operator< (const Box<T> & a, const Box<T> & b)
{
    return a.fValue < b.fValue;
}
void rv()
{
    Box<int> small(1);
    Box<int> large(2);
    std::cout << (small < large) << std::endl;
}
"""


def test_the_parameters_after_a_typedef_s_name_are_the_type_s_not_a_declaration_s(
    capsys: Any,
) -> None:
    run_source(FUNCTION_TYPE, "rv.C", dialect=ROOT)
    assert capsys.readouterr().out == "3\n"


def test_a_friend_names_its_template_arguments_after_the_operator_it_calls(capsys: Any) -> None:
    run_source(FRIEND_OPERATOR, "rv.C", dialect=ROOT)
    assert capsys.readouterr().out == "1\n"
