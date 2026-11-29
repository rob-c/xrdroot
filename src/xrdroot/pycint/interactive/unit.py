"""Everything typed at the prompt so far, as one C++ translation unit that only grows.

Cling keeps one translation unit for a session: what each input declares is
there for every input after it. The translator reads whole units, so each
input is translated together with every input before it - which tells the
translator the type of each variable, function and class declared so far -
and of the Python that comes out only the statements that are new are run,
in a namespace that lives as long as the session. Which are new is told by
the translation's map from Python lines back to C++ ones: a statement from a
line that has run before is not run again, so ``TH1F h(...)`` makes one
histogram however many lines follow it.

Statements cling would run inside its wrapper function - ``h.Fill(1);``,
``for (...) {...}`` - go into a function of their own, which the next line
calls, as the initializer of a variable that is never used;
declarations go to the top as they are. An expression whose value is to be
printed becomes ``auto xrdroot_value_N = (expr);``, which tells both the
value and, through :func:`xrdroot.pycint.declaring.translate_declaring`, its
type; that line is never kept.

An input the translator refuses, that names something undeclared, or that
fails as it runs, is not kept either - cling rolls the transaction back -
and is reported as a :class:`Diagnostic` at the line and column typed.
"""

from __future__ import annotations

import ast
import os
import re
import types
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from ...cppstd.cells import Cell
from ...cppstd.objects import CppException, CppInvalidArgument, CppRuntimeError
from ...pycxx.errors import CxxError as CintError
from ...pycxx.errors import Refusal
from ...pycxx.runtime.namespace import DECLARED
from ..declaring import translate_declaring
from ..execute import session_dialect
from ..library.aclic import split as split_aclic
from ..library.manifest import stem_of
from .classify import Kind, kind
from .lexer import Piece, pieces
from .rerun import merged, revised

__all__ = ["Unit", "Chunk", "Diagnostic", "Origin", "FILE"]

#: What the session's translation unit is called; cling's is ``ROOT_prompt_N`` per input.
FILE = "ROOT_prompt"

#: The type spellings that are no class: printed as values, never through an address.
PLAIN = re.compile(
    r"^(?:(?:const|unsigned|signed|long|short)\s+)*"
    r"(?:bool|char|short|int|long|float|double|wchar_t|char16_t|char32_t)?$"
)

#: An expression naming an object: ``h``, ``*p``, ``a.b``, ``p->q``, ``v[0]``.
NAMED = re.compile(r"\*?[A-Za-z_][\w.:>\-\[\]]*")

#: An assignment, whose value is what it assigned to: ``a = b``, ``a += b``, not ``a == b``.
ASSIGNED = re.compile(r"(?<![=!<>])=(?!=)")

#: The string classes, which are printed by value and are never captured by address -
#: ``std::basic_string<char>`` and its traits-and-allocator spellings among them.
STRING_CLASSES = frozenset({"std::string", "TString", "std::basic_string"})


def _is_string_class(spelled: str) -> bool:
    """Is this spelling one of the string classes, a ``basic_string`` of characters too?"""
    bare = spelled.replace("const ", "").rstrip("& ").strip()
    return bare.split("::")[-1].split("<")[0] == "basic_string" or bare in STRING_CLASSES

#: Statements a line completes without its ``;``: ``delete p``, ``return e``. An ``if (x)``
#: is not one - its body is still to come - so only these are run as they stand.
BODILESS = frozenset({"delete", "return", "break", "continue", "goto", "throw", "co_return"})


@dataclass(frozen=True)
class Origin:
    """Where a line of the unit was typed: the prompt's number, the line and column there."""

    prompt: int
    line: int
    column: int
    text: str = ""


#: The exceptions a C++ ``throw`` travels in: what TRint reports of one nothing caught.
_THROWN = (CppException, CppRuntimeError, CppInvalidArgument)


class Unexpected(Exception):
    """An exception that escaped the line - a ``throw`` nothing caught - which ROOT's
    ``TRint::HandleTermInput()`` reports as its own message rather than as a compile error."""


class Diagnostic(Exception):
    """An input that did not run, as cling reports one: ``ROOT_prompt_3:1:5: error: ...``."""

    def __init__(self, where: str, why: str) -> None:
        self.where = where
        self.why = why
        #: Whether the translator refused the input, before any of it ran.
        self.translating = False
        super().__init__(f"{where}: error: {why}")


