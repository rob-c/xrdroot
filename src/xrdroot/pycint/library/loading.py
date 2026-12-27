"""Loading a translated library, as ``gSystem->Load`` loads a shared one, and finding it first.

A library is found by name as ROOT's ``TSystem::FindDynamicLibrary`` finds
one: ``libFoo``, ``libFoo.so`` or ``./libFoo.dylib`` all mean
``libFoo.xrdlib``, looked for in the working directory, then each directory
of ``gSystem->GetDynamicPath()``, ``ROOT_LIBRARY_PATH``, ``LD_LIBRARY_PATH``
and ``DYLD_LIBRARY_PATH`` - or only where a name with a directory says.
Loading runs its Python once, in a module of its own, and keeps what it
defines where every later line of C++ (and ``ROOT.<name>`` in Python) looks:
each function and class by its name, and each namespace as an object whose
attributes are its members, so ``mylib::MyClass`` resolves.

``Load`` answers as ROOT's does: ``0`` loaded now, ``1`` loaded already,
``-1`` not found. ROOT's own libraries - ``libTree``, ``libRooFit`` - are
xrdroot's packages, there from the start, so loading one is ``0`` the first
time and ``1`` after, and those ROOT itself starts with are ``1`` at once.

A macro may ``#include`` a header a loaded library was built from: it is
translated again with the macro, so the translator knows its types, but the
names it defines are bound back to the library's own objects once the macro's
Python has run (:func:`rebind`), so there is one class ``Foo``, with one set
of static members, whichever side made the object.

What a library declares is also found by name without loading it first,
as ROOT's rootmap files let it autoload: :func:`autoload` loads the library
on the search path that provides a name nothing else does. A library built
with a rootmap says so itself; one built without is found only through a
``.rootmap`` file beside it that lists the name, as ROOT finds it.
"""

from __future__ import annotations

import ast
import fnmatch
import hashlib
import os
import sys
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from ...pycxx.apart import as_written
from ...pycxx.execute import MODULE, label, placed
from ...pycxx.runtime.linkage import completed, same_class
from ...pycxx.runtime.namespace import DECLARED
from ...pycxx.runtime.objects import Overloaded
from ...pycxx.runtime.overloads import declare_functions
from ...pycxx.translation import Translation
from ..dialect import ROOT as DIALECT
from .manifest import SUFFIX, Library, read, stem_of

__all__ = [
    "Loaded",
    "LOADED",
    "CxxNamespace",
    "search_directories",
    "find",
    "load",
    "load_library",
    "loaded_names",
    "unload",
    "rebind",
    "declare_namespaces",
    "autoload",
    "autoload_enum",
    "autoload_header",
    "warn_duplicate_rootmaps",
    "forget_all",
    "ROOT_LIBRARIES",
]

#: ROOT's own libraries, by name: each is one of xrdroot's packages, there from the start.
ROOT_LIBRARIES = frozenset(
    """libCore libRIO libThread libCling libRint libNet libHist libMatrix libMathCore
    libMathMore libPhysics libGenVector libSmatrix libTree libTreePlayer libTreeViewer
    libGpad libGraf libGraf3d libPostscript libASImage libGui libGed libHistPainter libGeom
    libGeomPainter libGdml libRooFit libRooFitCore libRooFitMore libRooFitHS3 libRooStats
    libHistFactory libRooFitCodegen libRooBatchCompute libTMVA libTMVAUtils libPyMVA libMinuit
    libMinuit2 libFumili libFoam libQuadp libSpectrum libSpectrumPainter libSPlot libMLP
    libXMLIO libXMLParser libSQLIO libROOTDataFrame libROOTVecOps libROOTNTuple
    libROOTNTupleUtil libROOTHist libROOTHistUtil libImt libMultiProc libEG libEGPythia8 libGenetic
    libUnfold libUnuran libFFTW libNew libRecorder libROOTTPython libROOTGpadv7
    libROOTGraphicsPrimitives
    libROOTCanvasPainter libROOTWebDisplay libWebGui6 libRHTTP libNetxNG libRDAVIX libGviz
    libRGL libEve libRCsg libVc libvectorDict libmapDict liblistDict libdequeDict libsetDict
    libmultimapDict libmultisetDict libunordered_mapDict libunordered_setDict libcomplexDict
    libvalarrayDict libforward_listDict libmap2Dict libmultimap2Dict libTMVAGui libFitPanel
    libROOTMLDataLoader libROOTTMVASofie libROOTTreeMap libGQuartz libGCocoa libGX11 libGX11TTF
    """.split()
)

#: Those ROOT itself loads as it starts, in its order: loading one is ``1``, loaded already.
STARTED = ("libRint", "libCore", "libRIO", "libThread", "libCling")

#: The environment variables whose directories are searched after the dynamic path.
ENVIRONMENT = ("ROOT_LIBRARY_PATH", "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH")


