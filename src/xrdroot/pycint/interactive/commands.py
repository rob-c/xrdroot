"""The prompt's dot commands: ``.x``, ``.L``, ``.ls``, ``.q`` and the rest of cling's and ROOT's.

Each is a function of the interpreter and the text after the command's
name, handing back what it has to say as :class:`Said` lines; what a macro
or ROOT itself prints goes to standard output as it happens. ``.ls``,
``.cd`` and ``.pwd`` are ROOT's ``gDirectory->ls()``, ``cd()`` and
``pwd()``, on the files the prompt opened through ``TFile``; ``.files``
lists every file the session (:mod:`xrdroot.session`) has open.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import textwrap
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from ...pycxx.errors import CxxError as CintError
from ...pycxx.errors import NoEntry, NothingToRun
from ..declaring import forget
from ..execute import arguments, called, exists, load, run_program, split_call
from ..library.aclic import split as split_aclic
from ..library.build import BuildError
from ..library.manifest import stem_of
from ..runtime.application import TRINT

if TYPE_CHECKING:
    from .interpreter import Interpreter

__all__ = ["Said", "Typedef", "COMMAND", "COMMANDS", "HELP", "SOURCES", "dispatch",
           "failure", "remember_source"]


class Said(NamedTuple):
    """A line the prompt says: on standard output, or - ``error`` - on standard error."""

    text: str
    error: bool = False


class Typedef(NamedTuple):
    """A typedef as CINT lists one: the file it was declared in, its line, what the new name
    means, and that name itself."""

    where: str
    line: int
    true: str
    name: str

    def said(self) -> str:
        """The line ``.typedef`` prints for it: ``ptrptr.C          1 typedef void *** it_1``."""
        return f"{self.where:<14}{self.line:>5} typedef {self.true} {self.name}"


#: What a typedef typed at the prompt is declared in: the file cling wraps that input in.
PROMPT = "ROOT_prompt"

#: The macro files the session has translated, by absolute path, in the order it did: a typedef
#: leaves nothing in Python to list, so ``.typedef`` reads the sources it was declared in.
SOURCES: dict[str, Path] = {}


def remember_source(path: Path) -> None:
    """Keep the file a ``.L`` or ``.x`` translated, for ``.typedef`` to read the typedefs of.

    A library is not one: its types are ROOT's compiled ones, which a dictionary describes and
    no source of the session declares.
    """
    if path.suffix in MACRO_SUFFIXES and path.is_file():
        SOURCES.setdefault(str(path.resolve()), path)


#: A command: a dot, a name or one of cling's punctuation commands, and what follows.
COMMAND = re.compile(r"^\.(?P<name>[A-Za-z]+|[!?@>])\s*(?P<rest>.*?)\s*$", re.S)

#: ``typedef void ** const * iterator_2;``: what the new name means, then that name.
TYPEDEF = re.compile(r"^\s*typedef\s+(?P<true>.+?)\s+(?P<name>[A-Za-z_]\w*)\s*;")

#: A class or namespace whose body's typedefs CINT lists qualified: ``wrapper::iterator_1``.
TYPEDEF_SCOPE = re.compile(r"^\s*(?:class|struct|namespace)\s+(?P<name>[A-Za-z_]\w*)[^;{]*\{")

#: A ``const`` typed after a ``*``, which CINT prints against that ``*``: ``void **const *``.
STAR_CONST = re.compile(r"(\*+)\s+const\b")

#: ``#include "myhdr.h"``: a header whose typedefs the session's macro brought in. Only a
#: quoted one is followed: ``#include <TString.h>`` is ROOT's own compiled interface, and
#: ``.typedef`` lists the typedefs a session's sources declare, not the ones a library has.
INCLUDE = re.compile(r'^\s*#\s*include\s+"(?P<name>[^"]+)"')

#: The sources a session's typedefs are read from: the macros it may load, never a library.
MACRO_SUFFIXES = frozenset({".C", ".c", ".cxx", ".cpp", ".cc", ".h", ".hxx"})

#: What ``.help`` prints: every command this prompt knows.
HELP = """\
This is xrdroot's C++ prompt: what is typed is translated into Python and run.
  .x file.C[(args)]  run a macro: its function named like the file, with the arguments
  .X file.C[(args)]  the same
  .L file.C[+]       load a macro: declare its functions and classes, run nothing
  .U file.C          unload what .L loaded
  .undo [n]          take back the last n inputs, one by default
  .I [dir]           look for #include files in dir too; .I alone lists the ones added
  .ls [option]       list the current directory, gDirectory->ls()
  .cd [dir]          go into a directory of the current file; .cd alone, to the top
  .pwd               where the session is, gDirectory->pwd()
  .files             the files open in the session, and the macros loaded
  .libraries         the libraries loaded
  .! command         run a shell command
  .> file            send standard output to the file; .> alone sends it back
  .g [name]          the variables declared at the prompt, and their types
  .typedef [name]    the typedefs the session has seen declared, or the one named
  .autodict [0|1]    cling's switch for building a dictionary on demand, kept as a setting
  .class Name        a class: its bases and its methods
  .Class Name        a class's layout, as a dictionary describes it
  .rawInput [0|1]    cling's raw input mode, kept only as a setting here
  .reset             refused, as ROOT refuses it: gROOT->Reset() is the call
  .O [level]         cling's optimization level, kept only as a setting here
  .@                 cancel the lines of an unfinished input
  .help, .?          this list
  .q, .qqq, .exit    leave"""


def failure(why: CintError) -> Said:
    """A macro's failure as cling reports one, at the C++ line it happened on - or ACLiC's,
    whose compiler's errors were said already."""
    if isinstance(why, BuildError):
        return Said(f"Error in <ACLiC>: {why.why}", True)
    where = why.where
    spot = f"{where.file}:{where.line}:1: " if where is not None else ""
    return Said(f"{spot}error: {why.why}", True)