@dataclass
class Chunk:
    """The C++ lines one input adds to the unit, where each was typed, and its value line."""

    prompt: int
    lines: list[str] = field(default_factory=list)
    origins: list[Origin] = field(default_factory=list)
    #: How many of the lines are kept once the input has run: all but the value's.
    kept: int = 0
    #: The expression whose value is printed, and the name its value is caught in.
    expression: str | None = None
    capture: str = ""
    lvalue: bool = False
    #: Whether the value is caught only to be handed back - a declaration ending in ``;`` -
    #: and not printed.
    quiet: bool = False

    def add(self, text: str, origin: Origin) -> None:
        """Lines of C++ typed at ``origin``: the first at its column, the rest where their
        text starts, after their indentation."""
        for offset, line in enumerate(text.split("\n")):
            column = origin.column if offset == 0 else len(line) - len(line.lstrip()) + 1
            self.lines.append(line)
            self.origins.append(Origin(origin.prompt, origin.line + offset, column, origin.text))
        if self.expression is None:
            self.kept = len(self.lines)


@dataclass
class Outcome:
    """What running an input gave: the value and the type to print it as, if it had one."""

    value: Any = None
    spelled: str | None = None
    lvalue: bool = False
    printed: bool = False
    #: Whether the input had a value at all, printed or not: what ``root -q`` exits with.
    valued: bool = False
    #: The line cling prints instead of the general one - an enumerator's, which names both
    #: the enumeration and the enumerator: ``(E) (kB) : (unsigned int) 7``.
    text: str | None = None


def _literal_type(expression: str | None) -> str | None:
    """The type of a bare string literal, which C++ makes an array of its characters and its
    NUL - ``"hi"`` is a ``const char[3]``, which cling prints with the text."""
    text = (expression or "").strip()
    if LITERAL.fullmatch(text) is None:
        return None
    return f"const char[{len(_unescaped(text)) + 1}]"


def _unescaped(text: str) -> str:
    """A C++ string literal's own characters, its escapes read, for the length it has."""
    body, out, at = text[1:-1], [], 0
    escapes = {"n": "\n", "t": "\t", "0": "\0", "\\": "\\", '"': '"', "'": "'",
               "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v"}  # fmt: skip
    while at < len(body):
        if body[at] == "\\" and at + 1 < len(body):
            out.append(escapes.get(body[at + 1], body[at + 1]))
            at += 2
        else:
            out.append(body[at])
            at += 1
    return "".join(out)


#: A string literal as C++ writes one: its characters, each escape beside them.
LITERAL = re.compile(r'"([^"\\]|\\.)*"')

#: An enumeration declared on one line: ``enum E { kA, kB = 7 }``, its enumerators and values,
#: and whether it is a scoped one - ``enum class``, whose enumerators are ``E::kA``.
ENUMERATION = re.compile(r"\benum\s+(?:(class|struct)\s+)?(\w+)\s*\{([^}]*)\}")

#: The directives that open a conditional block, which is kept as one piece of C++.
CONDITIONALS = frozenset({"#if", "#ifdef", "#ifndef"})

#: The directives a guarded block may hold for its statements to be wrapped: an ``#else`` needs
#: the function defined in each branch, and an ``#include`` inside one is not a branch at all.
GUARDING = frozenset({"#if", "#ifdef", "#ifndef", "#else", "#endif"})


def _enumerators(line: str) -> dict[str, tuple[str, int, bool]]:
    """The enumerators ``line`` declares, each with its enumeration, its value - the last
    one's plus one, as C++ numbers them - and whether the enumeration is scoped. Both
    spellings a program may type are keys: ``kB`` and ``E::kB``."""
    found: dict[str, tuple[str, int, bool]] = {}
    for word, enum, body in ENUMERATION.findall(line):
        scoped = word in ("class", "struct")
        value = -1
        for part in body.split(","):
            name, _, given = part.partition("=")
            name = name.strip()
            if not name:
                continue
            worked = _enumerator_value(given.strip(), value + 1)
            if worked is None:  # ``= 1 << 3``: a value the prompt does not work out
                break
            value = worked
            found[name] = (enum, value, scoped)
            found[f"{enum}::{name}"] = (enum, value, scoped)
    return found