class CxxNamespace:
    """A C++ namespace a library declares: its members as attributes, nested ones too.

    A class looked up in it is handed to PyROOT's pythonizations first, as
    cppyy hands a class it binds, by its qualified name.
    """

    def __init__(self, name: str, qualified: str = "") -> None:
        self.__name__ = name
        self.__cpp_name__ = qualified or name

    def __repr__(self) -> str:
        return f"<namespace {self.__name__}>"

    def __getattribute__(self, name: str) -> Any:
        found = object.__getattribute__(self, name)
        if not isinstance(found, type) or name.startswith("_"):
            return found
        from ...pyroot.pythonizing import looked_up

        return looked_up(found, name, object.__getattribute__(self, "__cpp_name__"))

    def __getattr__(self, name: str) -> Any:
        """A later library can extend an existing namespace, including a nested one."""
        from ...pyroot.core.troot import gInterpreter

        if not name.startswith("_") and gInterpreter.autoloading:
            if autoload(f"{self.__cpp_name__}::{name}"):
                return self.__getattribute__(name)
        raise AttributeError(name)


@dataclass
class Loaded:
    """A library that has been loaded: what it is, and the module its Python ran in."""

    library: Library
    module: dict[str, Any]
    #: The files it was built from and every one they read, absolute.
    headers: frozenset[str] = field(default_factory=frozenset)


#: Every library loaded, by the absolute path of its file.
LOADED: dict[str, Loaded] = {}
#: ROOT's own libraries loaded so far, by name.
ROOT_LOADED: set[str] = set()
#: The library each header was built into, by the header's absolute path.
HEADERS: dict[str, Loaded] = {}


def _dynamic_path() -> list[str]:
    """``gSystem->GetDynamicPath()``'s directories, if pyroot's gSystem is there to ask."""
    system = sys.modules.get("xrdroot.pyroot.core.system")
    path = str(system.gSystem.GetDynamicPath()) if system is not None else ""
    return [entry for entry in path.split(":") if entry]


def search_directories() -> list[Path]:
    """Where a library named without a directory is looked for, in ROOT's order."""
    entries = [".", *_dynamic_path()]
    for variable in ENVIRONMENT:
        entries += [entry for entry in os.environ.get(variable, "").split(":") if entry]
    return [Path(entry) for entry in dict.fromkeys(entries)]


def find(name: str) -> Path | None:
    """The library file ``name`` means - ``libFoo``, ``libFoo.so``, ``dir/libFoo`` - if any."""
    stem = stem_of(name)
    directory = os.path.dirname(name)
    places = [Path(directory)] if directory else search_directories()
    # ``Foo`` is also ``libFoo``: CMake names a dictionary's library either way.
    stems = [stem] if stem.startswith("lib") else [stem, f"lib{stem}"]
    for each in stems:
        for place in places:
            candidate = place / f"{each}{SUFFIX}"
            if candidate.is_file():
                return candidate
    return None


def _system() -> str:
    """The name ROOT's system class has on this machine, as its messages give it."""
    return "TMacOSXSystem" if sys.platform == "darwin" else "TUnixSystem"


def _not_found(name: str) -> int:
    from ...pyroot.core.messages import message

    path = ":".join(str(each) for each in search_directories())
    message("Error", f"{_system()}::FindDynamicLibrary",
            f"{name}[.so | .dll | .dylib | .sl | .dl | .a] does not exist in {path}")  # fmt: skip
    return -1


def _root_library(stem: str) -> int | None:
    """ROOT's own library ``stem``: ``1`` if it is there already, ``0`` the first time."""
    if stem not in ROOT_LIBRARIES:
        return None
    if stem in STARTED or stem in ROOT_LOADED:
        return 1
    ROOT_LOADED.add(stem)
    return 0


def load(name: str) -> int:
    """``gSystem->Load(name)``: ``0`` loaded now, ``1`` already, ``-1`` not found."""
    text = str(name).strip()
    found = find(text)
    if found is None:
        compiled = _compiled(text)
        if compiled is not None:
            return compiled
        status = _root_library(stem_of(text))
        return _not_found(text) if status is None else status
    if str(found.resolve()) in LOADED:
        return 1
    library = read(found)
    if library is None:
        from ...pyroot.core.messages import message

        message("Error", f"{_system()}::Load",
                f"{found} is not a library xrdroot built, or one an older xrdroot did")  # fmt: skip
        return -1
    load_library(library)
    return 0


def _compiled(name: str) -> int | None:
    """``gSystem->Load("foo_C")`` with no library built yet: ACLiC compiles ``foo.C`` for it.

    ROOT names the library it compiles ``foo.C`` ``foo_C``, so a load of that name is a
    request to build the macro it came from; ``None`` is a name no such macro answers to.
    """
    from . import aclic

    stem = stem_of(name)
    for source in (stem, stem[:-2] if stem.endswith("_C") else ""):
        if source and source + ".C" in {path.name for path in Path().iterdir()}:
            return 0 if aclic.compile_macro(source + ".C", "kc") else -1
    return None


