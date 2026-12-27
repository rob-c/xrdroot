"""Running a macro as ROOT does: ``root file.C``, ``.x file.C(args)``, ``gROOT->ProcessLine``.

A macro is translated in the ROOT dialect (or its translation found in the
cache), the Python run, and then the function named like the file called
with the arguments ``.x`` gave it - ``hsimple.C`` runs ``hsimple()``; an
unnamed ``{ ... }`` macro's block is that function. ``file.C+`` (ACLiC,
compile first) builds the macro's library, ``file_C.xrdlib``, loads it and
calls the same function from it (:mod:`.library.aclic`); ``.L libFoo.so``
loads a library. Libraries a macro names with ``R__LOAD_LIBRARY(Foo)`` or
``#pragma cling load("libFoo")`` are loaded before it is translated, as
cling loads them when it reads the line. What the macro raises as it runs is
raised again as a :class:`MacroError` at the C++ line it happened on. The
running itself is :mod:`xrdroot.pycxx.execute`'s; this is ROOT's face on it.
"""

from __future__ import annotations

import hashlib
import os
import re
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..errors import MissingMacroError
from ..pycxx import execute as _cxx
from ..pycxx.dialect import using
from ..pycxx.errors import MacroError, NothingToRun, Refusal
from ..pycxx.runtime.namespace import DECLARED
from ..pycxx.runtime.objects import static_storage
from ..pycxx.translation import translation
from ..pycxx.variables import SESSION
from .declaring import declared_aliases
from .dialect import ROOT as DIALECT
from .library import aclic
from .library import loading as libraries
from .runtime import ROOT
from .runtime.application import PROGRAM, named

__all__ = [
    "run",
    "run_and_quit",
    "run_program",
    "run_source",
    "load",
    "process_line",
    "split_call",
    "called",
    "exists",
    "define",
    "session_dialect",
    "arguments",
    "current_macro",
    "running",
    "MACROS",
    "EXTENSIONS",
    "MacroError",
    "Refusal",
]

#: The file extensions of a C++ macro.
EXTENSIONS = (".C", ".c", ".cxx", ".cpp", ".cc", ".h", ".hxx")

#: The macros the interpreter is running, innermost last - cling's ``fMacroNameStack``, which
#: ``gInterpreter->GetCurrentMacroName()`` reads back. A macro that runs another with ``.x``
#: sees its own name again once the inner one returns, as ROOT's stack does.
MACROS: list[str] = []


def global_data_member(name: str) -> Any:
    """``gInterpreter->GetDataMember(nullptr, name)``: a variable the session's prompt unit
    declared, as the ``TDataMember`` handle naming its type - or ``None`` when nothing did."""
    from ..pyroot.core.reflection import TDataMember
    from .interactive.lines import session_unit

    unit = session_unit()
    if name not in unit.types:
        return None
    return TDataMember(None, name, unit.types[name] or "auto", "", ())


def current_macro() -> str | None:
    """``gInterpreter->GetCurrentMacroName()``: the macro running now, else ``nullptr``.

    A line typed at the prompt, or one given with ``-e``, runs no macro: ROOT answers
    ``nullptr`` there, and a macro that names the file it sits beside is only ever run as one.
    """
    return MACROS[-1] if MACROS else None


def _named(given: str) -> str:
    """The name ROOT keeps for the macro ``given``: cling is handed ``./who.C`` and records
    ``getcwd()/./who.C``, so a relative path keeps the directory it was read from in front.

    An absolute path is already that - ROOT records it as it stands, never resolved.
    """
    return given if os.path.isabs(given) else os.path.join(os.getcwd(), ".", given)


@contextmanager
def running(given: Any) -> Iterator[None]:
    """``given`` as the macro running while the block runs, as cling pushes one on its stack."""
    MACROS.append(_named(str(given)))
    try:
        yield
    finally:
        MACROS.pop()


#: Trailing ACLiC options on a macro path: ``+``, ``++g``, ``+k``, etc.
_PLUS = re.compile(r"^(?P<path>.*?)(?P<plus>\+{1,2}[gOkfcs]*)$")


