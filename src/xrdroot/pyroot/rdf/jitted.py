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

import numpy as np

from ... import plugins
from ...errors import UnsupportedFeatureError
from ...pycxx import nodes as cxx
from ...rdf.asked import asked

__all__ = ["JIT_METHODS", "early", "expanded", "holds_objects", "jitted", "leaf_paths",
           "refused_assignment", "refused_undictionaried", "retried", "sampled",
           "translatable"]  # fmt: skip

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

#: An identifier token in a C++ string expression.
NAME = re.compile(r"\b[A-Za-z_]\w*\b")

#: A name assigned to: ``name = …`` and not the ``name ==``, ``name <=``, ``name +=`` of a
#: comparison or a compound assignment, neither of which overwrites the name.
ASSIGNMENT = re.compile(r"(?<![\w.>])(?<!::)([A-Za-z_]\w*)\s*=(?!=)")

#: A name with the members C++ reaches through it: ``alias.fCoordinates.fX``. ROOT expands
#: one to the branch's own column, which is a column of the frame already.
MEMBER_PATH = re.compile(r"(?<![\w.>])(?<!::)[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+")

#: ROOT's sentence for an expression its jit cannot compile, which every refusal of one ends
#: with (``RDFInternal::Jit``, thrown as a ``std::runtime_error``).
NOT_COMPILED = (
    "RDataFrame: An error occurred during just-in-time compilation. The lines above might "
    "indicate the cause of the crash\n All RDF objects that have not run an event loop yet "
    "should be considered in an invalid state."
)

#: ``#var`` in a jitted expression: ROOT's spelling of the column counting a collection's
#: elements, which is ``R_rdf_sizeof_var`` - no C++ expression holds a ``#``.
SHORT_NAME = re.compile(r"#([A-Za-z_]\w*)")


def translatable(why: Exception) -> bool:
    """Is ``why`` the batch evaluator refusing C++, which a translation could still run?"""
    from ...formula.errors import FormulaError

    return isinstance(why, (FormulaError, UnsupportedFeatureError))


#: A C++ comment's last line: everything after ``//`` is not code.
COMMENT = re.compile(r"//.*$")


def _ended(stated: str, ending: str) -> str:
    """``stated`` ended - on a line of its own when it ends in a ``//`` comment, which would
    otherwise take the ending with it: ROOT writes the closing brace of the function it
    compiles on a line of its own, so ``Define("y", "4.0 // with a comment")`` compiles
    there, and here."""
    last = stated.rsplit("\n", 1)[-1]
    return f"{stated}\n{ending}" if COMMENT.search(last) else f"{stated}{ending}"


def _body(text: str) -> str:
    """The function's body: statements as they are - the last one ended, as ROOT ends it -
    or an expression, returned."""
    stated = text.strip()
    if not re.search(r"\breturn\b", stated):
        return _ended(f"return {stated}", ";")
    return stated if stated.endswith((";", "}")) else _ended(stated, ";")


def _argument_type(frame: Any, name: str) -> str:
    from .readers import ntuple_column_type

    kind = str(frame.GetColumnType(name))
    return ntuple_column_type(kind) if frame._graph.source.data_source == "RNTupleDS" else kind


def _expand_short_names(frame: Any, text: str) -> str:
    """``text`` with ``#var`` written out as the column a data source counts collections in.

    ROOT's frame resolves ``#jets`` to ``R_rdf_sizeof_jets`` before it compiles an
    expression, so ``Define("n", "#jets")`` is a function of the counting column.
    """
    return SHORT_NAME.sub(
        lambda found: (f"R_rdf_sizeof_{found.group(1)}"
                       if frame.HasColumn(f"R_rdf_sizeof_{found.group(1)}")
                       else found.group(0)),
        text)


