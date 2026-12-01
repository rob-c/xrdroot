"""What an expression can be wrong with, in this library's exceptions.

A :class:`FormulaError` is a mistake in the expression - a syntax error, a name
no branch has, a function called with the wrong number of arguments - and is a
``ValueError``, since the text is the value that is wrong. The class itself is
:mod:`pyformula`'s, and this name is that same class rather than a subclass of
it: the engine raises it and so does the code here that reads a formula of its
own, and ``except`` on either side has to catch both.

A valid expression this library does not evaluate is refused with
:class:`~xrdroot.errors.UnsupportedFeatureError` like everything else here, and
that type is *installed* into the engine below: the engine's own refusals are
:class:`FormulaUnsupported`, which is both its ``Unsupported`` and this
library's refusal, so a caller of either sees the exception it expects.
"""

from __future__ import annotations

from pyformula import errors as _engine
from pyformula.errors import Unsupported

from ..errors import UnsupportedFeatureError

__all__ = ["FormulaError"]

#: The engine's own class, not a copy: the parser raises it and so does
#: :mod:`xrdroot.function.language`, and the two have to be the same exception.
FormulaError = _engine.FormulaError


class FormulaUnsupported(Unsupported, UnsupportedFeatureError):
    """A valid expression this library does not evaluate: it says so in a full sentence."""


_engine.use_refusal(FormulaUnsupported)