def _split_macro_spec(text: str) -> tuple[str, str, str]:
    """Split ``dir-with(paren)/file.C+g(1, ")")`` into ``(path, plus, args)``."""
    stripped = text.strip()
    if stripped.endswith(";"):
        stripped = stripped[:-1].rstrip()
    args = ""
    if stripped.endswith(")"):
        open_idx = _matching_open_paren(stripped)
        if open_idx is not None and open_idx > 0 and stripped[open_idx - 1] != "/":
            args = stripped[open_idx + 1 : -1].strip()
            stripped = stripped[:open_idx].rstrip()
    if not stripped:
        raise ValueError(f"{text!r} does not name a macro, as file.C or file.C(arguments)")
    match = _PLUS.match(stripped)
    if match is not None and match["path"].strip():
        return match["path"].strip(), match["plus"], args
    return stripped, "", args


def _matching_open_paren(text: str) -> int | None:
    """Index of the ``(`` matching ``text``'s closing ``)``, ignoring quoted strings."""
    depth, quote = 0, ""
    idx = len(text) - 1
    while idx >= 0:
        ch = text[idx]
        if quote:
            if ch == quote and (idx == 0 or text[idx - 1] != "\\"):
                quote = ""
        elif ch in ('"', "'"):
            quote = ch
        elif ch == ")":
            depth += 1
        elif ch == "(":
            depth -= 1
            if depth == 0:
                return idx
        idx -= 1
    return None


def split_call(text: str) -> tuple[str, str]:
    """``hsimple.C+(1)`` as the path ``hsimple.C`` and the argument text ``1``."""
    path, _plus, args = _split_macro_spec(text)
    return path, args


def arguments(text: str) -> tuple[Any, ...]:
    """The values of ``.x file.C(1000, "gaus", 2.5)``'s argument list, read as C++."""
    if not text.strip():
        return ()
    source = f"void __arguments() {{ __take({text}); }}"
    python = translation(source, "<arguments>", dialect=DIALECT).python
    taken: list[Any] = []
    namespace: dict[str, Any] = {"__name__": "__cint_arguments__"}
    with using(DIALECT):
        exec(compile(python, "<arguments>", "exec"), namespace)
    namespace["ROOT"] = _Taker(taken)
    namespace["__arguments"]()
    return tuple(taken[0]) if taken else ()


class _Taker:
    """Stands in for ROOT while arguments are read: ``__take`` is what collects them."""

    def __init__(self, into: list[Any]) -> None:
        self.into = into

    def __getattr__(self, name: str) -> Any:
        if name == "__take":
            return lambda *values: self.into.append(values)
        return getattr(ROOT, name)


def _path(path: str | Path) -> Path:
    """A macro's file, ACLiC's ``+`` and its options taken off."""
    return Path(aclic.split(str(path))[0])


#: ``R__LOAD_LIBRARY(Foo)`` and ``#pragma cling load("Foo")``: a library a macro loads as
#: it is read; ``R__ADD_LIBRARY_PATH(dir)`` and ``#pragma cling add_library_path("dir")``:
#: where libraries are looked for.
PRAGMAS = re.compile(
    r"""R__(?P<macro>LOAD_LIBRARY|ADD_LIBRARY_PATH)\s*\(\s*"?(?P<name>[^")]+?)"?\s*\)
    |^[ \t]*\#[ \t]*pragma[ \t]+cling[ \t]+(?P<pragma>load|add_library_path)
     [ \t]*\([ \t]*"(?P<argument>[^"]*)"[ \t]*\)""",
    re.M | re.X,
)

#: What each says to do, by its name: load a library, or look in a directory for them.
_LOADS = frozenset({"LOAD_LIBRARY", "load"})


def preload(source: str) -> None:
    """Load the libraries ``source`` names to cling as it is read, and add the directories
    it says to look in - before a word of it is translated, as cling does."""
    for found in PRAGMAS.finditer(source):
        what = found["macro"] or found["pragma"]
        value = os.path.expandvars((found["name"] or found["argument"]).strip())
        if what in _LOADS:
            libraries.load(value)
        else:
            _add_dynamic_path(value)


def _add_dynamic_path(directory: str) -> None:
    from ..pyroot.core.system import gSystem

    gSystem.AddDynamicPath(directory)


#: The ``#define`` and ``#undef`` lines run at the prompt or by ``ProcessLine``, in order:
#: cling keeps them for every macro read after - ``root -e '#define STAGE "first"' run.C``.
DEFINES: list[str] = []