def _sole_call(statements: list[Any]) -> Any | None:
    """The one call a single-statement body hands back, or ``None`` for any other shape."""
    if len(statements) != 1 or not isinstance(statements[0], cxx.Return):
        return None
    call = statements[0].value
    if not isinstance(call, cxx.Call) or not isinstance(call.func, cxx.Name):
        return None
    return call


def _constructed_type(call: Any) -> str | None:
    """The type a template call constructs, as ROOT spells it: ``ROOT::RVec<float>({1, 2, 3})``
    answers a column of ``ROOT::VecOps::RVec<float>``, whose full name ROOT's own register has.
    """
    from ...cppstd import typenames
    from ...pycxx.emit_names import type_text

    if not call.func.targs:
        return None
    name = str(call.func.text)
    if name in ("RVec", "ROOT::RVec"):
        name = "ROOT::VecOps::RVec"
    arguments = ", ".join(type_text(argument) for argument in call.func.targs)
    spelled = f"{name}<{arguments}>".replace("ROOT::RVec<", "ROOT::VecOps::RVec<")
    return typenames.short_type(spelled, typenames.DROP_STD)


def _carried(source: str, namespace: dict[str, Any]) -> str | None:
    """The C++ type an ``auto`` function answers with, where its whole body hands back one
    call to a function the session declared, whose return type the translation kept beside it,
    or a template construction whose argument spells the type it makes.

    C++ deduces the ``auto`` from the call's return type, and a column of it is then of
    the type ROOT's own compilation would have written - not of what an empty probe can
    tell of the values, which is nothing: a translated ``int`` helper that a frame's
    string defines from would else be a column of ``double``, and an index one column
    over is an integer in ROOT however it is read here.
    """
    from ...cppstd import typenames
    from ...pycxx.dialect import using
    from ...pycxx.parse_decl import parse
    from ...pycxx.tokens import tokenize

    try:
        with using(plugins.require("interpreter.dialect")()):
            function = parse(tokenize(source)).decls[0]
    except Exception:  # a body that will not parse carries nothing
        return None
    assert isinstance(function, cxx.Function) and function.body is not None
    call = _sole_call(function.body.body)
    if call is None:
        return None
    found = namespace.get("ROOT")
    declared = getattr(found, str(call.func.text), None) if found is not None else None
    declared = getattr(declared, "__cxx_returns__", None)
    if declared is None:
        return _constructed_type(call)
    return typenames.short_type(str(declared), typenames.DROP_STD)


def jitted(frame: Any, text: str) -> tuple[Any, list[str]]:
    """The C++ ``text`` as a function of the frame's columns it names, and those columns."""
    from .batched import compiled

    run_source = plugins.require("interpreter.run_source")
    stated = text
    text = _expand_short_names(frame, text)

    spelling, _renamed = expanded(frame, text)
    used, parameters, expression = _parameters(frame, spelling)
    source = f"auto rdf_jitted({parameters}) {{\n{_body(expression)}\n}}\n"
    try:
        made = run_source(source, "<RDataFrame>", call=False, kept=False)
    except Exception as why:
        raise UnsupportedFeatureError(
            f"the RDataFrame expression {stated!r} is not supported: xrdroot's frame could not "
            f"evaluate it a batch at a time, and as a C++ function of its columns it failed "
            f"too - {why}") from why
    function = made["rdf_jitted"]
    carried = _carried(source, function.__globals__)
    batched = compiled(source, used, function, carried)
    if batched is not None:
        return (batched, batched.columns)
    if carried is not None:
        function._rdf_return_type = carried
    return (function, used)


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