def load_library(library: Library) -> Loaded:
    """Run ``library``'s Python and keep what it defines where later code looks for it."""
    key = str(library.path.resolve()) if library.path is not None else library.name
    if key in LOADED:
        return LOADED[key]
    for dependency in library.libraries:
        load(dependency)
    made = library.translation()
    module: dict[str, Any] = {"__name__": MODULE, "__file__": library.file}
    with DIALECT.session(), placed([made]):
        exec(compile(made.python, label(made), "exec"), module)
    # One class is one class: a class this library's sources see in the header of a library
    # already loaded - a macro compiled against a test library, `macro.C+` with
    # `libTestIoEvent` loaded - is that library's, whose constructors and methods the link
    # would have made the calls in this one reach.
    _rebound(module, made, HEADERS)
    headers = frozenset([*library.resolved(library.sources), *made.included])
    loaded = LOADED[key] = Loaded(library, module, headers)
    HEADERS.update(dict.fromkeys(headers, loaded))
    _declare(loaded)
    from ...pyroot.core.reflection import reload_emulated

    reload_emulated()
    own = dict.fromkeys(headers, loaded)
    for watched, translated in WATCHED:
        _rebound(watched, translated, own)
        _undefined(watched, loaded)
    return loaded


def _declare(loaded: Loaded) -> None:
    """What a library defines, kept where every later program looks: its functions and
    classes, its variables, and its namespaces as objects."""
    module = loaded.module
    functions = loaded.library.functions
    for name, value in module.items():
        if name not in functions and (
            getattr(value, "__module__", None) == MODULE or name in loaded.library.names
        ):
            DECLARED[name] = value
    declare_functions(module, functions)
    for name, members in loaded.library.namespaces.items():
        DECLARED[name] = _namespace(DECLARED.get(name), name, members, module)
    _nested_classes(loaded)
    DIALECT.noted(loaded.library.template_notes)
    _aliased(loaded)
    _dictionaried(loaded)
    _note_compiled(loaded)
    _attributed(loaded)
    _enumerated(loaded)
    _ruled(loaded)


def _resolve_owner(owner_path: str) -> Any:
    """Resolve a dotted/``::``-qualified class path from ``DECLARED``."""
    owner: Any = DECLARED
    for depth, part in enumerate(owner_path.split("::")):
        owner = owner.get(part) if depth == 0 else getattr(owner, part, None)
        if owner is None:
            return None
    return owner


def _nested_classes(loaded: Loaded) -> None:
    """Attach nested classes (``Outer::Inner``) as attributes of their enclosing class."""
    for qualified in loaded.library.classes:
        if "::" not in qualified:
            continue
        owner_path, _, short = qualified.rpartition("::")
        inner = loaded.module.get(short)
        owner = _resolve_owner(owner_path) if isinstance(inner, type) else None
        if isinstance(owner, type) and not hasattr(owner, short):
            setattr(owner, short, inner)


def _aliased(loaded: Loaded) -> None:
    """Bind each typedef that is a class by another name to the class: ``ns::Alias a;`` in a
    program that never read the header makes the object ``ns::Class a;`` makes.

    The class is looked for by its own name - an instantiation's by the name it was
    translated under - among what the library's Python defines, which is one flat module; a
    typedef of anything else - ``double``, another library's class - is left unbound, as it
    was.

    A dictionary knows every typedef its headers declare, which is how ROOT resolves a type
    name a field is made from - ``SG::sgkey_t`` is a ``std::uint32_t`` to it - so the same
    table is told them here.
    """
    if loaded.library.aliases:
        from ...pyroot.core.interpmeta import note_typedefs

        note_typedefs(loaded.library.aliases)
    from ...pyroot.core import reflection

    reflection.note_typedefs(loaded.library.aliases)
    reflection.note_template_parameters(loaded.library.templates)
    for alias, target in loaded.library.aliases.items():
        named = loaded.module.get(target.rpartition("::")[2])
        if named is None:
            continue
        *scope, name = alias.split("::")
        holder: Any = DECLARED
        for depth, part in enumerate(scope):
            holder = holder[part] if depth == 0 else vars(holder)[part]
        if scope:
            setattr(holder, name, named)
        else:
            DECLARED[name] = named


def _attributed(loaded: Loaded) -> None:
    """Install genreflex XML class attributes onto each class's ``TDictAttributeMap``."""
    if not loaded.library.attributes:
        return
    from ...pyroot.core.interpmeta import note_class_attributes

    note_class_attributes(loaded.library.attributes)


def _enumerated(loaded: Loaded) -> None:
    """Tell ROOT's table of enumerations which ones this library declares.

    A dictionary knows the enumerations of the headers it was built from, and ROOT's
    interpreter knows them as soon as the library is loaded - ``TEnum::GetEnum("myNamespace::A")``
    finds one before anything has read the header. The title of one a namespace declares is
    the namespace's name, which is what the oracle answers for a rootcling-built enumeration
    (roottest's ``qualifiedNames`` prints ``enpclass/myns``); one a class declares has no
    title, as the oracle answers ``""`` for ``C::cE``, and neither has one a line declares.
    """
    if not loaded.library.enums:
        return
    from ...pyroot.core.troot import note_enum
    from .translate import EnumNote

    classes = frozenset(loaded.library.classes)
    for stored in loaded.library.enums:
        note = EnumNote.of_stored(stored)
        owner = note.qualified.rpartition("::")[0]
        note_enum(note.qualified, note.items, "" if owner in classes else owner,
                  note.underlying, note.scoped)  # fmt: skip


def _ruled(loaded: Loaded) -> None:
    """Register every ``#pragma read`` schema-evolution rule declared by this library."""
    if not loaded.library.rules:
        return
    from ...pyroot.core.declared import note_renames
    from ...pyroot.core.schemarules import register_rule

    renames = [rule for rule in loaded.library.rules if _is_rename_entry(rule)]
    if renames:
        note_renames(renames)
    for rule in loaded.library.rules:
        register_rule(rule)