#: A directive that defines or undefines a macro.
#: A line that is one variable declared - ``int n = 0;``, ``auto h = f(1);`` - which cling
#: keeps as a global of the session: a type, a name, perhaps its initial value, one ``;``.
VARIABLE = re.compile(
    r"^(?:const\s+)?[A-Za-z_][\w:<>, ]*[\s*&]+[A-Za-z_]\w*\s*"
    r"(?:=[^;]*|\{[^;]*\}|\([^;]*\))?;$"
)

#: A line that declares - a namespace, a class, an enumeration, a template - which cling keeps
#: at the top, rather than statements run in a block of their own.
DECLARATION = re.compile(r"^(?:namespace|class|struct|union|enum|template\s*<)\b")

#: Every line of one, the continuation lines a macro's body is written on included:
#: a ``#define f(x) \\`` that ran onto the next line would otherwise be kept as a
#: lone backslash and swallow the directive after it.
DEFINITION = re.compile(r"^[ \t]*#[ \t]*(?:define|undef)\b(?:[^\n]*\\\r?\n)*[^\n]*$", re.M)


def define(text: str) -> None:
    """Keep the ``#define`` and ``#undef`` lines of ``text`` for the macros run after it."""
    DEFINES.extend(found.group(0).strip() for found in DEFINITION.finditer(text))


def session_dialect() -> Any:
    """ROOT's dialect, with the macros defined so far in the session predefined - a dialect
    of its own name, so a translation made with them is cached apart."""
    if not DEFINES:
        return DIALECT
    text = "\n".join(DEFINES) + "\n"
    return _defined(text)


@lru_cache(maxsize=16)
def _defined(text: str) -> Any:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    return replace(DIALECT, name=f"{DIALECT.name}+{digest}", predefined=DIALECT.predefined + text)


def exists(spec: str) -> bool:
    """Whether what ``.x spec`` runs is there: the macro's file, or a library on the path."""
    path = aclic.split(spec)[0]
    return libraries.find(path) is not None if aclic.is_library(path) else Path(path).is_file()


def _found(spec: str) -> None:
    """Say the macro is missing, as a type of its own, before anything of it is run."""
    if not exists(spec):
        raise MissingMacroError(aclic.split(spec)[0])


def _preread(where: Path) -> None:
    """A macro's libraries loaded before its library is built or called - when it is a
    macro, not a library."""
    if where.is_file():
        _read(where)


def _read(where: Path) -> str:
    """A macro's text, the libraries it loads loaded."""
    source = where.read_text(encoding="utf-8", errors="replace")
    preload(source)
    return source


#: A typedef, or a ``using`` alias, among a session's own declarations: the names ROOT's own
#: resolver has to know as well as the translated Python does.
_ALIAS = re.compile(r"\btypedef\b|\busing\s+[\w:<>]+\s*=")


def declare_typedefs(source: str, file: str) -> None:
    """Tell ROOT's name resolvers the typedefs this text declared.

    A session's declarations last, as an interpreter's do: ROOT answers ``const int`` for a
    ``typedef const int mytype_t`` a macro declared, and both of the tables a loaded
    dictionary fills - ``TClassEdit::ResolveTypedef``'s and ``gROOT->GetClass``'s - are
    filled here from what the translation kept for Python.
    """
    from ..pyroot.core import reflection
    from ..pyroot.core.interpmeta import note_typedefs

    if not _ALIAS.search(source):
        return  # nothing here renames a type, so neither table is touched
    aliases = declared_aliases(source, file)
    note_typedefs(aliases)
    reflection.note_typedefs(aliases)


def declares_namespaces(source: str) -> bool:
    """Could this text declare a namespace - itself, or through a header it includes?

    Most of them come from a header: ROOT's own pythonization test declares
    ``namespace Foo { class MyTree : public TTree {...} }`` in ``TreeHelper.h`` and asks for
    ``ROOT.Foo.MyTree`` afterwards, and it is the *translation of the include* that declares it.
    The word is looked for rather than a parse run, because this is asked of every line that is
    declarations and almost none of them declares a namespace.
    """
    return "namespace" in source or "#include" in source


@contextmanager
def _doxygen_reads() -> Iterator[None]:
    """Normalise single-line Doxygen block comments while ``pycxx`` reads included headers."""
    from ..pycxx import preprocessor as _pp
    from .library.translate import normalise_doxygen_blocks

    orig = _pp._read
    _pp._read = lambda path: normalise_doxygen_blocks(orig(path))
    try:
        yield
    finally:
        _pp._read = orig