def holds_objects(frame: Any, text: str) -> bool:
    """Does ``text`` name a column of a class object, which a batch expression cannot compute?

    The batch evaluator computes with numbers, ``std::string``s and collections of them. A
    column of a class - a ``TVector3`` branch, an object a macro's own class defines - is the
    compiled function's parameter in ROOT, and ``a.X()`` there is a member access: xrdroot's
    evaluator meets such a column only when the loop asks it for a batch, so the function is
    made when the booking is made instead.
    """
    from ...cppstd.containers import string as StdString
    from ..stl import _Container, element_type

    for name in asked(n for n in NAME.findall(text) if frame.HasColumn(n)):
        kind = str(frame.GetColumnType(name))
        try:
            found = element_type(kind)
        except TypeError:
            # A collection of a class no container here holds - an ``RVec`` of four-vectors,
            # which ROOT's reader gives and only a member expression of it can be computed:
            # that is the member expansion's to answer, not this translation's, so the string
            # is left to the evaluator, whose refusal names the expression.
            return False
        computable = (
            isinstance(found, np.dtype) or found is bool or found is StdString
            or (isinstance(found, type) and issubclass(found, _Container))
        )  # fmt: skip
        if not computable:
            return True
    return False


def early(name: str, frame: Any, given: list[Any]) -> list[Any]:
    """The method's arguments with its string translated now, if it names a column of objects.

    :func:`retried` translates a string the batch evaluator refused *at the booking*; this is
    the one refusal that comes too late for that, since a Define or Filter of objects runs no
    loop of its own. A translation that fails leaves the arguments as they were, so the
    evaluator's own refusal - with both reasons - is still the one a macro hears.
    """
    at = JIT_METHODS.get(name)
    if at is None or at >= len(given) or not isinstance(given[at], str):
        return given
    spelt = leaf_paths(frame, given[at])
    if spelt != given[at]:
        # ``branch.leaf`` is the column of that leaf: ROOT's own rewrite, before it compiles
        given = [*given[:at], spelt, *given[at + 1 :]]
    if not holds_objects(frame, given[at]):
        return given
    try:
        function, used = jitted(frame, given[at])
    except UnsupportedFeatureError:
        return given
    return _applied(name, given, at, function, used)


def _two_part_id(tokens: list[re.Match[str]], at: int) -> tuple[str, str] | None:
    """Return ``(head, leaf)`` if ``tokens[at]`` starts an isolated ``head.leaf`` pair."""
    if tokens[at].lastgroup != "id" or (at and tokens[at - 1][0] in (".", "->", "::")):
        return None
    if at + 2 >= len(tokens) or tokens[at + 1][0] != "." or tokens[at + 2].lastgroup != "id":
        return None
    if at + 3 < len(tokens) and tokens[at + 3][0] == ".":
        return None
    return tokens[at][0], tokens[at + 2][0]


def _is_sole_leaf(frame: Any, head: str, leaf_name: str) -> bool:
    """Whether ``head`` is a single-leaf branch whose sole leaf is ``leaf_name``."""
    from .frame import _source_branch

    if not frame.HasColumn(head):
        return False
    node = getattr(frame, "_columns", {}).get(head)
    branch = _source_branch(frame._graph, node)
    leaves: Any = getattr(getattr(branch, "record", None), "leaves", ())
    return len(leaves) == 1 and str(leaves[0].name) == leaf_name


def leaf_paths(frame: Any, text: str) -> str:
    """``text`` with ``branch.leaf`` spelt as the column that leaf is read by.

    ROOT finds a leaf by ``TBranch::FindLeaf``, which takes the branch's name and the leaf's
    own, and RDataFrame hands a compiled expression the *column* of that leaf: the values
    of ``Branch("s", &s, "a/I")`` are the column ``s``, so ``Define("res", "s.a")`` is
    ``Define("res", "s")`` there - measured on the 6.40.04 oracle. A branch of several
    leaves already names each of its columns ``branch.leaf``, so only a path whose leaf is
    alone on its branch is rewritten; any other is left for the translator to refuse.
    """
    from ...pycxx.tokens import PATTERN

    skip = ("space", "newline", "comment")
    tokens = [m for m in PATTERN.finditer(text) if m.lastgroup not in skip]
    edits: list[tuple[int, int, str]] = []
    for at, token in enumerate(tokens):
        pair = _two_part_id(tokens, at)
        if pair is not None and _is_sole_leaf(frame, *pair):
            edits.append((token.start(), tokens[at + 2].end(), pair[0]))
    for start, stop, head in reversed(edits):
        text = text[:start] + head + text[stop:]
    return text