def _missing(path: str, doing: str) -> Said:
    return Said(f"Error in <{doing}>: macro {path} not found in path .", True)


def _run(interp: Interpreter, rest: str) -> list[Said]:
    """``.x file.C(args)``: the macro's function called, and the value it returns printed."""
    if not rest:
        return [Said("error: .x needs a macro to run: .x file.C, or .x file.C(arguments)", True)]
    path, given = split_call(rest)
    interp.last_status, interp.failed = 1, True  # until it has run: it ends the command line
    if not exists(called(rest)):
        return [_missing(path, "TApplication::ExecuteFile")]
    try:
        interp.last_status = run_program([called(rest)], arguments(given), session=TRINT)
    except (NothingToRun, NoEntry):
        # ROOT's ``.x`` runs a macro's own function, and a macro whose function is named
        # otherwise is only loaded: a warning, then ``.L``.
        return [*_not_called(Path(split_call(rest)[0]), given), *_loaded(interp, called(rest))]
    except CintError as why:
        return [failure(why)]
    except TypeError as why:
        return [Said(f"error: {why}", True)]
    interp.unit.known_of(called(rest))  # ``.x`` leaves the macro's declarations loaded too
    interp.failed = False
    return []


def _not_called(path: Path, given: str) -> list[Said]:
    """ROOT's two lines for a macro ``.x`` cannot call, before it falls back to ``.L``."""
    return [
        Said(f"warning: Failed to call `{path.stem}({given})` to execute the macro.", True),
        Said("Add this function or rename the macro. Falling back to `.L`.", True),
    ]


def _loaded(interp: Interpreter, spec: str) -> list[Said]:
    """``.L spec``'s own work, for a ``.x`` that had to fall back to it."""
    try:
        names = load(spec)
    except CintError as why:
        return [failure(why)]
    path = split_aclic(spec)[0]
    interp.loaded[str(Path(path))] = [
        name for name, value in names.items() if getattr(value, "__module__", "") == "__cint__"
    ]
    interp.unit.known_of(spec)
    return []


def _load(interp: Interpreter, rest: str) -> list[Said]:
    """``.L file.C``: what the macro declares, declared, and nothing called; ``.L file.C+``,
    ACLiC's library of it built and loaded; ``.L libFoo.so``, the library loaded."""
    spec = called(rest) if rest else ""
    path = split_aclic(spec)[0]
    library = stem_of(path) != os.path.basename(path)
    if not library and not Path(path).is_file():
        return [_missing(path or "(none)", "TRint::ProcessLine")]
    try:
        names = load(spec)
    except CintError as why:
        return [failure(why)]
    interp.loaded[str(Path(path))] = [
        name for name, value in names.items() if getattr(value, "__module__", "") == "__cint__"
    ]
    interp.unit.known_of(spec)  # what a later line's call of one of them needs to be typed
    return []