def _is_rename_entry(rule: dict[str, Any]) -> bool:
    """Whether a stored rule dict represents a plain member rename."""
    return bool(rule.get("source")) and bool(rule.get("target")) and not rule.get("code")


def _selected_class(loaded: Loaded, value: Any) -> bool:
    """ACLiC selects the macro's declarations by default."""
    if not isinstance(value, type) or getattr(value, "__module__", None) != MODULE:
        return False
    if loaded.library.kind != "aclic" or loaded.library.selected:
        return True
    filename = getattr(value, "_cxx_decl_", (loaded.library.file,))[0]
    return Path(filename).resolve() == Path(loaded.library.file).resolve() or not filename.endswith(
        (".h", ".hh", ".hpp", ".hxx")
    )


def _note_unselected_dict(loaded: Loaded, selected: list[str]) -> None:
    """Record classes declared in a loaded dictionary header that its selection omitted."""
    if loaded.library.kind != "dictionary" or not selected:
        return
    from ...pyroot.core.reflection import UNSELECTED_DICT

    chosen = set(selected)
    UNSELECTED_DICT.update(cls for cls in loaded.library.classes if cls not in chosen)


def _dictionaried(loaded: Loaded) -> None:
    """Tell ROOT's class table which classes this library's dictionary describes.

    A program asks ``TClassTable::GetDict("Event")`` to decide whether it must load the
    library first, which under ROOT is answered by the dictionary the library carries. A
    dictionary describes the classes it was asked to select, and no other class of a header
    it read: the table holds those, under both the qualified name a LinkDef writes and the
    plain one the class is declared by here.
    """
    declared = [
        as_written(name) for name, value in loaded.module.items() if _selected_class(loaded, value)
    ]
    selected = loaded.library.selected
    wanted = {each.partition("<")[0].split("::")[-1].strip() for each in selected}
    classes = [*selected, *(name for name in declared if not wanted or name in wanted)]
    if not classes:
        return
    from ...pyroot.core.reflection import FORWARD, note_generated_dictionary

    FORWARD.update(set(declared).difference(classes))
    _note_unselected_dict(loaded, selected)
    note_generated_dictionary(";".join(classes), loaded.library.name)
    _note_selected_instances(selected)


def _note_selected_instances(selected: Sequence[str]) -> None:
    """Note the template instances a selection names so TClass gives each streamer info."""
    from ...pyroot.core.reflection import note_selected_instance

    for name in selected:
        if "<" in name:
            note_selected_instance(name)


def _note_compiled(loaded: Loaded) -> None:
    """Tell ``TClass`` the classes this library compiled, headers included.

    ACLiC compiles the macro's whole translation unit, so a class an ``#include``d header
    declares is one this library now describes - with its version and checksum, which is what
    ``TClass::PostLoadCheck`` holds a file's layout against. No dictionary is claimed: what
    ``GenerateDictionary`` adds, :func:`_dictionaried` has already noted, and a class compiled
    but not selected for I/O still answers ``kInterpreted``, as ``execInterpClassNew`` checks.
    """
    if loaded.library.kind != "aclic":
        return
    compiled = [
        as_written(name)
        for name, value in loaded.module.items()
        if isinstance(value, type) and getattr(value, "__module__", None) == MODULE
    ]
    if not compiled:
        return
    from ...pyroot.core.reflection import note_compiled_classes

    note_compiled_classes(";".join(compiled))


class _GlobalVar:
    """Live descriptor on a namespace's class exposing a C++ namespace-scope variable."""

    def __init__(self, module: dict[str, Any], key: str) -> None:
        self._module = module
        self._key = key

    def __get__(self, obj: Any, owner: Any = None) -> Any:
        del obj, owner
        return self._module[self._key]

    def __set__(self, obj: Any, value: Any) -> None:
        del obj
        self._module[self._key] = value


def _make_namespace(name: str, qualified: str) -> CxxNamespace:
    """Create a ``CxxNamespace`` with its own per-namespace class for global descriptors."""
    cls = type(name, (CxxNamespace,), {"__module__": __name__})
    return cast(CxxNamespace, cls(name, qualified))


def _namespace(
    existing: Any,
    name: str,
    members: dict[str, Any],
    module: dict[str, Any],
    outer: str = "",
    fallback: dict[str, Any] | None = None,
    metadata: dict[str, tuple[tuple[Any, ...], ...]] | None = None,
    methods: dict[str, tuple[tuple[Any, Any], ...]] | None = None,
) -> Any:
    """The namespace ``name`` with ``members`` - added to one already declared, if there is."""
    qualified = f"{outer}::{name}" if outer else name
    space = existing if isinstance(existing, CxxNamespace) else _make_namespace(name, qualified)
    _fill(space, members, module, qualified, fallback, metadata, methods)
    if metadata is not None and qualified in metadata:
        merged = {entry[0]: entry for entry in getattr(space, "__cxx_members__", ())}
        merged.update({entry[0]: entry for entry in metadata[qualified]})
        vars(space)["__cxx_members__"] = tuple(merged.values())
    if methods is not None and qualified in methods:
        vars(space)["__cxx_methods__"] = methods[qualified]
    return space