def expanded(frame: Any, text: str) -> tuple[str, dict[str, str]]:
    """``text`` with an object's members spelt as the columns ROOT reads them from, and which
    column each object's own name became.

    A tree holds a ``std::vector<ROOT::Math::XYZTVector>`` as one branch per coordinate, so
    ``topbranch.fCoordinates.fX`` is a column of its own, and ROOT rewrites a member path of
    the object - through an ``Alias`` of it too - to that column before it compiles anything
    (``RDFInterfaceUtils.cxx``'s expansion, ROOT-11207): the compiled function's parameter is
    the coordinate's ``RVec``, not the vector of vectors. A path that names no column of the
    frame is left as it is, for the translator or the evaluator to refuse, and so is an object
    the expression also names whole - one function cannot take both.
    """
    from .frame import _source_branch

    bare = set(NAME.findall(MEMBER_PATH.sub(" ", text)))
    renamed: dict[str, str] = {}

    def spelled(match: re.Match[str]) -> str:
        parts = match.group(0).split(".")
        head = parts[0]
        if head in bare or not frame.HasColumn(head):
            return match.group(0)
        node = getattr(frame, "_columns", {}).get(head)
        if node is None:
            return match.group(0)
        base = str(getattr(_source_branch(frame._graph, node), "name", head))
        # The longest run of members that names a column beside the object: ``.size()``, which
        # is no member of it, is left after the column the path was spelt as.
        for cut in range(len(parts) - 1, 0, -1):
            under = ".".join([base, *parts[1 : 1 + cut]])
            if frame.HasColumn(under):
                renamed[head] = under
                return ".".join([under, *parts[1 + cut :]])
        return match.group(0)

    return MEMBER_PATH.sub(spelled, text), renamed


def refused_assignment(frame: Any, name: str, given: list[Any]) -> None:
    """Refuse a string expression that assigns to one of its columns, as ROOT's jit does.

    ROOT compiles ``Filter("x = 42")`` as a function whose parameters are the columns it
    names, and a column is a ``T const &`` there: an assignment to one is a compile error,
    which ROOT reports as a failed just-in-time compilation. xrdroot evaluates the text with
    Python, where an assignment is no error at all, so the refusal is made here, of the
    column the expression would write.
    """
    at = JIT_METHODS.get(name)
    if at is None or at >= len(given) or not isinstance(given[at], str):
        return
    assigned = [n for n in ASSIGNMENT.findall(given[at]) if frame.HasColumn(n)]
    if not assigned:
        return
    raise RuntimeError(
        f"RDataFrame: {given[at]!r} assigns to the column {assigned[0]!r}, which a "
        f"just-in-time-compiled expression reads as a parameter of a 'const' type, so C++ "
        f"cannot compile it. {NOT_COMPILED}"
    )


def refused_undictionaried(frame: Any, name: str, given: list[Any]) -> None:
    """Refuse a string expression over a column whose class no dictionary describes.

    ROOT compiles a string as a function of the columns it names, so their types must be
    ones the interpreter knows: a column a ``Define`` made of a class the program's own source
    declared has no dictionary, and ROOT refuses the compilation in
    ``GetValidatedArgTypes``' sentence rather than trying it.
    """
    from .frame import NO_JIT_TYPE, _undictionaried

    at = JIT_METHODS.get(name)
    if at is None or at >= len(given) or not isinstance(given[at], str):
        return
    named = asked(n for n in NAME.findall(given[at]) if frame.HasColumn(n))
    for column in named:
        symbol = _undictionaried(frame, column)
        if symbol is not None:  # ROOT spells the call by the method a macro wrote
            raise RuntimeError(NO_JIT_TYPE % (column, symbol, name))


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
