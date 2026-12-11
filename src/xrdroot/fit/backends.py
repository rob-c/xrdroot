"""The pure-Python fitting engines xrdroot may run, and nothing else.

ROOT's fitters are three families - Minuit1 (``TMinuit``, ``TFitter``), Minuit2
(``ROOT::Math::Minuit2Minimizer``, ``ROOT::Minuit2::*``) and Fumili
(``TFumili``) - and xrdroot answers each with a pure-Python implementation, so a
fit never loads a compiled extension. Only the Minuit2 answer exists today; the
table lists what may be *reached*, not what is wished for, so a family appears
here only once its module is in the tree. ``minuit1`` is not here: there is no
Minuit1 module, and a family that is listed before it exists makes :func:`missing`
report an engine nobody can install and every refusal read as if the whole
programme were broken.

A family may be supplied by more than one importable module (``pyminuit.minuit2`` was
called ``iminuit2`` while it was being written), and the first one that imports
wins. Asking for a family the table does not carry, or that is not installed, is
a refusal in a full sentence naming the ``pip install`` that fixes it, never
``ImportError``: a script that reaches a fit should be told which package to
add.
"""

from __future__ import annotations

import importlib
from typing import Any

from ..errors import UnsupportedFeatureError

__all__ = ["FAMILIES", "installed", "missing", "require"]

#: family name -> ``(module names, what ROOT calls it, the pip package)``, in
#: the order the loader tries them. Only families whose module exists appear.
FAMILIES: dict[str, tuple[tuple[str, ...], str, str]] = {
    "minuit2": (
        ("pyminuit.minuit2", "iminuit2"),
        "Minuit2: Minuit2Minimizer, ROOT::Minuit2",
        "pyminuit",
    ),
    "fumili": (("pyminuit.fumili",), "Fumili: TFumili", "pyminuit"),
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
            f"{kind!r} is not a fitting engine xrdroot has. Its fits run on "
            f"{', '.join(sorted(FAMILIES))}, a pure-Python implementation; "
            "ask for that family."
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