def _enumerator_value(given: str, following: int) -> int | None:
    """An enumerator's value: the number written, else the one before it plus one - or
    ``None`` when the text is an expression this prompt does not work out."""
    if not given:
        return following
    try:
        return int(given, 0)
    except ValueError:
        return None


def _conditional(lines: list[str]) -> bool:
    """Does this input open with a preprocessor conditional, ``#if 0`` and its kin?"""
    first = next((line.strip() for line in lines if line.strip()), "")
    word = first.split(" ")[0].strip()
    return word in CONDITIONALS


#: An address taken in C++ text: ``&x``, ``& x`` - but not ``&&`` and not ``&x::``.
ADDRESS_OF = re.compile(r"(?<!&)&\s*(?!&)([A-Za-z_]\w*)")


def _addressed(text: str) -> set[str]:
    """The names ``text`` takes the address of, which live in cells from then on."""
    return set(ADDRESS_OF.findall(text))


def _guarded(lines: list[str], name: str) -> str:
    """A preprocessor block as the unit takes it: the directives as typed, and the statements a
    branch guards in a function *inside that branch*, called there - so the branch still guards
    them, and ``#else`` guards the other ones.

    A block of declarations is left as typed: those belong at the top, which is where ``#if``
    already puts them. So is a branch mixing the two, and any block with a directive other than
    ``#if``/``#ifdef``/``#ifndef``/``#else``/``#endif`` in it.
    """
    return "\n".join(_with_functions(lines, name) if _wrappable(lines) else lines)


def _wrappable(lines: list[str]) -> bool:
    """Does every statement this block guards need the function that guards it? A block of
    declarations, or one mixing them with statements, is taken as typed."""
    if any(word not in GUARDING for word in _directives(lines)):
        return False
    found = [kind(piece) for piece in pieces("\n".join(_body(lines)))]
    return bool(found) and all(what.what == "statement" for what in found)


def _directives(lines: list[str]) -> list[str]:
    """The word of each directive line in the block."""
    return [line.split()[0] for line in lines if line.strip().startswith("#")]


def _body(lines: list[str]) -> list[str]:
    """The lines a directive does not govern, which are what it guards."""
    return [line for line in lines if line.strip() and not line.strip().startswith("#")]


def _with_functions(lines: list[str], name: str) -> list[str]:
    """The block, each branch's statements in a function of the branch's own and called there."""
    made: list[str] = []
    for line in lines:
        word = line.split()[0] if line.split() else ""
        if word in ("#if", "#ifdef", "#ifndef"):
            made.extend([line, f"void {name}() {{"])
        elif word == "#else":
            made.extend([*_called(name), line, f"void {name}() {{"])
        elif word == "#endif":
            made.extend([*_called(name), line])
        else:
            made.append(line)
    return made


def _called(name: str) -> list[str]:
    """The end of a branch's function and the call that runs it, inside the same branch."""
    return ["}", f"int {name}_ran = ({name}(), 0);"]


def _statement(piece: Piece, what: Kind) -> bool:
    """Is ``piece`` a statement to run in a function, rather than an expression to print?"""
    if what.what != "statement":
        return False
    return piece.end != "open" or _bodiless(piece)


def _bodiless(piece: Piece) -> bool:
    """Is this a statement C++ completes without a body - ``delete p``, ``return``?"""
    parts = piece.parts[1:] if piece.parts[:1] == ["::"] else piece.parts
    return bool(parts) and parts[0] in BODILESS


def _terminated(piece: Piece) -> Piece:
    """``piece`` with the ``;`` its line left off, which cling takes as written."""
    return replace(piece, text=piece.text + ";", end="semicolon")


