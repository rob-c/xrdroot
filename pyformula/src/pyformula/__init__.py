"""C-style expressions compiled once and evaluated over whole columns with NumPy.

    >>> from pyformula import compile_formula
    >>> f = compile_formula("sqrt(px*px + py*py)", ["px", "py"])
    >>> f.evaluate({"px": [3.0, 5.0], "py": [4.0, 12.0]})   # doctest: +SKIP
    array([ 5., 13.])

An expression is parsed to a small tree, its names are resolved once - so a typo
is refused at compile time and not on the first evaluation - and it is then
evaluated for a whole batch of columns at a time, with no Python loop over rows.
The language is C++'s expression grammar, C's ``<cmath>`` and ``std::``, casts by
the C type names, and the implicit loop that makes a collection in a column give
one value per element rather than one per row:

    >>> compile_formula("Sum$(pt > 30) > 2", {"pt": 1})    # doctest: +SKIP

Columns arrive in whatever shape the caller has them - NumPy arrays of one or
more dimensions, :class:`~pyformula.jagged.Jagged` rows, lists of strings, lists
of lists - and are put into one layout (:mod:`pyformula.columns`) so that indexing
and looping mean the same thing for all of them.

What a *language* puts on top of that is a host's business: the names a call may
use (:func:`pyformula.functions.register`), what an object the caller holds whole
answers (:class:`pyformula.whole.Whole`), where a refusal goes
(:func:`pyformula.errors.use_refusal`), and how these rows become an Awkward or
Arrow array (:func:`pyformula.jagged.convert_with`). None of it is here, which is
why this package imports nothing but NumPy and :mod:`pyrandom`.
"""

from __future__ import annotations

from . import errors, functions, jagged
from .binding import Specs, bind, loops
from .columns import Layout, layout
from .errors import FormulaError, Unsupported, refuse, use_refusal
from .evaluate import Evaluator, Numbers, Value
from .formula import Formula, compile_formula
from .jagged import Jagged, concatenate, convert_with, scattered, take
from .lexer import Token, tokenize
from .names import Names
from .nodes import Node
from .parser import parse
from .together import evaluate_together
from .whole import Whole

__all__ = [
    "Evaluator",
    "Formula",
    "FormulaError",
    "Jagged",
    "Layout",
    "Names",
    "Node",
    "Numbers",
    "Specs",
    "Token",
    "Unsupported",
    "Value",
    "Whole",
    "bind",
    "compile_formula",
    "concatenate",
    "convert_with",
    "errors",
    "evaluate_together",
    "functions",
    "jagged",
    "layout",
    "loops",
    "parse",
    "refuse",
    "scattered",
    "take",
    "tokenize",
    "use_refusal",
]