def _unload(interp: Interpreter, rest: str) -> list[Said]:
    """``.U file.C``: what ``.L`` declared from the file, forgotten - and the typedefs it
    declared with it, since cling's ``.typedef`` lists what the session still holds."""
    key = str(Path(split_call(rest)[0].rstrip("+"))) if rest else ""
    interp.unit.forget_known(key)
    names = interp.loaded.pop(key, None)
    if names is None:
        return [Said(f"error: {rest or 'nothing'} was not loaded with .L, so there is "
                     "nothing to unload", True)]  # fmt: skip
    forget(names)
    SOURCES.pop(str(Path(key).resolve()), None)
    return []


def _undo(interp: Interpreter, rest: str) -> list[Said]:
    """``.undo [n]``: the last ``n`` inputs - one, by default - taken back."""
    if rest and not rest.isdigit():
        return [Said(f"error: .undo takes a number of inputs to take back, not {rest!r}", True)]
    interp.unit.undo(int(rest or 1))
    return []


def _include(interp: Interpreter, rest: str) -> list[Said]:
    """``.I dir``: a directory ``#include`` looks in, for the prompt and for ACLiC; ``.I``
    alone, the directories added so far, as cling lists its ``-I`` flags."""
    if not rest:
        return [Said(line) for path in interp.unit.includes for line in ("-I", str(path))]
    interp.unit.includes.append(Path(rest))
    _root().gSystem.AddIncludePath(f"-I{rest}")
    return []


def _root() -> Any:
    from ... import pyroot

    return pyroot


def _ls(interp: Interpreter, rest: str) -> list[Said]:
    _root().gDirectory.ls(rest)
    return []


def _cd(interp: Interpreter, rest: str) -> list[Said]:
    root = _root()
    if rest:
        root.gDirectory.cd(rest)
    else:
        root.gROOT.cd()
    return []


def _pwd(interp: Interpreter, rest: str) -> list[Said]:
    """``.pwd``: the current directory and the current style, as ROOT says them."""
    root = _root()
    return [Said(f"Current directory: {root.gDirectory.GetPath()}"),
            Said(f"Current style:     {root.gStyle.GetName()}")]  # fmt: skip


def _files(interp: Interpreter, rest: str) -> list[Said]:
    """``.files``: the files ROOT has open - its own ``GetListOfFiles``, the one a macro's
    ``gROOT`` is - then the macros this prompt has loaded."""
    opened = [Said(f"  {found.GetName()}") for found in _root().gROOT.GetListOfFiles()]
    loaded = [Said(f"  {path}") for path in interp.loaded]
    return [Said("Files open:"), *opened, Said("Macros loaded:"), *loaded]


def _shell(interp: Interpreter, rest: str) -> list[Said]:
    """``.! command``: a shell command, what it prints said in order."""
    done = subprocess.run(rest, shell=True, capture_output=True, text=True, check=False)
    out = [Said(line) for line in done.stdout.splitlines()]
    return out + [Said(line, True) for line in done.stderr.splitlines()]


def _redirect(interp: Interpreter, rest: str) -> list[Said]:
    """``.> file``: standard output into the file, until ``.>`` alone sends it back."""
    interp.restore()
    if rest:
        interp.redirected = open(rest, "w", encoding="utf-8")
        interp.saved, sys.stdout = sys.stdout, interp.redirected
    return []


def _libraries(interp: Interpreter, rest: str) -> list[Said]:
    """``.libraries``: every library loaded, ROOT's own that it starts with first."""
    from ..library.loading import loaded_names

    return [Said(name) for name in loaded_names()]


def _help(interp: Interpreter, rest: str) -> list[Said]:
    return [Said(line) for line in HELP.splitlines()]


def _quit(interp: Interpreter, rest: str) -> list[Said]:
    interp.finished = True
    return []


