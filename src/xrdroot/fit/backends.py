"""The three fitting engines xrdroot is allowed to run, and nothing else.

ROOT's fitting is Minuit1 (:class:`TMinuit`, :class:`TFitter`), Minuit2
(``ROOT::Math::Minuit2Minimizer``, ``ROOT::Minuit2::*``) and Fumili
(:class:`TFumili`); xrdroot answers each with a pure-Python implementation of
its own — ``pyminuit``, ``pyminuit2`` and ``pyfumili`` — so a fit never loads a
compiled extension. Those three are the whole list, which is why this module is
a closed table rather than a plug-in point: a fourth name here would be a
decision to re-open, and ``tests/test_fit_backends.py`` fails if one appears.

Each family may be supplied by more than one importable module (``pyminuit2``
was called ``iminuit2`` while it was being written), and the first one that
imports wins. Asking for a family that is not installed is a refusal in a full
sentence naming the ``pip install`` that fixes it, never ``ImportError``: a
script that reaches a fit should be told which package to add.
"""

from __future__ import annotations

import importlib
from typing import Any

from ..errors import UnsupportedFeatureError

__all__ = ["FAMILIES", "installed", "missing", "require"]

#: family name -> ``(module names, what ROOT calls it, the pip package)``, in
#: the order the loader tries them.
FAMILIES: dict[str, tuple[tuple[str, ...], str, str]] = {
    "minuit1": (("pyminuit",), "Minuit1: TMinuit, TFitter", "pyminuit"),
    "minuit2": (("pyminuit2", "iminuit2"), "Minuit2: Minuit2Minimizer, ROOT::Minuit2", "pyminuit2"),
    "fumili": (("pyfumili", "ifumili"), "Fumili: TFumili", "pyfumili"),
}


def _first(names: tuple[str, ...]) -> Any | None:
    """The first of ``names`` that imports, or ``None`` when none of them does."""
    for name in names:
        try:
            return importlib.import_module(name)
        except ImportError:
            continue
    return None


def installed() -> tuple[str, ...]:
    """The families present in this environment, in table order."""
    return tuple(kind for kind in FAMILIES if _first(FAMILIES[kind][0]) is not None)


def missing() -> tuple[str, ...]:
    """The families absent from this environment, in table order."""
    return tuple(kind for kind in FAMILIES if _first(FAMILIES[kind][0]) is None)


def require(kind: str) -> Any:
    """The module answering ``kind``, or a refusal saying which package to install."""
    if kind not in FAMILIES:
        raise UnsupportedFeatureError(
            f"{kind!r} is not one of xrdroot's fitting engines. Its fits run on "
            f"{', '.join(sorted(FAMILIES))}, each a pure-Python implementation; "
            "ask for one of those."
        )
    names, what, package = FAMILIES[kind]
    module = _first(names)
    if module is None:
        tried = " or ".join(f"``{name}``" for name in names)
        raise UnsupportedFeatureError(
            f"this fit needs {what}, and xrdroot reaches it through {tried}, which is not "
            f"installed: pip install {package}. A fit linear in its parameters - a polN, say - "
            "is solved without it."
        )
    return module