class Unit:
    """The session's translation unit, its namespace, and which of its statements have run."""

    def __init__(self, directory: Path | None = None) -> None:
        self.lines: list[str] = []
        self.origins: list[Origin] = []
        #: The statements that have run, by the C++ line they came from and their order on it.
        self.done: set[tuple[str, int, int]] = set()
        self.directory = directory or Path.cwd()
        #: More directories a ``#include`` typed is looked for in: ``.I dir``'s.
        self.includes: list[Path] = []
        #: Each input kept, in order: how many lines the unit had before it, and the names it
        #: bound - what ``.undo`` takes away.
        self.history: list[tuple[int, list[str]]] = []
        self.namespace: dict[str, Any] = {"__name__": "__cint__", "__file__": FILE}
        #: Each run's source map, by the file name its Python was compiled under.
        self.maps: dict[str, dict[int, tuple[str, int]]] = {}
        self.serial = 0
        #: The names the session has taken the address of - ``&x`` in some input it ran - which
        #: live in a cell from then on, even though the line that took it is not in the unit.
        self.addressed: set[str] = set()
        #: The functions a macro ``.L`` loaded: their return and parameter types, by name, which
        #: every later translation is told about - ``sq(3)`` is a ``double`` although the text
        #: of ``f.C`` is not part of this unit.
        self.known: dict[str, tuple[str, tuple[tuple[str, bool], ...]]] = {}
        #: The names each ``.L``'d file contributed to :attr:`known`, so ``.U`` can take them back.
        self.known_files: dict[str, list[str]] = {}
        #: The type of each variable declared so far, as cling spells it, by C++ name.
        self.types: dict[str, str | None] = {}
        #: Whether an input is running: a ``ProcessLine`` it calls cannot add to the unit then.
        self.busy = False
        #: The enumerators the session has declared, by name and qualified name: the
        #: enumeration, the value, and whether that enumeration is scoped.
        self.enums: dict[str, tuple[str, int, bool]] = {}
        #: The names the input running now bound, once it has run.
        self.bound: list[str] = []
        #: The Python each statement that ran was, by key: what tells a changed one.
        self.code: dict[tuple[str, int, int], str] = {}
        self.dumps: dict[tuple[str, int, int], str] = {}
        made, _ = translate_declaring("", FILE)
        exec(compile(made.python, "<ROOT_prompt header>", "exec"), self.namespace)

    def name(self, stem: str) -> str:
        """A name no other input used: for a wrapper function, or a value's capture."""
        self.serial += 1
        return f"xrdroot_{stem}_{self.serial}"

    # -- building an input's chunk -------------------------------------------------------

    def chunk(self, prompt: int, pieces: list[Piece], typed: str, quiet: bool = True) -> Chunk:
        """The lines ``pieces`` add to the unit: declarations as they are, statements wrapped.

        With ``quiet``, the value of a last expression or declaration ending in ``;`` is
        caught too, unprinted: it is what ``ProcessLine`` hands back.
        """
        chunk = Chunk(prompt)
        lines = typed.split("\n")
        if _conditional(lines):
            # A preprocessor block is one thing: its ``#if``, the lines it guards and its
            # ``#endif`` go in as typed, in order - a statement of it wrapped in a function
            # of its own would leave the ``#if`` guarding nothing.
            origin = Origin(prompt, 1, 1, lines[0] if lines else "")
            chunk.add(_guarded(lines, self.name("guarded")), origin)
            return chunk
        group: list[Piece] = []
        pieces = _caught(chunk, pieces) if quiet else pieces
        for piece in pieces:
            what = kind(piece)
            origin = Origin(prompt, piece.line, piece.column, lines[piece.line - 1])
            if _statement(piece, what):
                group.append(_terminated(piece) if piece.end == "open" else piece)
                continue
            self._wrap(chunk, group, lines)
            if piece.end == "open":
                self._value(chunk, piece, what, origin)
            else:
                chunk.add(piece.text, origin)
        self._wrap(chunk, group, lines)
        if quiet and pieces:
            self._declared_value(chunk, pieces, origin)
        return chunk

    def _declared_value(self, chunk: Chunk, pieces: list[Piece], origin: Origin) -> None:
        """A last declaration ending in ``;`` - ``int x = 4;`` - caught, not printed: its value
        is what ``ProcessLine`` hands back, and what ``root -q`` exits with."""
        name = _declared_name(pieces[-1]) if chunk.expression is None else None
        if name is None:
            return
        chunk.expression, chunk.quiet = name, True
        chunk.capture = self.name("value")
        chunk.add(f"auto {chunk.capture} = ({name});", origin)

    def _wrap(self, chunk: Chunk, group: list[Piece], lines: list[str]) -> None:
        """Statements, in a function of their own that is then called: ``void f() {...} f();``.

        The group is emptied: its statements are in the chunk now."""
        if not group:
            return
        name = self.name("statements")
        first, last = group[0], group[-1]
        start = Origin(chunk.prompt, first.line, first.column, lines[first.line - 1])
        end_line = last.line + last.text.count("\n")
        end = Origin(chunk.prompt, end_line, 1, lines[end_line - 1])
        chunk.add(f"void {name}() {{", start)
        for piece in group:
            chunk.add(piece.text, Origin(chunk.prompt, piece.line, piece.column,
                                         lines[piece.line - 1]))  # fmt: skip
        chunk.add("}", end)
        # A call is no declaration, which is all C++ has at the top: an initializer makes it one.
        chunk.add(f"int {self.name('ran')} = ({name}(), 0);", end)
        group.clear()

    def _value(self, chunk: Chunk, piece: Piece, what: Kind, origin: Origin) -> None:
        """The last piece, typed without its ``;``: run it, and catch its value to print."""
        if what.what == "declaration":
            chunk.add(piece.text + ";", origin)
            if what.name is None:
                return
            expression = what.name
        else:
            # On one line, which is what the capture is: a comment ending a line would end it.
            expression = piece.text if "\n" not in piece.text else " ".join(piece.parts)
            chunk.lvalue = _lvalue(expression)
        chunk.expression = expression
        chunk.capture = self.name("value")
        chunk.add(f"auto {chunk.capture} = ({expression});", origin)

    # -- translating and running ---------------------------------------------------------

    def known_of(self, spec: str) -> list[str]:
        """Remember the functions the macro ``spec`` declares, and answer their names.

        ``.L f.C`` runs its macro in a translation of its own, so the functions it declares are
        names this unit's text does not hold. A later line's ``sq(3)`` reads ``double`` only
        because they are kept here: the types of the return and of each parameter, with whether
        the parameter is written through. A library - ``libFoo.so`` - has no source to read, and
        declares nothing here.
        """
        path = split_aclic(spec)[0]
        where = Path(path)
        if stem_of(path) != os.path.basename(path) or not where.is_file():
            return []
        try:
            translation, _ = translate_declaring(
                where.read_text(encoding="utf-8", errors="replace"),
                str(where), [self.directory, *self.includes], session_dialect(),
            )  # fmt: skip
        except (Refusal, OSError):
            return []
        self.known.update(translation.functions)
        self.known_files[str(where)] = sorted(translation.functions)
        return sorted(translation.functions)

    def forget_known(self, key: str) -> None:
        """``.U f.C``: the functions ``f.C`` declared are no longer declared - nor is ``sq``."""
        for name in self.known_files.pop(key, []):
            self.known.pop(name, None)

    def _translated(self, chunk: Chunk) -> tuple[Any, dict[str, tuple[str, str | None]]]:
        source = "\n".join(self.lines + chunk.lines) + "\n"
        try:
            directories = [self.directory, *self.includes]
            return translate_declaring(
                source, FILE, directories, session_dialect(), frozenset(self.addressed),
                self.known,
            )  # fmt: skip
        except Refusal as why:
            refused = self._diagnostic(chunk, why.where, why.why)
            refused.translating = True
            raise refused from None

    def outcome(self, number: int, parts: list[Piece], text: str, check: bool = True) -> Outcome:
        """Run an input, its value caught even unprinted - or, if the translator will not
        take it so, as it was typed. ``check`` is :meth:`run`'s."""
        self.addressed |= _addressed(text)
        chunk = self.chunk(number, parts, text)
        try:
            return self.run(chunk, check)
        except Diagnostic as why:
            if not (chunk.quiet and why.translating):
                raise
        return self.run(self.chunk(number, parts, text, quiet=False), check)

    def run(self, chunk: Chunk, check: bool = True) -> Outcome:
        """Run what ``chunk`` adds, keep it if it ran, and hand back its value, if any.

        With ``check``, a name nothing declares is refused before anything runs, as
        cling refuses it; without, it fails where it is used, saying what it is.
        """
        made, declared = self._translated(chunk)
        self._upgraded(made, declared)
        enums = self._enumerators_in(chunk)
        outcome = self._outcome(chunk, declared, enums)
        if outcome.valued and _by_address(outcome.spelled):
            made, declared = self._by_address(chunk, made, declared)
        selected, keys = self._new(made)
        if check:
            self._check_names(chunk, made, selected)
        self.busy = True
        try:
            self._execute(chunk, made, selected)
        finally:
            self.busy = False
        if outcome.valued:
            outcome.value = self.namespace.pop(declared[chunk.capture][0], None)
        self._keep(chunk, keys, declared)
        self.enums.update(enums)
        _export(self.namespace, declared)
        return outcome

    def _outcome(
        self, chunk: Chunk, declared: dict[str, tuple[str, str | None]], enums: dict[str, Any]
    ) -> Outcome:
        if chunk.expression is None:
            return Outcome()
        named = chunk.expression if chunk.expression in declared else chunk.capture
        spelled = _literal_type(chunk.expression) or declared.get(named, ("", None))[1]
        enumerated = self._enumerator(chunk.expression, enums, declared)
        return Outcome(spelled=spelled, lvalue=chunk.lvalue or named != chunk.capture,
                       text=enumerated,
                       printed=not chunk.quiet, valued=True)  # fmt: skip

    def _enumerator(
        self,
        expression: str | None,
        enums: dict[str, Any],
        declared: dict[str, tuple[str, str | None]],
    ) -> str | None:
        """The line cling prints for an enumerator typed alone - ``(E) (kB) : (unsigned int) 7``
        - or ``None`` when the expression is anything else. The enumeration is the one this
        input's own declaration gave it."""
        name = (expression or "").strip()
        found = enums.get(name) or self.enums.get(name)
        if found is None or name in declared:
            return None
        enum, value, scoped = found
        written = name if scoped else name.split("::")[-1]
        kind = "int" if scoped or value < 0 else "unsigned int"
        return f"({enum}) ({written}) : ({kind}) {value}"

    def _enumerators_in(self, chunk: Chunk) -> dict[str, Any]:
        """The enumerators the input itself declares, with their enumerations and values."""
        found: dict[str, Any] = {}
        for line in chunk.lines:
            found.update(_enumerators(line))
        return found

    def _by_address(self, chunk: Chunk, made: Any, declared: Any) -> tuple[Any, Any]:
        """An object held by value, caught by its address rather than copied - as cling
        prints the object itself, not a copy of it - if the translator takes that."""
        line = f"auto {chunk.capture} = ({chunk.expression});"
        index = len(chunk.lines) - 1 - chunk.lines[::-1].index(line)
        chunk.lines[index] = f"auto *{chunk.capture} = &({chunk.expression});"
        try:
            return self._translated(chunk)
        except Diagnostic:
            chunk.lines[index] = line
            return made, declared

    def _new(self, made: Any) -> tuple[list[ast.stmt], list[tuple[str, int, int]]]:
        """The top-level Python statements of ``made`` that have not run - or that ran, and
        that a later input changed (:func:`.rerun.revised`) - and their keys."""
        selected: list[ast.stmt] = []
        keys: list[tuple[str, int, int]] = []
        seen: dict[tuple[str, int], int] = {}
        self.dumps = {}
        for statement in ast.parse(made.python).body:
            key = _key(made.source_map, statement, seen)
            chosen = statement if key not in self.done else revised(statement, self.code.get(key))
            if chosen is not None:
                selected.append(chosen)
                keys.append(key)
                self.dumps[key] = ast.dump(statement)
        return selected, keys

    def _check_names(self, chunk: Chunk, made: Any, selected: list[ast.stmt]) -> None:
        """Refuse, as cling does before running anything, a name nothing declares."""
        root = self.namespace["ROOT"]
        for statement in selected:
            for node in ast.walk(statement):
                if not (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                        and node.value.id == "ROOT"):  # fmt: skip
                    continue
                if node.attr in made.parameters:  # a ``template <typename T>``'s own
                    continue
                try:
                    getattr(root, node.attr)
                except AttributeError:
                    where = made.source_map.get(node.lineno)
                    raise self._diagnostic(chunk, where, f"use of undeclared identifier "
                                           f"'{node.attr}'", node.attr) from None  # fmt: skip

    def _execute(self, chunk: Chunk, made: Any, selected: list[ast.stmt]) -> None:
        label = f"<ROOT_prompt {self.serial}>"
        self.serial += 1
        self.maps[label] = made.source_map
        code = compile(ast.Module(body=selected, type_ignores=[]), label, "exec")
        classes = {statement.name: self.namespace[statement.name] for statement in selected
                   if isinstance(statement, ast.ClassDef)
                   and isinstance(self.namespace.get(statement.name), type)}  # fmt: skip
        before = set(self.namespace)
        try:
            exec(code, self.namespace)
            merged(self.namespace, classes)
            self.bound = [name for name in self.namespace if name not in before]
        except (SystemExit, KeyboardInterrupt):
            raise
        except Exception as why:
            raise self._failed(chunk, why) from None

    def _failed(self, chunk: Chunk, why: BaseException) -> BaseException:
        """What a line's failure is reported as: a refusal at its C++ line, the ``TRint`` message
        for a ``throw`` nothing caught, or the Python error the line raised."""
        if isinstance(why, CintError):  # a line of C++ this one ran, gROOT->ProcessLine("...")
            return self._diagnostic(chunk, why.where or self._located(why), why.why)
        if isinstance(why, _THROWN):
            return Unexpected("Error in <TRint::HandleTermInput()>: Exception caught!")
        return self._diagnostic(chunk, self._located(why), f"{type(why).__name__}: {why}")

    def _located(self, why: BaseException) -> tuple[str, int] | None:
        """The C++ line ``why`` was raised at: of the innermost prompt line it went through."""
        deepest = None
        trace: types.TracebackType | None = why.__traceback__
        while trace is not None:
            mapped = self.maps.get(trace.tb_frame.f_code.co_filename)
            if mapped is not None and trace.tb_lineno in mapped:
                deepest = mapped[trace.tb_lineno]
            trace = trace.tb_next
        return deepest

    def _upgraded(self, made: Any, declared: dict[str, tuple[str, str | None]]) -> None:
        """A variable whose address a line takes lives in a cell from then on, which the
        translation of its declaration now says. The session holds the old plain value, so it is
        moved into the cell the new code expects - that is what ``&x`` hands a branch, and what a
        ``GetEntry`` writes back into."""
        for name, (py, spelled) in declared.items():
            if name.startswith("xrdroot_") or py not in self.namespace:
                continue
            held = self.namespace[py]
            if type(held).__name__ == "Cell" or f"{py} = Cell(" not in made.python:
                continue
            self.namespace[py] = Cell(held, spelled)

    def _keep(self, chunk: Chunk, keys: list[tuple[str, int, int]], declared: Any) -> None:
        self.history.append((len(self.lines), self.bound))
        self.lines.extend(chunk.lines[: chunk.kept])
        self.origins.extend(chunk.origins[: chunk.kept])
        limit = len(self.lines)
        kept = [key for key in keys if key[0] != FILE or key[1] <= limit]
        self.done.update(kept)
        self.code.update({key: self.dumps[key] for key in kept})
        self.types = {name: spelled for name, (_, spelled) in declared.items()
                      if not name.startswith("xrdroot_")}  # fmt: skip

    def undo(self, count: int) -> None:
        """``.undo n``: the last ``n`` inputs taken out of the unit, as cling unloads their
        transactions - what they declared gone, an object they made destroyed."""
        for _ in range(min(count, len(self.history))):
            start, names = self.history.pop()
            del self.lines[start:], self.origins[start:]
            gone = {key for key in self.done if key[0] == FILE and key[1] > start}
            self.done -= gone
            for key in gone:
                self.code.pop(key, None)
            for name in reversed(names):
                _destroyed(self.namespace.pop(name, None))
                DECLARED.pop(name, None)

    # -- reporting -----------------------------------------------------------------------

    def _diagnostic(
        self, chunk: Chunk, where: Any, why: str, named: str | None = None
    ) -> Diagnostic:
        """``why`` placed as cling places it: ``ROOT_prompt_N:line:column``."""
        file, line = (where.file, where.line) if hasattr(where, "file") else (where or ("", 0))
        origins = self.origins + chunk.origins
        if file != FILE or not 0 < line <= len(origins):
            return Diagnostic(f"{file}:{line}:1" if file else f"ROOT_prompt_{chunk.prompt}:1:1",
                              why)  # fmt: skip
        origin = origins[line - 1]
        column = origin.column
        if named is not None:
            found = re.search(rf"\b{re.escape(named)}\b", origin.text)
            column = found.start() + 1 if found else column
        return Diagnostic(f"ROOT_prompt_{origin.prompt}:{origin.line}:{column}", why)


