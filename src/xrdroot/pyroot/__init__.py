"""``import xrdroot.pyroot as ROOT``: ROOT's own names, over this library's objects.

    >>> import xrdroot.pyroot as ROOT
    >>> h = ROOT.TH1D("h", "a histogram", 10, 0, 1)
    >>> h.Fill(0.25)
    3
    >>> h.GetBinContent(3), h.GetEntries()
    (1.0, 1.0)

A PyROOT script is written against a namespace of ROOT's classes, with ROOT's
names, argument orders and defaults, and prints what ROOT prints. This is that
namespace: each class a thin wrapper keeping the xrdroot object it stands for
in ``._xrd``, so what a script builds is a :class:`~xrdroot.Histogram`,
:class:`~xrdroot.Graph` or :class:`~xrdroot.Function` underneath, written,
fitted and drawn by the rest of the library.

The namespace is put together from :data:`SUBMODULES`, each a module under
this package re-exporting its ``__all__``; a module listed but not there -
another part of the kit not yet installed - is passed over, so the list can
name every part and the namespace holds what there is. A name ROOT has and
this does not is refused by name, so a script that reaches for one fails
saying which.
"""

from __future__ import annotations

import importlib
import importlib.util
import typing as _typing  # not ``Any``: ``ROOT.Any`` is ``ROOT::VecOps::Any``

from ..pycxx.variables import VARIABLES as _VARIABLES

#: The modules gathered when the namespace is imported: what a macro that reads a tree,
#: fills a histogram or draws a canvas reaches - nearly every macro ROOT's own tests run.
EAGER = (
    "core",
    "stl",
    "classes",
    "stringutils",
    "trees",
    "graphics",
    "mathsfit",
)

#: The modules gathered when a name one of them exports is first asked for: RooFit, RooStats,
#: TMVA, the spectra, the geometry and the rest, which a macro names or does not name. They
#: are a third of the namespace's modules and a fifth of a second of every command that never
#: says one of their names.
LATER = (
    "rdf",
    "graphics.ratioplot",
    "graphics.widgets",
    "graphics.guiconstants",
    "graphics.views3d",
    "graphics.polar",
    "graphics.polargraph",
    "graphics.qqplot",
    "graphics.parallel",
    "graphics.gl5d",
    "graphics.spider",
    "graphics.graphstruct",
    "graphics.texec",
    "graphics.cutg",
    "roofit",
    "roostats",
    "tcut",
    "th2poly",
    "xmlengine",
    "xmldom",
    "particles",
    "vectors",
    "linalg",
    "quadp",
    "minuit2",
    "unfold",
    "foam",
    "limits",
    "splots",
    "unuran",
    "fitshdu",
    "graphics.imagepalette",
    "graphics.images",
    "graphics.imagedump",
    "tmva",
    "mlp",
    "histv7",
    "ntuple",
    "rcanvas",
    "eve7",
    "rfile",
    "spectra.tspectrum",
    "spectra.tspectrum2",
    "spectra.transforms",
    "spectra.fits",
    "geom",
    "geom.legacy",
    "geom.legacyshapes",
    "numbadeclare",
    "pythonizing",
    "_pythonization",
    "uhi",
    "cmdlineutils",
    "sql",
    "web",
    "foreign",
)

#: The modules the namespace is made from, in order: a later one's name wins.
SUBMODULES = [*EAGER, *LATER]

#: The names gathered so far, in the order they were gathered: ``__all__``, which is asked
#: for by ``from ROOT import *`` and by ``dir``, and only then has to hold every name.
_EXPORTED: list[str] = []


def _gather(
    namespace: dict[str, _typing.Any] | None = None,
    modules: _typing.Sequence[str] | None = None,
) -> list[str]:
    """Import each listed module that exists and put its ``__all__`` in ``namespace``.

    Without a namespace given it is this module's own, and the names gathered
    join the ones :data:`_EXPORTED` holds.
    """
    into = globals() if namespace is None else namespace
    exported: list[str] = []
    for module in SUBMODULES if modules is None else modules:
        if importlib.util.find_spec(f"{__name__}.{module}") is None:
            continue
        found = importlib.import_module(f"{__name__}.{module}")
        for name in getattr(found, "__all__", ()):
            into[name] = getattr(found, name)
            exported.append(name)
    if namespace is None:
        fresh = [name for name in dict.fromkeys(exported) if name not in _EXPORTED]
        _EXPORTED.extend(fresh)
    return exported


_gather(modules=EAGER)

#: Have the modules the namespace holds only some of been gathered yet?
_gathered_all = False


def _gather_later() -> None:
    """Gather the modules the namespace has not, once: the rest of ROOT's own namespaces."""
    global _gathered_all
    if not _gathered_all:
        _gathered_all = True
        _gather(modules=LATER)

#: The names a script's first touch of the interpreter brings in: ROOT initialises its C++ side
#: then, and cppyy with it, which is why ``import ROOT`` alone does not.
_LAZY = {"gInterpreter"}