def _cancel(interp: Interpreter, rest: str) -> list[Said]:
    return []


def _raw(interp: Interpreter, rest: str) -> list[Said]:
    """``.rawInput``: cling's switch. A bare one toggles and says which way; ``0`` and ``1``
    set it, and ROOT 6.40 says nothing then."""
    if rest:
        interp.raw = rest == "1"
        return []
    interp.raw = not interp.raw
    return [Said("Using raw input" if interp.raw else "Not using raw input")]


def _reset(interp: Interpreter, rest: str) -> list[Said]:
    """``.reset``: ROOT refuses it, in its own words, and names what to call instead."""
    return [Said("*** .reset not allowed, please use gROOT->Reset() ***", True)]


def _optimize(interp: Interpreter, rest: str) -> list[Said]:
    if not rest:
        return [Said(f"Current cling optimization level: {interp.level}")]
    if not rest.isdigit():
        return [Said(f"error: .O takes a level, a number such as 2, not {rest!r}", True)]
    interp.level = int(rest)
    return []


def _globals(interp: Interpreter, rest: str) -> list[Said]:
    """``.g``: each variable declared at the prompt, with its type as cling spells it."""
    types = interp.unit.types
    names = [name for name in types if not rest or name == rest]
    if rest and not names:
        return [Said(f"error: no variable {rest} was declared at the prompt", True)]
    return [Said(f"{types[name] or 'auto'} {name}") for name in names]


def _spelled(true: str) -> str:
    """A typedef's meaning as CINT prints it: one space between the words, and a ``const``
    written after a ``*`` against it - ``void ** const *`` is ``void **const *``."""
    return STAR_CONST.sub(r"\1const", " ".join(true.split()))


def _typedefs_in(text: str, where: str,
                 included: Callable[[str], list[Typedef]] | None = None) -> list[Typedef]:
    """Each ``typedef`` a source declares, as CINT lists one: the file it is in - ``where`` -
    its line, what the new name means, and that name qualified by the class or namespace it
    sits in, as CINT names one - ``wrapper::iterator_1``.

    A header the source ``#include``s declares its typedefs where that line stands, which is
    why they come from ``included``: the same scan, on another source.
    """
    found: list[Typedef] = []
    scopes: list[tuple[int, str]] = []
    depth = 0
    for number, line in enumerate(text.splitlines(), 1):
        body = line.split("//")[0]
        header = INCLUDE.match(body)
        if header is not None and included is not None:
            found += included(header["name"])
        opened = TYPEDEF_SCOPE.match(body)
        if opened is not None:
            scopes.append((depth, opened["name"]))
        declared = TYPEDEF.match(body)
        if declared is not None:
            name = "::".join([each for _, each in scopes] + [declared["name"]])
            found.append(Typedef(where, number, _spelled(declared["true"]), name))
        depth += body.count("{") - body.count("}")
        while scopes and depth <= scopes[-1][0]:
            scopes.pop()
    return found


def _header_paths(header: str, look_in: list[Path]) -> list[Path]:
    """The files an ``#include "header"`` names, in the order the search finds them - one per
    directory that has it, since each may be a different file."""
    return [where / header for where in look_in if (where / header).is_file()]


def _source_typedefs(path: Path, look_in: list[Path],
                     reading: tuple[Path, ...] = ()) -> list[Typedef]:
    """What one macro or header declares, and what each header it includes declares.

    ``reading`` is the chain of sources being read, so that a header including itself, or two
    that include each other, end: a file already in the chain is not read again.
    """
    def included(header: str) -> list[Typedef]:
        """The header ``header``'s typedefs: a quoted include looks beside the file that
        includes it first, then in a directory ``.I`` added."""
        return [each for found in _header_paths(header, [path.parent, *look_in])
                if found.resolve() not in {other.resolve() for other in reading}
                for each in _source_typedefs(found, look_in, (*reading, path))]

    return _typedefs_in(path.read_text(encoding="utf-8", errors="replace"), path.name,
                        included)  # fmt: skip