def _is_global_var(value: Any) -> bool:
    """Whether ``value`` is a namespace-scope data variable rather than a type or function."""
    return not isinstance(value, (type, CxxNamespace)) and not callable(value)


def _bind_member(
    space: Any,
    member: str,
    key: str,
    module: dict[str, Any],
    fallback: dict[str, Any] | None,
) -> None:
    """Bind one non-namespace member onto ``space`` (or its class for live globals)."""
    owner = module if key in module else fallback
    if owner is None or key not in owner:  # two namespaces' names are kept apart in it
        return
    raw = owner[key]
    if isinstance(space, CxxNamespace) and _is_global_var(raw):
        setattr(type(space), member, _GlobalVar(owner, key))
    else:
        setattr(space, member, Overloaded.extend(vars(space).get(member), raw))


def _fill(
    space: Any,
    members: dict[str, Any],
    module: dict[str, Any],
    qualified: str,
    fallback: dict[str, Any] | None = None,
    metadata: dict[str, tuple[tuple[Any, ...], ...]] | None = None,
    methods: dict[str, tuple[tuple[Any, Any], ...]] | None = None,
) -> None:
    """What a block declares, put in the namespace ``space`` that it opens."""
    for member, inner in members.items():
        if isinstance(inner, dict):
            within = vars(space).get(member)
            setattr(
                space, member,
                _namespace(within, member, inner, module, qualified, fallback, metadata, methods),
            )
        else:
            _bind_member(space, member, inner or member, module, fallback)


#: Names a program's ``namespace`` block may add to but never makes an object of its own.
OPEN_NAMESPACES = frozenset({"std", "ROOT"})


#: The namespaces that are ROOT's own, which a program's block of the same name opens again: what
#: it declares there joins what ROOT has, where a namespace made for it would hide ROOT's.
ROOT_NAMESPACES = frozenset({"RooFit", "RooStats", "TMVA", "TMath"})


def declare_namespaces(
    source: str, before: dict[str, Any], *, module: dict[str, Any] | None = None
) -> tuple[dict[str, CxxNamespace], set[str]]:
    """The namespaces ``source`` - a ``Declare``, a line - declares, as objects of what they
    hold, kept where later code finds them as a library's are: ``ROOT.NS.A``, ``NS::A``; and
    the names only those namespaces hold.

    Its members are what the run of it just declared, so ``source`` has run first. A
    translation's names are one flat module, so a member named as something declared before
    at the top - ``NS::Foo`` after ``Foo`` - is put back to that, from ``before``."""
    from .translate import declared_in

    found = declared_in(source)
    primary = DECLARED if module is None else module
    backup = None if module is None else DECLARED
    made: dict[str, CxxNamespace] = {}
    for name, members in found.namespaces.items():
        if name in ROOT_NAMESPACES:
            from ... import pyroot

            _fill(getattr(pyroot, name), members, primary, name, backup,
                  found.namespace_members, found.namespace_methods)
            continue
        existing = DECLARED.get(name)
        if name in OPEN_NAMESPACES or not isinstance(existing, (CxxNamespace, type(None))):
            continue
        DECLARED[name] = made[name] = _namespace(
            existing, name, members, primary, "", backup, found.namespace_members,
            found.namespace_methods,
        )
    hidden = _members(found.namespaces) - set(found.top)
    DECLARED.update({name: before[name] for name in hidden if name in before})
    return made, hidden


def _members(namespaces: dict[str, Any]) -> set[str]:
    """Every name the namespaces hold, at any depth, but the inner namespaces' own."""
    names: set[str] = set()
    for members in namespaces.values():
        for member, inner in members.items():
            names |= _members({member: inner}) if isinstance(inner, dict) else {inner or member}
    return names


def unload(name: str) -> None:
    """``gSystem->Unload(name)``: the library forgotten, so loading it again is ``0``. What it
    declared stays declared, as cling keeps what it has seen."""
    stem = stem_of(str(name))
    ROOT_LOADED.discard(stem)
    for key, loaded in list(LOADED.items()):
        if loaded.library.name == stem:
            from ...pyroot.core.reflection import remove_provider

            remove_provider(stem)
            del LOADED[key]


def loaded_names() -> list[str]:
    """The libraries loaded, in the order they were - ROOT's own it starts with first, a
    translated one by its file: ``gSystem->GetLibraries()``, ``.libraries``."""
    return [*STARTED, *LOADED, *sorted(ROOT_LOADED)]


def forget_all() -> None:
    """Unload everything: a fresh session's state, for a test that starts over."""
    from ...pyroot.core.reflection import forget_dictionaries

    forget_dictionaries()
    LOADED.clear()
    HEADERS.clear()
    WATCHED.clear()
    ROOT_LOADED.clear()
    INDEX.clear()
    ROOTMAPS.clear()
    ROOTMAP_HEADERS.clear()


# -- one class Foo: a macro's copy of a library's header bound back to the library ----------


#: The programs run so far, each with its translation: a library loaded later binds its
#: names in them too, as cling resolves a declared function only when it is called.
WATCHED: list[tuple[dict[str, Any], Translation]] = []