def run_source(
    source: str,
    file: str = "<macro>",
    args: tuple[Any, ...] = (),
    *,
    root: Any = None,
    use_cache: bool = False,
    call: bool = True,
    dialect: Any = None,
    kept: bool = True,
) -> Any:
    """Translate and run a macro's text; call its function (or unnamed block) with ``args``.

    With ``root``, ROOT's names are looked up there rather than in
    :mod:`xrdroot.pyroot`; with ``call`` false, the macro's names are what is
    handed back. ``dialect`` is the run's, when the caller took it before the
    macro's own ``#define`` lines were kept for it. With ``kept`` false, what the
    text declares is no macro's, and lines run later do not find it.
    """
    from .library.translate import normalise_doxygen_blocks

    prepared = normalise_doxygen_blocks(source)
    preload(prepared)
    before = dict(DECLARED) if declares_namespaces(prepared) else None
    dialect_taken = dialect if dialect is not None else session_dialect()
    looked_in = _looked_in(dialect_taken)
    with _doxygen_reads():
        try:
            done = _cxx.run_source(
                prepared, file, args, dialect=dialect_taken, namespace=root,
                use_cache=use_cache, call=call, kept=kept,
            )
        finally:
            # A macro's ``using namespace`` directives are its own, as a translation unit's
            # are: what it brought in by them is not in force for what runs after it.
            dialect_taken.host_object.restore_lookins(looked_in)
    declare_typedefs(prepared, file)
    if before is None:
        return done
    source_module = done if isinstance(done, dict) else None
    spaces, hidden = libraries.declare_namespaces(source, before, module=source_module)
    if call:
        return done
    return {**{name: value for name, value in done.items() if name not in hidden}, **spaces}


def run(
    path: str | Path, args: tuple[Any, ...] = (), *, root: Any = None, use_cache: bool = True
) -> Any:
    """``.x path(args)``: translate the macro at ``path`` and run it, as ROOT would - or, for
    ``path+``, build its library, load it and call its function from there."""
    with running(path):
        if aclic.is_compiled(str(path)):
            _preread(_path(path))
            return aclic.call(str(path), tuple(args))[0]
        where = _path(path)
        source = where.read_text(encoding="utf-8", errors="replace")
        return run_source(source, str(where), tuple(args), root=root, use_cache=use_cache)


def run_and_quit(path: str | Path, args: tuple[Any, ...] = (), *, use_cache: bool = True) -> int:
    """``root -b -q path(args)``: run the macro, print what it returned, give ROOT's exit status.

    Cling prints the returned value after the macro's own output, and ROOT
    quitting exits with it - see :mod:`xrdroot.pycint.returned`.
    """
    return run_program([path], args, use_cache=use_cache)


def run_program(
    paths: Sequence[str | Path],
    args: tuple[Any, ...] = (),
    argv: Sequence[str] = (),
    *,
    use_cache: bool = True,
    session: str = PROGRAM,
    compiled: bool = False,
) -> int:
    """``xrdroot run a.cxx b.cxx -- argv``: the files as one program, run from its entry point.

    Each file is translated and run, in order, in one namespace; then the
    program is started as the first file says. A function named like the
    first file is called with ``args``, as ``root -b -q`` calls it, its value
    printed and exited with; else ``main(argc, argv)``, its value the exit
    status, as a compiled program's; else the GoogleTest tests the files
    define, as ``gtest_main`` runs them; else - nothing to run - a refusal,
    but for one macro on its own, which ROOT then only loads (:func:`_only_loaded`).
    ``argv`` is the program's whole command line, its name first. One
    ``compiled`` is an executable that was built, started at its ``main``
    even when a file of it is called ``main.cxx``.

    ``session`` is the name ``gROOT`` takes while it runs. A program started by
    ``xrdroot run`` is the compiled program's kin, so its ``gROOT`` is ROOT's own
    ``root`` (:data:`~.runtime.application.PROGRAM`); the prompt's ``TRint`` runs
    its macros under ``Rint`` and says so, because a macro that reads ``gROOT``'s
    name back - a ``TEntryList``'s sub-lists are named after it - has to see the
    session it ran in.
    """
    wheres = [_path(path) for path in paths]
    dialect = session_dialect()
    for where in wheres:
        _preread(where)
        if str(where).endswith(EXTENSIONS):
            # Cling's preprocessor pass over a macro finishes before the macro runs, so a
            # `#define` it makes is in force for the file it runs itself - and ever after -
            # while the file's own guards read the pass's before-state. The dialect taken
            # above is that before-state.
            define(_read(where))
    if aclic.is_compiled(str(paths[0])):
        with running(paths[0]):
            return _compiled(str(paths[0]), tuple(args))
    # The files are loaded and then started from the first one, and it is that macro which runs:
    # a ``.x`` inside it pushes its own name and finds this one again when it returns.
    with named(session), running(paths[0]), _doxygen_reads():
        looked_in = _looked_in(dialect)
        try:
            return _cxx.run_program(
                wheres, args, argv, dialect=dialect, use_cache=use_cache, compiled=compiled
            )
        except NothingToRun:
            if len(wheres) > 1 or GTEST.search(_read(wheres[0])):
                raise
            return _only_loaded(wheres[0])
        finally:
            # A program's ``using namespace`` directives are its own, as a translation unit's
            # are: what one of its files brought in by them is not in force for the next.
            dialect.host_object.restore_lookins(looked_in)