def _session_typedefs(interp: Interpreter) -> list[Typedef]:
    """Every typedef the session knows of: those of the macros it loaded and the headers
    they include, in the order it loaded them, then those typed at its prompt."""
    found: list[Typedef] = []
    sources = dict.fromkeys(str(Path(each).resolve()) for each in [*interp.loaded, *SOURCES])
    for path in sources:
        if Path(path).suffix not in MACRO_SUFFIXES or not Path(path).is_file():
            continue
        found += _source_typedefs(Path(path), list(interp.unit.includes))
    for (number, line), origin in zip(enumerate(interp.unit.lines, 1), interp.unit.origins,
                                      strict=False):
        # A prompt input's typedef is dated by the line it was typed on, as cling dates it.
        found += [each._replace(line=number)
                  for each in _typedefs_in(line, f"{PROMPT}_{origin.prompt}")]  # fmt: skip
    return found


def _typedef(interp: Interpreter, rest: str) -> list[Said]:
    """``.typedef``: every typedef the session has seen - or ``.typedef NAME``, the one named,
    which cling says is not defined when it has seen none by that name."""
    found = _session_typedefs(interp)
    if rest:
        matched = [each for each in found if each.name == rest]
        if not matched:
            return [Said(f"Type {rest} is not defined")]
        return [Said(each.said()) for each in matched]
    return [Said("List of typedefs"), *[Said(each.said()) for each in found]]


def _autodict(interp: Interpreter, rest: str) -> list[Said]:
    """``.autodict [0|1]``: cling's switch for building a dictionary on demand, which a bare
    ``.autodict`` turns over. Nothing here is ever built on demand - the translator reads the
    headers it is given - so the switch is kept as a setting and changes nothing else."""
    given = rest.strip()
    on = given not in ("0", "off") if given else not getattr(interp, "autodict", True)
    # The interpreter owns the session, so its switch rides on it; nothing downstream reads it.
    vars(interp)["autodict"] = on
    return []


def _class_named(interp: Interpreter, name: str) -> type | None:
    """The class ``name`` means: one declared at the prompt, else ROOT's - or ``None``."""
    found = interp.unit.namespace.get(name)
    if not isinstance(found, type):
        found = getattr(_root(), name, None)
    return found if isinstance(found, type) else None


def _class(interp: Interpreter, rest: str) -> list[Said]:
    """``.class Name``: the class's bases and public methods - the prompt's or ROOT's."""
    found = _class_named(interp, rest) if rest else None
    if found is None:
        return [Said(f"error: there is no class {rest or '(none given)'} here: .class shows "
                     "the classes declared at the prompt and those xrdroot.pyroot provides, "
                     "by their ROOT names", True)]  # fmt: skip
    return _described(found, rest)


def _described(found: type, name: str) -> list[Said]:
    """A class as ``.class`` shows it: its name and public bases, then its methods."""
    bases = [base.__name__ for base in found.__mro__[1:-1] if not base.__name__.startswith("_")]
    methods = [each for each in dir(found) if not each.startswith("_")]
    methods = [each for each in methods if callable(getattr(found, each, None))]
    heading = f"class {name}" + (f" : {', '.join(bases)}" if bases else "")
    listed = textwrap.wrap(", ".join(methods), 96, initial_indent="    ", subsequent_indent="    ")
    return [Said(heading), Said(f"  {len(methods)} public methods:"), *map(Said, listed)]


#: The width ROOT prints ``.Class``'s sections to, and the headings it prints them under.
CLASS_WIDTH = 75


def _Class(interp: Interpreter, rest: str) -> list[Said]:
    """``.Class Name``: the layout a dictionary gives a class - ROOT's, which asks the
    interpreter; here the class is read back off the C++ declaration the session translated,
    and its size off the layout ``sizeof`` gives, so only what was declared is described."""
    name = rest.strip()
    if not name:
        return [Said("error: .Class needs the name of a class to describe, as .Class TObject",
                     True)]  # fmt: skip
    found = _class_description(name)
    if found is None:
        return [Said(f"Class {name} not found")]
    return [Said(line) for line in _class_lines(found)]