#: The words a statement that is no expression starts with: its value is nothing.
CONTROL = frozenset(
    "if for while do switch try return break continue goto throw delete case default else "
    "co_return co_yield".split()
)


def _expression(piece: Piece) -> bool:
    """Whether ``piece`` is an expression statement ending in ``;``, such as ``h.Fill(1);``."""
    first = piece.parts[0] if piece.parts else ""
    return (piece.end == "semicolon" and kind(piece).what == "statement"
            and first not in CONTROL and first not in ("{", ";"))  # fmt: skip


def _declared_name(piece: Piece) -> str | None:
    """The variable a declaration ending in ``;`` declares - but not an array, whose value
    is its address: nothing ``root -q`` exits with but 255."""
    found = kind(piece)
    if piece.end != "semicolon" or found.what != "declaration" or found.name is None:
        return None
    after = piece.parts.index(found.name) + 1
    return None if piece.parts[after : after + 1] == ["["] else found.name


def _caught(chunk: Chunk, pieces: list[Piece]) -> list[Piece]:
    """``pieces``, a last expression statement among them without its ``;``, so its value
    is caught: unprinted, for the chunk is then ``quiet``."""
    if not pieces or not _expression(pieces[-1]):
        return pieces
    chunk.quiet = True
    return [*pieces[:-1], _opened(pieces[-1])]