def _looked_in(dialect: Any) -> tuple[str, ...]:
    """The host's looked-in namespaces, where it keeps them: a program's ``using namespace``
    directives are restored to this once it has run."""
    return tuple(dialect.host_object.looked_in())


#: The header of a test program, which is wrong to have no tests.
GTEST = re.compile(r"^\s*#\s*include\s*[<\"]gtest/", re.MULTILINE)


def _only_loaded(where: Path) -> int:
    """``root file.C`` of a file with no function of its name: cling's warning, and success.

    The file has been loaded, which is all ``.L`` does, and ROOT goes on. A program of several
    files, or of tests, is no macro: one with nothing to run has lost what it was to run.
    """
    sys.stdout.flush()
    sys.stderr.write(f"warning: Failed to call `{where.stem}()` to execute the macro.\n"
                     "Add this function or rename the macro. Falling back to `.L`.\n")  # fmt: skip
    return 0


def _compiled(spec: str, args: tuple[Any, ...]) -> int:
    """``root -b -q file.C+(args)``: ACLiC's library's function called, its value printed as
    cling prints it, and the exit status it makes."""
    try:
        value, made = aclic.call(spec, args)
    finally:
        sys.stdout.flush()
    line = DIALECT.shown(value, made.returns)
    if line is not None:
        sys.stdout.write(line + "\n")
    return DIALECT.status(value, made.returns)


#: Macro paths loaded in interpreted mode (``.L macro.C``) in this session.
_INTERPRETED: set[Path] = set()
#: Macro basenames executed via ``.x macro.C`` in this session (eligible for ``.U``).
EXECUTED_MACROS: dict[str, Path] = {}


def load(path: str | Path, *, root: Any = None) -> dict[str, Any]:
    """``.L path``: translate the macro and define what it declares, calling nothing - or, for
    ``path+``, build and load its library; for ``libFoo.so``, load that library."""
    text = str(path).strip()
    if aclic.split(text)[1]:
        source_path = _path(text)
        _read(source_path)
        if source_path.resolve() in _INTERPRETED:
            from ..pyroot.core.messages import message

            message("Info", "ACLiC", "script has already been loaded in interpreted mode")
        return aclic.load(text).module
    if aclic.is_library(text):
        return _library(text)
    where = _path(path)
    _INTERPRETED.add(where.resolve())
    from .interactive.commands import remember_source  # the prompt's ``.typedef`` reads it

    remember_source(where)
    source = where.read_text(encoding="utf-8", errors="replace")
    namespace: dict[str, Any] = run_source(source, str(where), root=root, call=False)
    return namespace


def _library(name: str) -> dict[str, Any]:
    """``.L libFoo.so``: the library loaded; what it defined, or nothing if it was not found."""
    if libraries.load(name) < 0:
        return {}
    found = libraries.find(name)  # none for ROOT's own libraries, which are xrdroot's
    return libraries.LOADED[str(found.resolve())].module if found is not None else {}