def _session_class(name: str) -> _typing.Any:
    """``ROOT.TRint`` and ``ROOT.TApplication``: the one class the host runs a session in.

    Both names are the host's ``TApplication``, reached through the
    ``interpreter.application_class`` provider - the only road up from this namespace -
    and read the first time a program asks for them, as ``gInterpreter`` is: the
    namespace's gather must not touch the provider, because it runs while the modules
    are still importing and the component-isolation child blocks the interpreter's
    import there. Bound into the namespace once read, as ROOT initialises it once.
    """

    from .. import plugins

    offered = plugins.require("interpreter.application_class")
    globals()[name] = offered
    return offered
globals().pop("gInterpreter", None)


def _interpreter() -> _typing.Any:
    """``ROOT.gInterpreter``: the interpreter, and - as ROOT does on first use - cppyy loaded
    with it, under the name a script's ``sys.modules`` check looks for."""
    import sys

    from .. import plugins

    offered = plugins.lookup("root.cppyy")
    if offered is not None:  # a kit without the binding still has the interpreter
        sys.modules.setdefault("cppyy", offered())
    from .core.troot import gInterpreter

    globals()["gInterpreter"] = gInterpreter  # bound now, as ROOT initialises it once
    return gInterpreter


#: ``ROOT.__version__``: the release this namespace follows, as ``gROOT.GetVersion()`` has it.
__version__: str = globals()["gROOT"].GetVersion()


def _session_member(name: str) -> _typing.Any:
    """Lazy ``TRint``, ``TApplication`` and ``gApplication`` bindings.

    ``gApplication`` is the host's one application - the object a ``root`` session
    restarts as its ``TRint`` and hands every macro - not one made here: a second
    application would be the one a script saw, and not the one ``root`` runs.
    """
    if name == "gApplication":
        from .. import plugins

        application = plugins.require("interpreter.application")
        globals()["gApplication"] = application
        return application
    if name == "vdt":
        return globals().setdefault("vdt", _Vdt())
    if name == "CPyCppyy":
        from .. import plugins

        offered = plugins.lookup("root.cppyy")
        if offered is not None:
            return offered().gbl.CPyCppyy
        raise AttributeError("ROOT has CPyCppyy; xrdroot.pyroot does not yet")
    return _session_class(name)


#: The fast maths ``ROOT.vdt`` offers when ROOT is built with VDT (it is).
_VDT_NAMES = (
    "fast_exp",
    "fast_log",
    "fast_sin",
    "fast_cos",
    "fast_tan",
    "fast_asin",
    "fast_acos",
    "fast_atan",
)


class _Vdt:
    """``vdt::``: ROOT's vectorised maths library, reached through ``ROOT.vdt``."""

    def __getattr__(self, name: str) -> _typing.Any:
        if name in _VDT_NAMES:
            from ..cppstd import cmath

            found = getattr(cmath, name)
            setattr(self, name, found)
            return found
        raise AttributeError(f"vdt has {name}; xrdroot does not yet")

    def __repr__(self) -> str:
        return "<namespace vdt>"


def __getattr__(name: str) -> _typing.Any:
    """A variable a macro declared; a name one of the modules the namespace has not gathered
    yet exports; what C++ run so far declared by that name; an object ``gROOT`` finds by it, as
    PyROOT falls back to - ``ROOT.h1``, a geometry's ``ROOT.YK01`` - or else a name ROOT has
    and this namespace does not yet."""
    if name in _VARIABLES:
        return _VARIABLES[name].read()  # a macro's own, whatever ROOT has by that name
    if name in _LAZY:
        return _interpreter()
    if name in ("TRint", "TApplication", "gApplication", "CPyCppyy", "vdt"):
        return _session_member(name)
    if name == "__all__":
        _gather_later()
        globals()["__all__"] = _EXPORTED  # asked for once, and an attribute from now on
        return _EXPORTED
    if not name.startswith("_"):
        if not _gathered_all:
            _gather_later()
            found = globals().get(name)
            if found is not None:
                return found
        found = _searched(name)
        if found is not None:
            return found
    raise AttributeError(f"ROOT has {name}; xrdroot.pyroot does not yet")


def __dir__() -> list[str]:
    """Every name the namespace offers: asked for them, it gathers the ones it has not."""
    _gather_later()
    return sorted(globals())