def _opened(piece: Piece) -> Piece:
    """``piece`` without its ``;``: an expression whose value is caught."""
    text = piece.text.rstrip()
    return replace(piece, text=text[:-1].rstrip(), end="open", parts=piece.parts[:-1])


def _export(namespace: dict[str, Any], declared: dict[str, tuple[str, str | None]]) -> None:
    """What the unit has declared, where a macro run later looks for the names it does not
    declare itself: cling's macros see the prompt's variables, functions and classes.

    A variable is handed over as it is now - an object is that object, a number its value.
    """
    names = {name: namespace[python] for name, (python, _) in declared.items()
             if not name.startswith("xrdroot_") and python in namespace}  # fmt: skip
    names.update({name: value for name, value in namespace.items()
                  if getattr(value, "__module__", None) == "__cint__"
                  and not name.startswith("xrdroot_")})  # fmt: skip
    DECLARED.update({name: value.value if isinstance(value, Cell) else value
                     for name, value in names.items()})  # fmt: skip


def _destroyed(value: Any) -> None:
    """An object a program made, its destructor run - when its class has one."""
    destruct = getattr(value, "_destruct", None)
    if callable(destruct) and not isinstance(value, type):
        destruct()


def _key(
    source_map: dict[int, tuple[str, int]], statement: ast.stmt, seen: dict[tuple[str, int], int]
) -> tuple[str, int, int]:
    """A statement's key: the C++ line it came from, and how many came from that line before
    it - or, from no line, its Python."""
    where = _first_mapped(source_map, statement)
    if where is None:
        return ("", hash(ast.dump(statement)), 0)
    count = seen[where] = seen.get(where, -1) + 1
    return (where[0], where[1], count)


def _first_mapped(source_map: dict[int, tuple[str, int]], statement: ast.stmt) -> Any:
    end = statement.end_lineno or statement.lineno
    for line in range(statement.lineno, end + 1):
        if line in source_map:
            return source_map[line]
    return None


def _lvalue(expression: str) -> bool:
    """Whether the expression names an object, as ``h``, ``*p``, ``a.b`` and ``a = b`` do."""
    text = expression.strip()
    named = bool(NAMED.fullmatch(text)) and not text.endswith(")")
    return named or bool(ASSIGNED.search(text))


def _by_address(spelled: str | None) -> bool:
    """Whether a value of this type is an object to catch by its address, not a copy."""
    if spelled is None or spelled.endswith("*") or "[" in spelled:
        return False
    return not PLAIN.match(spelled) and not _is_string_class(spelled)