def _class_description(name: str) -> Any:
    """The class ``name`` described, from the sources of the libraries loaded - the file a
    library was built from reads as the declarations it provided."""
    from ...pycxx.describe import described, program_of
    from ...pycxx.errors import CxxError
    from ..library.loading import LOADED

    for path in _class_sources(name, LOADED):
        where = Path(path)
        if not where.is_file():
            continue
        try:
            program = program_of(where.read_text(encoding="utf-8", errors="replace"),
                                 str(where), [where.parent])  # fmt: skip
        except CxxError:
            continue  # a file this translator cannot read declares nothing to describe
        found = described(program, name)
        if found is not None:
            return found
    return None


def _class_sources(name: str, loaded: dict[str, Any]) -> list[str]:
    """The files ``name`` may be declared in: the file each library that lists the class was
    built from, then every source of theirs, then the macros the session loaded - the order
    ROOT's rootmaps find a class in, which is the order its declarations were read in."""
    last = name.split("::")[-1].split("<")[0]
    listed = [each.library for each in loaded.values()
              if any(own.split("::")[-1] == last for own in each.library.classes)]
    return list(dict.fromkeys([*[each.file for each in listed],
                               *[path for each in listed for path in each.sources],
                               *SOURCES]))


def _class_lines(found: Any) -> list[str]:
    """A description as ROOT prints one: its name, its size and place, then its functions."""
    lines = ["=" * CLASS_WIDTH, f"class {found.name}"]
    if found.size is not None:
        lines.append(f"SIZE: {found.size} FILE: {os.path.basename(found.file)} "
                     f"LINE: {found.line}")  # fmt: skip
    if found.bases:
        lines.append(_heading("Base classes:"))
        lines += [f"0x0        {base.access} {base.name}" for base in found.bases]
    lines.append(_heading("List of member functions:"))
    lines.append("filename     line:size busy function type and name")
    lines += [f"(compiled)     (NA):(NA) 0 {each.access}: {each.template}{each.signature};"
              for each in found.methods]  # fmt: skip
    return lines


def _heading(text: str) -> str:
    """``List of member variables: ---...``: a section's name, dashed to ROOT's width."""
    return (text + " ").ljust(CLASS_WIDTH, "-")


#: Every command, by name: each takes the interpreter and the text after the name.
COMMANDS: dict[str, Callable[[Interpreter, str], list[Said]]] = {
    "x": _run,
    "X": _run,
    "L": _load,
    "U": _unload,
    "undo": _undo,
    "I": _include,
    "ls": _ls,
    "cd": _cd,
    "pwd": _pwd,
    "files": _files,
    "!": _shell,
    ">": _redirect,
    "help": _help,
    "?": _help,
    "q": _quit,
    "qqq": _quit,
    "qqqqq": _quit,
    "qqqqqqq": _quit,
    "exit": _quit,
    "quit": _quit,
    "@": _cancel,
    "rawInput": _raw,
    "reset": _reset,
    "libraries": _libraries,
    "O": _optimize,
    "g": _globals,
    "class": _class,
    "Class": _Class,
    "typedef": _typedef,
    "autodict": _autodict,
}


#: The commands after which ROOT's ``ProcessLine`` hands back ``1`` (ROOT's own, which
#: TRint runs); ``.x`` hands back the macro's value, and every other command ``0``.
ONE = frozenset({"ls", "pwd", "cd", "help", "?"})


def dispatch(interp: Interpreter, line: str) -> list[Said] | None:
    """Run ``line`` if it is a command - ``None`` if it is C++ - and say what it says."""
    found = COMMAND.match(line.strip())
    if found is None:
        return None
    name = found["name"]
    command = COMMANDS.get(name)
    if command is None:
        return [Said(f"error: .{name} is not a command this prompt knows; "
                     ".help lists the ones it does", True)]  # fmt: skip
    if name not in ("x", "X"):
        interp.last_status = int(name in ONE)
    return command(interp, found["rest"])


def session_typedef_infos() -> list[tuple[str, str]]:
    """Every typedef the session knows, each one's name and what it means.

    This is ``gInterpreter->TypedefInfo_*``'s table. Cling walks the compiler's typedefs;
    what this interpreter knows is what its sources and its prompt declared, which is the
    same list ``.typedef`` prints, so the two cannot disagree.
    """
    from .lines import _holder  # the session's unit, which ProcessLine's commands reach

    return [(each.name, each.true) for each in _session_typedefs(_holder())]