def rebind(module: dict[str, Any], made: Translation) -> None:
    """The dialect's ``loaded`` hook: names a macro defined from a loaded library's header
    are the library's own objects, as there is one definition of each in C++; and what it
    only declares - ``int fromA();`` - a loaded library defines."""
    WATCHED.append((module, made))
    _rebound(module, made, HEADERS)
    for loaded in LOADED.values():
        _undefined(module, loaded)


def _rebound(module: dict[str, Any], made: Translation, headers: dict[str, Loaded]) -> None:
    """Bind ``module``'s names that came from one of ``headers`` to its library's objects -
    a class there with the methods this translation defines and that library only declares,
    as a dictionary made from a header alone does of every one not written in it."""
    owners = _owners(made.included, headers)
    if not owners:
        return
    for name, file in _defined_in(made):
        loaded = owners.get(file)
        if loaded is not None and name in loaded.module:
            local = module.get(name)
            module[name] = linked = _linked(loaded.module[name], local)
            _rebase(module, local, linked)


def _linked(held: Any, made: Any) -> Any:
    """The one definition of what two translations each made from a header."""
    return completed(held, made) if same_class(held, made) else held


def _rebase(module: dict[str, Any], local: Any, linked: Any) -> None:
    """What in ``module`` derived from the header's copy of a class derives from the library's.

    ``class Derived : Base`` is built on the copy the header made, which only declares the
    methods the library defines in its .cxx; rebasing it puts the library's own class under
    it, so a method inherited from ``Base`` is the one the library wrote.
    """
    if not isinstance(local, type):
        return
    for value in list(module.values()):
        if isinstance(value, type) and local in value.__bases__:
            value.__bases__ = tuple(linked if base is local else base for base in value.__bases__)


def _owners(included: list[str], headers: dict[str, Loaded]) -> dict[str, Loaded]:
    """The library each file a translation read was built from, by the file's absolute path.

    A header is the library's whether the macro reads the very file the library was built
    from or a copy of it: a tutorial run from a directory of its own finds ``JetEvent.h``
    beside it, while ``.L JetEvent.cxx+`` built the library from the one in the tutorials.
    Cling has parsed that header already, its guard is defined, and the copy declares
    nothing new - so a file with the same text as one of the library's is that header too,
    and the class it declares is the library's, not a second one without its methods.
    """
    found: dict[str, Loaded] = {}
    texts: dict[str, Loaded] | None = None
    for path in included:
        file = str(Path(path).resolve())
        loaded = headers.get(file)
        if loaded is None:
            texts = _by_text(headers) if texts is None else texts
            loaded = texts.get(_digest(file))
        if loaded is not None:
            found[file] = loaded
    return found


def _by_text(headers: dict[str, Loaded]) -> dict[str, Loaded]:
    """``headers`` by the digest of each one's text: what a copy of one of them is found by."""
    return {_digest(file): loaded for file, loaded in headers.items()}


def _digest(file: str) -> str:
    """The digest of a file's text, or its path where it cannot be read - which no copy of
    another file shares."""
    try:
        return hashlib.sha256(Path(file).read_bytes()).hexdigest()
    except OSError:
        return file


def _undefined(module: dict[str, Any], loaded: Loaded) -> None:
    """What a program only declares - ``int CountShapes();`` - the library defines: bound
    in ``module``, which has no definition of its own.

    It is bound to what the session has by the name now: the library's function is in a set with
    the overloads that lines and macros have declared since, and a program keeps what it was
    given for those after it, so the library's alone would take the others' place."""
    for name, value in loaded.module.items():
        if getattr(value, "__module__", None) == MODULE and name != "main":  # not its start
            module.setdefault(name, DECLARED.get(name, value))


def _defined_in(made: Translation) -> list[tuple[str, str]]:
    """Each name the translation defines at its top, and the C++ file it came from."""
    found = []
    for statement in ast.parse(made.python).body:
        where = _first_mapped(made.source_map, statement)
        if where is None:
            continue
        file = str(Path(where[0]).resolve())
        found += [(name, file) for name in _bound(statement)]
    return found


def _bound(statement: ast.stmt) -> list[str]:
    if isinstance(statement, (ast.ClassDef, ast.FunctionDef)):
        return [statement.name]
    if isinstance(statement, ast.Assign):
        return [target.id for target in statement.targets if isinstance(target, ast.Name)]
    return []


def _first_mapped(source_map: dict[int, tuple[str, int]], statement: ast.stmt) -> Any:
    for line in range(statement.lineno, (statement.end_lineno or statement.lineno) + 1):
        if line in source_map:
            return source_map[line]
    return None


# -- autoloading: the library that provides a name, found as a rootmap finds it -------------

#: Each library file seen on the search path: when it was read, and the library if it has a
#: rootmap - which is what autoloading finds a library by.
INDEX: dict[str, tuple[int, Library | None]] = {}


def _indexed(path: Path) -> Library | None:
    """The library at ``path`` if autoloading may find it, read once while it is unchanged."""
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return None
    kept = INDEX.get(str(path))
    if kept is None or kept[0] != stamp:
        library = read(path)
        kept = INDEX[str(path)] = stamp, library if library and library.rootmap else None
    return kept[1]


def _matches_rules(name: str, rules_text: str) -> bool:
    return any(fnmatch.fnmatchcase(name, r) for r in rules_text.splitlines() if r)


