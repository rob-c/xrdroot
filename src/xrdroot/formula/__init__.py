"""ROOT's ``TTree::Draw`` expressions, evaluated over whole columns with NumPy.

    >>> from xrdroot.formula import compile_formula
    >>> f = compile_formula("Sum$(jet_pt > 30)", tree.keys())    # doctest: +SKIP
    >>> f.evaluate(tree.arrays(f.branches))

The language is ``TTreeFormula``'s: C++ arithmetic over branch names, with
``TMath`` and ``<cmath>``, ROOT's special names - ``Entry$``, ``Sum$``,
``Alt$`` and the rest - and its implicit loop, in which a branch that is a
collection makes the expression one value per element rather than per entry.
The loop follows ROOT's documented rule: dimensions without an index are
matched left to right across branches and run to the shortest of them.

Everything under that is :mod:`pyformula`'s: the lexer, the parser, the
binding of dimensions to the loop, the evaluator and the layout columns arrive
in. What is here is ROOT's dialect on top of it - ``TMath::`` and its
densities, ROOT's typedefs as casts, the functions a session registers, the
objects the reader holds whole, and the refusal type - and the parts of the
job that are about a tree rather than an expression
(:mod:`.select`, :mod:`.objects`).

:func:`compile_formula` parses and resolves the names, and a
:class:`Formula` evaluates, for a batch of columns at a time, without a
Python loop over entries.
"""

from __future__ import annotations

from . import (
    binding,
    columns,
    errors,
    evaluate,
    functions,
    lexer,
    loops,
    names,
    nodes,
    ops,
    parser,
    together,
)

#: Importing these installs the dialect: the refusal type, the ``TMath::`` spellings, and
#: the resolver for the functions a session registers. Every wrapper module is imported
#: here too, so that the whole of this package's surface is one import away.
from .errors import FormulaError
from .formula import Formula, compile_formula

__all__ = [
    "Formula",
    "FormulaError",
    "binding",
    "columns",
    "compile_formula",
    "errors",
    "evaluate",
    "functions",
    "lexer",
    "loops",
    "names",
    "nodes",
    "ops",
    "parser",
    "together",
]