def process_line(line: str, *, root: Any = None, echo: bool = True) -> Any:
    """``gROOT->ProcessLine(line)``: a ``.x``/``.L`` command, or C++ statements run at once,
    a statement's value printed as cling's prompt prints it unless ``echo`` says otherwise."""
    text = line.strip()
    if text.startswith((".x", ".X")):
        _found(called(text[2:]))
        return _executed(text[2:], root)
    if text.startswith(".L"):
        spec = called(text[2:])
        if not aclic.is_library(spec):  # whose loading says what it did not find
            _found(spec)
        load(spec, root=root)
        return 0
    if text.startswith("."):
        from .interactive.lines import command  # the prompt's, which runs on this module

        done = command(text)
        if done is None:
            raise ValueError(f"{text.split()[0]} is not a command gROOT->ProcessLine runs here")
        return done
    preload(text)
    define(text)
    if _at_top(text, root):
        return 0
    from .interactive.lines import run_line  # the prompt's, which runs on this module

    return run_line(text, root, echo=echo)


def process_line_fast(line: str, *, root: Any = None) -> Any:
    """``gROOT->ProcessLineFast(line)``: the same, the value handed back and nothing printed.

    ROOT's fast path skips the interpreter's echo, so ``gROOT->ProcessLineFast("1+1")`` is
    silent where ``gROOT->ProcessLine("1+1")`` prints ``(int) 2`` one reads a value back from.
    """
    return process_line(line, root=root, echo=False)


def _at_top(text: str, root: Any) -> bool:
    """Was the line declarations, which cling runs at the top - ``#include "Foo.h"``, a class,
    a namespace, a global variable - rather than statements in a block of their own?"""
    if text.startswith("#"):
        from ..pyroot.core.reflection import note_declarations

        module = run_source(text + "\n", "<ProcessLine>", root=root, call=False)
        note_declarations(text, module)
        return True
    if DECLARATION.match(text) and _declared_at_top(text, root):
        return True
    return bool(VARIABLE.match(text)) and _global(text, root)


def _global(text: str, root: Any) -> bool:
    """``int n = 0;`` alone on a line: a global of the session, as cling keeps it - found by
    later lines, and as ``ROOT.n`` - unless it will not translate at the top."""
    try:
        made = run_source(text + "\n", "<ProcessLine>", root=root, call=False)
    except Refusal:
        return False
    before = run_source("", "<ProcessLine>", root=root, call=False)
    namespace = root if root is not None else sys.modules["xrdroot.pyroot"]
    for name, value in made.items():
        if name not in before and not name.startswith("_"):
            setattr(namespace, name, value)
            if name in SESSION:  # there from now on, rather than where it was made
                SESSION[name].module = vars(namespace)
    # What the session keeps there is its static storage: C++ destroys it as the session ends.
    static_storage(vars(namespace))
    return True


def _declared_at_top(text: str, root: Any) -> bool:
    """``class A {};``, ``namespace N {...}``: declarations, run at the top as cling has them
    - unless statements follow them, which a block of their own runs instead."""
    try:
        run_source(text + "\n", "<ProcessLine>", root=root, call=False)
    except Refusal:
        return False
    return True


def called(text: str) -> str:
    """``file.C+g(1, 2)`` without its arguments: the file and ACLiC's options."""
    path, plus, _args = _split_macro_spec(text)
    return path + plus


def _executed(text: str, root: Any) -> Any:
    """``ProcessLine(".x file.C(args)")``: the macro run, and its value printed as cling's
    ``.x`` prints it - then handed back, as ``ProcessLine`` returns it."""
    given = split_call(text)[1]
    spec = called(text)
    with running(spec):
        value, spelled = _x_ran(spec, given, root)
    line = DIALECT.shown(value, spelled)
    if line is not None:
        sys.stdout.write(line + "\n")
    return value


def _x_ran(spec: str, given: str, root: Any) -> tuple[Any, Any]:
    """The macro ``spec`` run with the arguments ``given``, and what its function returns."""
    if aclic.is_compiled(spec):
        _preread(_path(spec))
        value, made = aclic.call(spec, arguments(given))
        return value, made.returns
    where = _path(spec)
    EXECUTED_MACROS[where.name] = where.resolve()
    source = _read(where)
    # Cling finishes the preprocessor pass over a macro before its statements run, so a
    # `#define` in the macro is kept for the `.x` it runs itself; the run's dialect is the
    # one taken before that, or the nested read would take the same branch for ever.
    dialect = session_dialect()
    spelled = _cxx.translated(source, str(where), dialect, True).returns
    define(source)
    value = run_source(
        source, str(where), arguments(given), root=root, use_cache=True, dialect=dialect
    )
    return value, spelled