def _rootmap_suppressed(library: Library, name: str) -> bool:
    """Whether genreflex ``rootmap="false"`` suppresses ``name`` from autoloading."""
    no_rm = library.attributes.get("__no_rootmap__", {}).get("rules", "")
    if not no_rm:
        return False
    if _matches_rules(name, no_rm):
        return True
    pat_text = library.attributes.get("__patterns__", {}).get("rules", "")
    return bool(pat_text) and not _matches_rules(name, pat_text)


def provides(library: Library, name: str) -> bool:
    """Whether ``library`` declares ``name`` at its top: a class, function, namespace or
    enumeration - what its rootmap makes it loadable for. A library built with no rootmap
    never reaches here: ``_indexed`` keeps it out, so asking for one of its classes prints
    the missing-dictionary warning rather than finding the library.
    """
    if _rootmap_suppressed(library, name):
        return False
    if name in library.names or any(each.get("name") == name for each in library.enums):
        return True
    if "::" in name:
        return name in library.classes or _contains(library.namespaces, name)
    return any(each.split("::")[0] == name for each in library.classes)


def _contains(scope: dict[str, Any], name: str) -> bool:
    """Check a complete qualified name without triggering another lookup."""
    parts = name.split("::")
    for part in parts[:-1]:
        inside = scope.get(part)
        if isinstance(inside, CxxNamespace):
            inside = vars(inside)
        if not isinstance(inside, dict):
            return False
        scope = inside
    return parts[-1] in scope


def _candidates() -> list[Path]:
    return [path for place in search_directories() for path in sorted(place.glob(f"*{SUFFIX}"))]


#: The names nothing on the search path provides, and the libraries that were there when it
#: was asked: a name is looked for again only once the search path holds another library, so
#: that a macro asking for a class nobody has does not list the directories again each time.
UNPROVIDED: dict[str, tuple[tuple[str, int], ...]] = {}


#: The libraries being autoloaded now: a name their own Python looks up finds no other.
AUTOLOADING: set[str] = set()


def autoload(name: str) -> bool:
    """Load the library on the search path that provides ``name``; whether it is declared now."""
    bare = name.partition("<")[0].strip().removeprefix("::")
    return _providing_loaded(bare) and _contains(DECLARED, bare)


def autoload_enum(name: str) -> bool:
    """Load the library providing the enumeration ``name``; whether the table holds it now.

    ``TEnum::GetEnum`` autoloads as ``TClass::GetClass`` does, by the enumeration's own name -
    a rootmap lists an enumeration a dictionary was built for, here as the library's
    ``enums`` - so a program asking for one no header has yet declared finds it (roottest's
    ``qualifiedNames`` never loads its dictionary).
    """
    from ...pyroot.core.troot import find_enum

    return _providing_loaded(name) and find_enum(name) is not None


def _autoload_from_searched(name: str, searched: tuple[tuple[str, int], ...]) -> bool:
    """Scan indexed libraries in ``searched`` and autoload the first one providing ``name``."""
    for key, _stamp in searched:
        if not key.endswith(SUFFIX):
            continue
        library = None if key in LOADED or key in AUTOLOADING else _indexed(Path(key))
        if library is not None and provides(library, name):
            return _autoloaded(key, library)
    return False


def _providing_loaded(name: str) -> bool:
    """Load the library on the search path that provides ``name``; whether one was loaded."""
    if name.startswith("_"):
        return False
    if _mapped_loaded(name):
        return True
    searched = _searched()
    if UNPROVIDED.get(name) == searched:
        return False
    if _autoload_from_searched(name, searched):
        return True
    UNPROVIDED[name] = searched
    return False


def _searched() -> tuple[tuple[str, int], ...]:
    """The libraries and rootmap files on the search path now, each with its stamp: what a
    name is looked for among, and what tells one search from an earlier one whose answer may
    differ - a library added, removed or rewritten, or a rootmap written beside it."""
    found: list[tuple[str, int]] = []
    for place in search_directories():
        for suffix in (SUFFIX, ROOTMAP_SUFFIX):
            for path in sorted(place.glob(f"*{suffix}")):
                try:
                    found.append((str(path.resolve()), path.stat().st_mtime_ns))
                except OSError:  # a file that went away while the directory was read
                    continue
    return tuple(found)


def _autoloaded(key: str, library: Library) -> bool:
    """Load ``library`` as autoloading does: a name its own Python looks up finds no other."""
    AUTOLOADING.add(key)
    try:
        load_library(library)
    finally:
        AUTOLOADING.discard(key)
    return True


# -- rootmap files: what a directory says of its libraries, written by hand ----------------

#: The suffix of ROOT's rootmap files, which sit on the dynamic path beside the libraries.
ROOTMAP_SUFFIX = ".rootmap"

#: What a rootmap section lists a library's names as. Its ``header`` lines, its comments and
#: the forward declarations before the first section say nothing of where a name is.
MAPPED = ("class", "namespace", "typedef", "enum")

#: Each rootmap file seen on the search path: when it was read, and the library it says each
#: name is in.
ROOTMAPS: dict[str, tuple[int, dict[str, str]]] = {}
#: Header-to-library mappings parsed from ``header <name>`` lines in ``.rootmap`` files.
ROOTMAP_HEADERS: dict[str, tuple[int, dict[str, str]]] = {}


