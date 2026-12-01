"""What an expression can be wrong with, and what it can ask for that is not done.

Two failures, and the difference matters to whatever is driving the engine.
A :class:`FormulaError` is a mistake in the text - bad syntax, a name nothing
has, a function called with the wrong number of arguments - and is a
:class:`ValueError`, since the text is the value that is wrong. An
:class:`Unsupported` is a valid expression the engine does not evaluate: not an
error in what was written, but a limit of what is here.

A host with a refusal type of its own - a language that reports unsupported
syntax its own way, a test harness that skips such a case - installs it with
:func:`use_refusal`, and every refusal the engine raises is that type instead,
still an :class:`Unsupported` by inheritance. It is installed once, at import,
before anything is compiled.
"""

from __future__ import annotations

from typing import NoReturn

__all__ = ["FormulaError", "Unsupported", "refuse", "use_refusal"]


class FormulaError(ValueError):
    """An expression that is not one: bad syntax, an unknown name, a wrong call.

    ``name`` is the name nothing has, when that is what is wrong: a caller that
    wants to report *which* piece of the text failed gets it apart from the
    sentence that says so.
    """

    def __init__(self, message: str, name: str | None = None) -> None:
        super().__init__(message)
        self.name = name


class Unsupported(NotImplementedError):
    """A valid expression the engine does not evaluate, with a sentence saying what to do."""


#: What :func:`refuse` raises: :class:`Unsupported`, or the host's refusal installed by
#: :func:`use_refusal`.
REFUSAL: type[Exception] = Unsupported


def use_refusal(kind: type[Exception]) -> None:
    """Make every refusal the engine raises ``kind``, which must be an :class:`Unsupported`."""
    global REFUSAL
    if not issubclass(kind, Unsupported):
        raise TypeError(f"{kind.__name__} is not an Unsupported, so it is not a refusal of this one")
    REFUSAL = kind


def refuse(message: str) -> NoReturn:
    """Refuse, in a full sentence, something this engine does not evaluate."""
    raise REFUSAL(message)