def memset(memory: _typing.Any, value: int = 0, count: int = 1) -> _typing.Any:
    """``memset(memory, value, count)``: C's own, which ROOT's namespace has by that name.

    A translated constructor zeroes a ``char`` array with it - ``memset(fName, 0,
    sizeof(fName))`` - and the name is ROOT's because the macro declares nothing of it, so
    it is looked up in the namespace rather than in a library. Memory ``new char[n]`` hands
    out is filled where it lies, as C fills it, and given back. A ``char name[N]`` is a
    Python ``str``, which no write reaches in place: the text the fill leaves is returned
    for the variable to keep, as ``strcpy``'s is, and a fill that would run past the
    characters the ``str`` holds - whose capacity a ``str`` does not carry - is refused
    rather than guessed at.
    """
    import numpy as np  # only this function needs the array a char buffer is

    from ..cppstd.buffers import put_char  # below this component, asked for when needed
    from ..errors import UnsupportedFeatureError

    filled, length = int(value) & 0xFF, int(count)
    if isinstance(memory, np.ndarray):
        if min(length, memory.size) > 0:  # the first as a char is stored, and the rest from it
            put_char(memory, 0, filled)
            memory[:length] = memory[0]
        return memory
    text = str(memory)
    if filled and length > len(text):
        raise UnsupportedFeatureError(
            f"memset cannot fill {length} bytes over the {len(text)} characters this char "
            "array holds: a char[N] is a Python str here, which keeps no capacity past the "
            "characters it holds, so a fill running past them has no memory to land in. "
            "Fill the characters the array holds, or use memory from new char[N] instead"
        )
    written = (chr(filled) if filled else "\\0") * min(length, len(text)) + text[length:]
    return written.split("\\0")[0]


def XXH3_64bits(source: _typing.Any, length: _typing.Any) -> int:
    """``XXH3_64bits(ptr, len)``: the 64-bit XXH3 hash of the bytes a pointer names.

    ROOT's unit tests recompute the checksum of a file section to make a file that a newer
    version of ROOT would have written - ``XXH3_64bits(buf, sectionLen)`` over the bytes
    they have just patched - and RNTuple's own checksums are the same function's, which
    :func:`xrdroot.pyntuple.checksum.xxh3_64` already computes. The pointer is whatever a
    translated program has for one: memory from ``new char[n]`` or ``MakeUninitArray``, a
    ``Cell`` a macro handed out by address, or a ``str``.
    """
    from ..errors import UnsupportedFeatureError
    from ..rntuple.checksum import xxh3_64

    count = int(length)
    memory = getattr(source, "value", source)  # a Cell's value is the number it holds
    if isinstance(memory, str):
        return int(xxh3_64(memory.encode("latin-1")[:count]))
    try:
        raw = _as_bytes(memory)
    except (TypeError, ValueError):
        raise UnsupportedFeatureError(
            f"XXH3_64bits was given a {type(source).__name__}, which is no memory this "
            "namespace can read bytes from; give the array, the Cell or the str a C "
            "pointer would name"
        ) from None
    return int(xxh3_64(raw[:count]))


def _as_bytes(memory: _typing.Any) -> bytes:
    """The bytes of memory a pointer names, element by element as its dtype lays them out."""
    import numpy as np

    return bytes(np.asarray(memory).view(np.uint8).tobytes())


def _standard(name: str) -> _typing.Any:
    """What ``std`` calls by that name, which cppyy finds in C++'s global scope too:
    ``ROOT.istringstream`` is ``ROOT.std.istringstream``, and the C library's unqualified
    spellings - ``labs``, ``div`` - are the functions ``std`` itself holds.  A manipulator
    is not found so - ROOT has no ``ROOT.endl`` - and the algorithm names are the
    translator's own rewrites, not functions ``std`` holds, which is why ``ROOT.sort``
    answers nothing."""
    from ..cppstd.streams import Manipulator

    found = getattr(globals()["std"], name, None)
    if found is None:
        # ``using namespace std::chrono;`` brings its members in unqualified, which the
        # resolution of a bare ``duration_cast`` looks for in the runtime's own chrono.
        from pycxx.std.chrono import chrono as _chrono

        found = getattr(_chrono, name, None)
    return None if isinstance(found, Manipulator) else found


def _searched(name: str) -> _typing.Any:
    """A public name the namespace does not hold itself, from wherever else it may be - C++'s
    own first, in PyROOT as in C++: a function the session declared is the one called, at each
    of a data frame's rows, whatever histogram shares its name."""
    for search in (
        _declared,
        globals()["gROOT"].FindObject,
        _autoloaded,
        _standard,
        _roofit_global,
    ):
        found = search(name)
        if found is not None:
            return found
    return None


def _roofit_global(name: str) -> _typing.Any:
    """``SharedOffset``: ROOT's global class, which lives with RooFit's wrappers."""
    if name != "SharedOffset":
        return None
    from .roofit.teststatistics import SharedOffset

    return SharedOffset


def _declared(name: str) -> _typing.Any:
    """What C++ run so far declared by that name - a macro, ``Declare``, a library loaded."""
    from ..pycxx.runtime.namespace import DECLARED
    from .pythonizing import looked_up

    for each in (name, name + "_"):  # ``compile_``: a C++ name a Python builtin also has
        if each in DECLARED:
            return looked_up(DECLARED[each], name)
    return None


def _autoloaded(name: str) -> _typing.Any:
    """What the library on the search path that provides ``name`` declares by it, loaded."""
    from .core.troot import _translator, gInterpreter

    autoload = _translator("autoload") if gInterpreter.autoloading else None
    return _declared(name) if autoload is not None and autoload(name) else None