def parse_rootmap_headers(text: str) -> dict[str, str]:
    """Extract ``header <name> -> library`` entries from a ROOT ``.rootmap`` file."""
    found: dict[str, str] = {}
    library = ""
    for line in map(str.strip, text.splitlines()):
        kind, _, listed = line.partition(" ")
        if line.startswith("["):
            library = "".join(line[1:].partition("]")[0].split()[:1])
        elif library and kind == "header":
            header = listed.strip().strip('"').strip("'")
            if header:
                found.setdefault(header, library)
                found.setdefault(Path(header).name, library)
    return found


def _rootmap_headers(path: Path) -> dict[str, str]:
    """Cached ``header -> library`` table for the rootmap file at ``path``."""
    try:
        stamp = path.stat().st_mtime_ns
        kept = ROOTMAP_HEADERS.get(str(path))
        if kept is None or kept[0] != stamp:
            mapping = parse_rootmap_headers(path.read_text(errors="replace"))
            kept = ROOTMAP_HEADERS[str(path)] = stamp, mapping
    except OSError:
        return {}
    return kept[1]


def _rootmap_classes(path: Path) -> list[tuple[str, str]]:
    """``(class_name, library)`` pairs listed in a ``.rootmap`` file."""
    found: list[tuple[str, str]] = []
    library = ""
    try:
        lines = path.read_text(errors="replace").splitlines()
    except OSError:
        return found
    for line in map(str.strip, lines):
        if line.startswith("["):
            library = "".join(line[1:].partition("]")[0].split()[:1])
        elif library and line.startswith("class "):
            found.append((line[6:].strip(), library))
    return found


def warn_duplicate_rootmaps() -> None:
    """Warn as ``TInterpreter::ReadRootmapFile`` does when two rootmaps map a class differently."""
    from ...pyroot.core.messages import message

    seen: dict[str, str] = {}
    for place in search_directories():
        for file in sorted(place.glob(f"*{ROOTMAP_SUFFIX}")):
            label = f"./{file.name}" if place == Path(".") else str(file)
            for cls, lib in _rootmap_classes(file):
                prev = seen.get(cls)
                if prev is None:
                    seen[cls] = lib
                elif prev != lib:
                    message(
                        "Warning",
                        "TInterpreter::ReadRootmapFile",
                        f"While processing {label}, class {cls} was found to be associated to "
                        f"{lib} although it is already associated to {prev}",
                    )


def autoload_header(header: str) -> bool:
    """Autoload the library a ``.rootmap`` maps ``header`` to on ``#include``."""
    short = Path(str(header)).name
    loaded_any = False
    for place in search_directories():
        for file in sorted(place.glob(f"*{ROOTMAP_SUFFIX}")):
            table = _rootmap_headers(file)
            lib = table.get(str(header)) or table.get(short)
            if lib and load(lib) >= 0:
                loaded_any = True
    return loaded_any


def parse_rootmap(text: str, *, qualified: bool = False) -> dict[str, str]:
    """What a rootmap file says: for each name a program may ask for, the library it is in.

    A section opens with its library in brackets - ``[ libFoo ]``, the first one named when
    it names the libraries that one needs too - and lists what the library provides a line
    each. A name is asked for by its outermost part: ``ns1::ns2::A`` and ``namespace ns1``
    are both found as ``ns1``, and ``myClass<double>`` as the template ``myClass``.
    """
    found: dict[str, str] = {}
    library = ""
    for line in map(str.strip, text.splitlines()):
        kind, _, listed = line.partition(" ")
        if line.startswith("["):
            library = "".join(line[1:].partition("]")[0].split()[:1])
        elif library and kind in MAPPED:
            name = listed.partition("<")[0].strip()
            found.setdefault(name.partition("::")[0], library)
            if qualified:
                found.setdefault(name, library)
    return found


def _rootmap(path: Path) -> dict[str, str]:
    """What the rootmap file at ``path`` says, read once while it is unchanged."""
    try:
        stamp = path.stat().st_mtime_ns
        kept = ROOTMAPS.get(str(path))
        if kept is None or kept[0] != stamp:
            mapping = parse_rootmap(path.read_text(errors="replace"), qualified=True)
            kept = ROOTMAPS[str(path)] = stamp, mapping
    except OSError:
        return {}
    return kept[1]


def _mapped(name: str) -> Iterator[Path]:
    """The libraries the rootmap files on the search path say ``name`` is in, that are there."""
    for place in search_directories():
        for file in sorted(place.glob(f"*{ROOTMAP_SUFFIX}")):
            said = _rootmap(file).get(name)
            path = find(said) if said else None
            if path is not None:
                yield path


def _mapped_loaded(name: str) -> bool:
    """Load the library a rootmap file on the search path says ``name`` is in; whether one was.

    This is what makes a dictionary built with no rootmap of its own loadable for a class:
    roottest builds several that way and puts a rootmap written by hand beside them.
    """
    for path in _mapped(name):
        key = str(path.resolve())
        library = None if key in LOADED or key in AUTOLOADING else read(path)
        if library is not None:
            return _autoloaded(key, library)
    return False
