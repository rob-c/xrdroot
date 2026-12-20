"""A frame's string expression that is more C++ than an expression: translated, then called.

xrdroot's frame evaluates a string - ``"pt * pt"``, ``"Sum(jet_pt > 30)"`` -
over whole batches; ROOT compiles it as the body of a C++ function of the
columns it names, so a string may also call ``gRandom->Gaus()``, a
function a script declared, or be statements ending in a ``return``. What
the batch evaluator refuses is made that function here: the columns the
text names become its parameters, of their C++ types, the text its body,
and :mod:`xrdroot.pycint` translates it. Pure array construction and simple
reductions reuse the batch evaluator; other bodies are called once per
entry. Nullary random defines retain their shared generator's entry order.
"""

from __future__ import annotations

import re
from typing import Any

from ... import plugins
from ...errors import UnsupportedFeatureError
from ...rdf.asked import asked

__all__ = ["JIT_METHODS", "jitted", "retried", "sampled", "translatable"]

#: The frame methods whose string a translation stands in for: where the string is.
#: ``Vary``'s strings are read where its other arguments are (see :mod:`.vary`).
JIT_METHODS = {"Filter": 0, "Define": 1, "Redefine": 1}


def _references(frame: Any, text: str) -> list[tuple[int, int, str]]:
    """Resolve the longest column prefix, leaving member calls and literals intact."""
    from ...pycxx.tokens import PATTERN

    skip = ("space", "newline", "comment")
    tokens = [m for m in PATTERN.finditer(text) if m.lastgroup not in skip]
    found = []
    for at, token in enumerate(tokens):
        if token.lastgroup != "id" or (at and tokens[at - 1][0] in (".", "->", "::")):
            continue
        name, end = _path(frame, tokens, at)
        if name:
            found.append((token.start(), tokens[end].end(), name))
    return found


def _path(frame: Any, tokens: list[re.Match[str]], at: int) -> tuple[str, int]:
    name = tokens[at][0]
    while at + 2 < len(tokens) and tokens[at + 1][0] == ".":
        name += "." + tokens[at + 2][0]
        at += 2
    while name and not frame.HasColumn(name):
        name = name.rpartition(".")[0]
        at -= 2
    return name, at


def _parameters(frame: Any, text: str) -> tuple[list[str], str, str]:
    """A dotted leaf needs a legal C++ parameter distinct from every user's identifier."""
    refs = _references(frame, text)
    used = asked(name for _, _, name in refs)
    prefix = "rdf_col_"
    while prefix in text:
        prefix += "_"
    names = {name: f"{prefix}{i}" if "." in name else name for i, name in enumerate(used)}
    for start, stop, name in reversed(refs):
        text = text[:start] + names[name] + text[stop:]
    parameters = ", ".join(f"{_argument_type(frame, n)} {names[n]}" for n in used)
    return used, parameters, text


def translatable(why: Exception) -> bool:
    """Is ``why`` the batch evaluator refusing C++, which a translation could still run?"""
    from ...formula.errors import FormulaError

    return isinstance(why, (FormulaError, UnsupportedFeatureError))


def _body(text: str) -> str:
    """The function's body: statements as they are - the last one ended, as ROOT ends it -
    or an expression, returned."""
    stated = text.strip()
    if not re.search(r"\breturn\b", stated):
        return f"return {stated};"
    return stated if stated.endswith((";", "}")) else stated + ";"


def _argument_type(frame: Any, name: str) -> str:
    from .readers import ntuple_column_type

    kind = str(frame.GetColumnType(name))
    return ntuple_column_type(kind) if frame._graph.source.data_source == "RNTupleDS" else kind


def jitted(frame: Any, text: str) -> tuple[Any, list[str]]:
    """The C++ ``text`` as a function of the frame's columns it names, and those columns."""
    from .batched import compiled

    run_source = plugins.require("interpreter.run_source")

    used, parameters, expression = _parameters(frame, text)
    source = f"auto rdf_jitted({parameters}) {{\n{_body(expression)}\n}}\n"
    try:
        made = run_source(source, "<RDataFrame>", call=False, kept=False)
    except Exception as why:
        raise UnsupportedFeatureError(
            f"the RDataFrame expression {text!r} is not supported: xrdroot's frame could not "
            f"evaluate it a batch at a time, and as a C++ function of its columns it failed "
            f"too - {why}") from why
    function = made["rdf_jitted"]
    batched = compiled(source, used, function)
    return (batched, batched.columns) if batched is not None else (function, used)


def sampled(text: str) -> Any:
    """``DefinePerSample``'s string as ROOT compiles it: the body of a C++ function of the
    slot and of the sample's information, under the names ROOT gives the two."""
    run_source = plugins.require("interpreter.run_source")
    source = (
        "auto rdf_per_sample(unsigned int rdfslot_, "
        f"const ROOT::RDF::RSampleInfo &rdfsampleinfo_) {{\n{_body(text)}\n}}\n"
    )
    try:
        made = run_source(source, "<RDataFrame>", call=False, kept=False)
    except Exception as why:
        raise UnsupportedFeatureError(
            f"the DefinePerSample expression {text!r} is not supported: as a C++ function "
            f"of rdfslot_ and rdfsampleinfo_ it could not be translated - {why}"
        ) from why
    return made["rdf_per_sample"]


def retried(name: str, frame: Any, given: list[Any], why: Exception) -> list[Any] | None:
    """The method's arguments with its string made a translated function of its columns -
    or ``None`` when the method, the string or the refusal is not one a translation helps."""
    at = JIT_METHODS.get(name)
    if at is None or at >= len(given) or not isinstance(given[at], str) or not translatable(why):
        return None
    function, used = jitted(frame, given[at])
    return _applied(name, given, at, function, used)


def _applied(name: str, given: list[Any], at: int, function: Any, used: list[str]) -> list[Any]:
    """Retain nullary random defines; other functions receive their columns in batches."""
    from .entrywise import ENTRY, entrywise

    if name in ("Define", "Redefine") and getattr(function, "_rdf_nullary", False):
        return [*given[:at], function, []]
    made = getattr(function, "batched", None) or entrywise(function, counted=not used)
    if not used:
        made._rdf_sample_fn = function  # type: ignore[union-attr]
    if name == "Filter":  # Filter(expression, name): a function's columns come before its name
        return [made, used or [ENTRY], *given[at + 1:at + 2]]
    return [*given[:at], made, used or [ENTRY]]
