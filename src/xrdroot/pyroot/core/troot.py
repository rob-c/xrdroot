"""``gROOT``: ROOT's session - memory, the lists of what is open, and batch mode.

``gROOT`` is the top directory: what a script makes before opening a file is
kept there, and it keeps the lists ROOT keeps - the files open, the canvases,
the functions made, the styles - so ``FindObject`` finds by name what a
script made. Beneath it is :data:`xrdroot.session.gROOT`, the session the
rest of this library shares, reached as ``gROOT._xrd``.

Running C++ - ``ProcessLine``, ``Macro``, ``LoadMacro`` - is the translator's
business, :mod:`xrdroot.pycint`, reached through the ``interpreter.*``
providers of :mod:`xrdroot.plugins` when it is installed - it is built on
this namespace, not under it; without it each is refused by name. Everything runs as
ROOT's ``-b`` does:
batch mode, no windows, whatever ``SetBatch`` was told.
"""

from __future__ import annotations

import importlib
import importlib.util
import os
import re
import shlex
import sys
import warnings
from collections.abc import Callable
from typing import Any

from ... import plugins, stdio
from ...cppstd.cells import Cell
from ...errors import MissingMacroError, UnsupportedFeatureError
from . import macrofiles
from .collections import THashList, TList
from .directories import TDirectory, current_directory, set_current
from .messages import Error, message
from .objects import TNamed, TObject
from .objecttable import TObjectTable
from .paths import ETC, expanded, tutorials
from .strings import TString

__all__ = ["TROOT", "gROOT", "gDebug", "gCling", "gInterpreter", "gObjectTable", "TInterpreter",
           "set_line_processor", "SetHeuristicMemoryPolicy", "TEnum", "TEnumConstant",
           "TListOfEnums", "class_enums", "TListOfEnumsWithLock", "find_enum", "note_enum",
           "TGlobal"]

#: ``gObjectTable``: ROOT's table of the objects its own start-up made and holds -
#: printed by a macro that asks for it before leaving (``formula1``), counted by a
#: leak belt that wants to see that nothing of its own stayed behind.
gObjectTable = TObjectTable()

#: ``gDebug``: ROOT's debug level, which a macro sets to have ROOT print more of what it does.
#: Nothing here prints more for it, but the name is set and read back, which is all a macro
#: that raises it around its own work asks for.
gDebug = 0

#: ROOT's release the namespace follows - the oracle it is checked against - two ways more.
RELEASE = "6.40.04"
VERSION_INT = 64004
VERSION_CODE = (6 << 16) + (40 << 8) + 4
#: ``TROOT::GetVersionDate``: the day 6.40.04 was released, as ROOT writes it - YYYYMMDD,
#: which is why a macro compares it with a number (``< 20030406`` means "older than 2003").
VERSION_DATE = 20260827
#: ``TROOT::GetVersionTime``: the release's time of day, as ROOT writes it - HHMMSS. ROOT's
#: own is the compiler's ``__TIME__``, which for the 6.40.04 build this follows is 0.
VERSION_TIME = 0


def release() -> str:
    """``gROOT->GetVersion()``, for what writes it beneath the namespace: an HS3 document."""
    return RELEASE


#: Whatever runs a line of C++ once the translator installs it with
#: :func:`set_line_processor`.
_PROCESSOR: list[Callable[..., Any]] = []


def set_line_processor(fn: Callable[..., Any] | None) -> None:
    """Install what ``ProcessLine`` runs a line of C++ with; ``None`` takes it out."""
    _PROCESSOR[:] = [] if fn is None else [fn]


#: The package the translator is, whose absence refuses C++ by name.
_TRANSLATOR = "xrdroot.pycint"

#: The translator's functions this namespace calls, each found through its provider.
_PROVIDED: dict[str, Callable[[], Any]] = {
    "process_line": lambda: plugins.lookup("interpreter.process_line"),
    "process_line_fast": lambda: plugins.lookup("interpreter.process_line_fast"),
    "run_source": lambda: plugins.lookup("interpreter.run_source"),
    "define": lambda: plugins.lookup("interpreter.define"),
    "current_macro": lambda: plugins.lookup("interpreter.current_macro"),
    "load_library": lambda: plugins.lookup("interpreter.load_library"),
    "loaded_libraries": lambda: plugins.lookup("interpreter.loaded_libraries"),
    "unload_library": lambda: plugins.lookup("interpreter.unload_library"),
    "compile_macro": lambda: plugins.lookup("interpreter.compile_macro"),
    "autoload": lambda: plugins.lookup("interpreter.autoload"),
    "autoload_enum": lambda: plugins.lookup("interpreter.autoload_enum"),
    "global_data_member": lambda: plugins.lookup("interpreter.global_data_member"),
}


def _translator(name: str) -> Any:
    """The translator's function ``name``, through its provider - or ``None`` without it."""
    try:
        return _PROVIDED[name]()
    except AttributeError:  # a translator that has no such function
        return None
    except ModuleNotFoundError as why:  # no translator - but not one failing to load
        if not str(why.name).startswith(_TRANSLATOR):
            raise
        return None


#: What ROOT says a missing macro of ``.x`` is reported by.
_EXECUTING = "TApplication::ExecuteFile"

#: A line that declares a namespace, as ``gInterpreter->ProcessLine("namespace Detail {}")``.
_NAMESPACE_DECLARATION = re.compile(r"^\s*namespace\s+([A-Za-z_]\w*)\s*(?:\{|$)")


def _note_namespace_refresh(line: str) -> None:
    """ROOT's ``TInterpreter::RefreshClassInfo`` error on a namespace a TClass already names.

    ``TClass::GetClass("Detail")`` makes ROOT's interpreter keep a classInfo for the name,
    and declaring the namespace again asks it to refresh that classInfo although the
    declaration is not a type - ROOT reports the mismatch and carries on."""
    found = _NAMESPACE_DECLARATION.match(line)
    if found is None:
        return
    from .reflection import LOADED_CLASSES

    name = found.group(1)
    if name in LOADED_CLASSES:
        Error("TInterpreter::RefreshClassInfo",
              "Should not need to update the classInfo a non type decl: %s", name)


def _processor(what: str) -> Callable[..., Any]:
    """The translator's ``process_line``, found or loaded, or a refusal naming it."""
    if not _PROCESSOR:
        found = _translator("process_line")
        if found is not None:
            set_line_processor(found)
    if not _PROCESSOR:
        raise UnsupportedFeatureError(
            f"{what} runs C++, and xrdroot.pycint - the C++ translator that would run it - is "
            f"not installed"
        )
    return _PROCESSOR[0]


def _fast_processor(what: str) -> Callable[..., Any]:
    """The translator's ``process_line_fast``, whose run is silent where cling's prompt echoes -
    or, for a translator that has only the one, what ``ProcessLine`` runs."""
    found = _translator("process_line_fast")
    return found if found is not None else _processor(what)


def _line_run(run: Callable[..., Any], line: str) -> Any:
    """What ``run`` makes of ``line``, and standard output flushed as cling flushes it after a
    line it executes. ``.L`` and the prompt's other commands execute none, but for ``.x``."""
    try:
        return run(line)
    finally:
        if not line.lstrip().startswith(".") or line.lstrip()[1:2] in ("x", "X"):
            stdio.executed()


def _graphics(*path: str) -> Any:
    """What the graphics part of the kit has at ``path`` - or ``None`` without it.

    Each step is an attribute, or a submodule of that name imported when the
    package has not imported it itself.
    """
    name = "xrdroot.pyroot.graphics"
    if importlib.util.find_spec(name) is None:
        return None
    found: Any = importlib.import_module(name)
    for part in path:
        found = getattr(found, part, None) or _submodule(f"{name}.{part}")
        name = f"{name}.{part}"
        if found is None:
            return None
    return found


def _submodule(name: str) -> Any:
    try:
        return importlib.import_module(name)
    except ImportError:
        return None


#: The names every translation starts with - its runtime's - which a declaration does not add.
_PRELUDE: dict[str, Any] = {}


# -- the interpreter's enumerations ---------------------------------------------------

#: ``kInt_t`` in ROOT's ``EDataType``: the type an ``enum class`` with no type of its own is
#: stored as, and the one an unscoped enum gets when one of its values is negative.
K_INT = 3

#: ``kUInt_t``: the type clang gives an unscoped enumeration with no type of its own whose
#: enumerators are all non-negative, which is what ROOT reports for ``enum E {kA, kB}``.
K_UINT = 13

#: The integer types an enumeration is declared with - ``enum E : short`` - in ROOT's
#: ``EDataType`` codes, as the 6.40.04 oracle answers them: ``char`` 1, ``unsigned char``
#: 11, ``short`` 2, ``unsigned short`` 12, ``int`` 3, ``unsigned int`` 13, ``long`` 4,
#: ``unsigned long`` 14, ``long long`` 16, ``unsigned long long`` 17, ``bool`` 18.
UNDERLYING_TYPES = {
    "bool": 18, "Bool_t": 18,
    "char": 1, "signed char": 1, "Char_t": 1, "int8_t": 1,
    "unsigned char": 11, "UChar_t": 11, "uint8_t": 11,
    "short": 2, "signed short": 2, "short int": 2, "signed short int": 2,
    "Short_t": 2, "int16_t": 2,
    "unsigned short": 12, "unsigned short int": 12, "UShort_t": 12, "uint16_t": 12,
    "int": 3, "signed int": 3, "signed": 3, "Int_t": 3, "int32_t": 3,
    "unsigned int": 13, "unsigned": 13, "UInt_t": 13, "uint32_t": 13,
    "long": 4, "signed long": 4, "long int": 4, "signed long int": 4, "Long_t": 4,
    "unsigned long": 14, "unsigned long int": 14, "ULong_t": 14,
    "long long": 16, "signed long long": 16, "long long int": 16,
    "Long64_t": 16, "int64_t": 16,
    "unsigned long long": 17, "unsigned long long int": 17,
    "ULong64_t": 17, "uint64_t": 17,
}  # fmt: skip


def _underlying_type(written: str, items: list[tuple[str, int]], scoped: bool) -> int:
    """The ``EDataType`` code of the type the enumeration is stored as.

    A declaration with a type of its own - ``enum E : short`` - is stored as that type. One
    without is stored as the type clang picks for it, which the 6.40.04 oracle answers:
    ``unsigned int`` when the enumeration is unscoped and every enumerator is non-negative,
    and ``int`` otherwise - an ``enum class`` does not take its values through the scope,
    so clang gives it ``int``.
    """
    declared = UNDERLYING_TYPES.get(" ".join(written.split()))
    if declared is not None:
        return declared
    if scoped or any(value < 0 for _, value in items):
        return K_INT
    return K_UINT

#: ``gROOT``'s ``fEnums``: every enumeration the interpreter has declared so far, by
#: qualified name, in the order declared. ROOT keeps this table in ``TROOT`` because an
#: enumeration is the interpreter's, not a dictionary's: what a class asks for with
#: ``TClass::GetListOfEnums`` is the part of it that class owns.
_ENUMS: dict[str, TEnum] = {}


class TEnumConstant(TObject):
    """``TEnumConstant``: one enumerator - its name and its value - as a ``TEnum`` holds it."""

    def __init__(self, name: str, value: int, enum: TEnum | None = None) -> None:
        super().__init__()
        self._constant = str(name)
        self._value = int(value)
        self._enum = enum

    def GetName(self) -> str:
        return self._constant

    def GetTitle(self) -> str:
        """``GetTitle``: the enum's title, which ROOT gives each of its constants too."""
        return "" if self._enum is None else self._enum.GetTitle()

    def GetValue(self) -> int:
        return self._value

    def GetEnum(self) -> TEnum | None:
        return self._enum


class TEnum(TNamed):
    """``TEnum``: one enumeration of the interpreter's - its name, the comment ROOT keeps as
    its title, and its constants in the order written.

    A ``TEnum`` is made by :func:`note_enum` as the C++ declaring it is run, and kept in
    :data:`_ENUMS`; ``TEnum::GetEnum`` and ``gROOT.GetListOfEnums`` are how a program finds
    it again.
    """

    def __init__(self, name: str, items: Any = (), title: str = "", underlying: int = K_INT,
                 scoped: bool = False, owner: str = "") -> None:  # fmt: skip
        super().__init__(str(name), str(title))
        self._items = [(str(item), int(value)) for item, value in items]
        self._underlying = int(underlying)
        self._scoped = bool(scoped)
        self._owner = str(owner)

    def GetConstants(self, load: bool = True) -> THashList:
        """``GetConstants``: the constants, in the ``THashList`` ROOT keeps them in.

        The list is made once and then handed back, so a constant a program is holding is
        still the one the enum answers with after the enum has been looked up again - which
        is what roottest's ``execEnumsTest`` compares addresses for.
        """
        held: THashList | None = self.__dict__.get("_constants")
        if held is None:
            held = THashList()
            for item, value in self._items:
                held.Add(TEnumConstant(item, value, self))
            self.__dict__["_constants"] = held
        return held

    def GetConstant(self, name: Any) -> TEnumConstant | None:
        """``GetConstant``: the constant of that name, ``nullptr`` if the enum has none."""
        found = self.GetConstants().FindObject(str(name))
        return found if isinstance(found, TEnumConstant) else None

    def GetQualifiedName(self) -> str:
        """``GetQualifiedName``: the name as C++ writes it - ``N::namespaceEnum``, else the
        name alone for an enumeration of the global namespace."""
        return f"{self._owner}::{self._name}" if self._owner else self._name

    def GetUnderlyingType(self) -> int:
        """``GetUnderlyingType``: the ``EDataType`` code of the integer type the enum is
        stored as - the type written after ``:``, or the one clang gives a declaration with
        none, which is ``kUInt_t`` for an unscoped enumeration of non-negative values and
        ``kInt_t`` otherwise."""
        return self._underlying

    def IsScoped(self) -> bool:
        """``IsScoped``: whether it is an ``enum class``, whose constants need its name."""
        return self._scoped

    def IsValid(self) -> bool:
        """``IsValid``: whether this descriptor names a real enumeration."""
        return bool(self._name)

    def Property(self) -> int:
        """``Property``: ``EProperty`` bits for an enumeration (and scoped flag)."""
        from .reflection import kIsEnum, kIsScopedEnum

        return kIsEnum | (kIsScopedEnum if self._scoped else 0)

    def GetClass(self) -> Any:
        """``GetClass``: the ``TClass`` of the class or namespace owning the enum, or
        ``nullptr`` for one of the global namespace - which no class describes."""
        if not self._owner:
            return None
        from .reflection import TClass

        return TClass.GetClass(self._owner, False)

    #: ``TEnum::ESearchAction``: what a lookup may do when the table does not hold the enum,
    #: in ROOT 6.40's names and values - so a program that passes one by number, as C++
    #: code does when it casts, gets what ROOT does with that number.
    kNone = 0
    kAutoload = 1
    kInterpLookup = 2
    kALoadAndInterpLookup = 3
    #: ROOT 5's name for :attr:`kNone`, which some code written against it still uses.
    kNoAutoload = kNone

    @staticmethod
    def GetEnum(name: Any, action: Any = kALoadAndInterpLookup) -> TEnum | None:
        """``TEnum::GetEnum``: the enumeration C++ calls ``name``, looked up as written.

        ``name`` is the enumeration's name as C++ writes it - ``myns::E`` - or its
        ``std::type_info``, ROOT's other overload, whose spelled name is what the table is
        keyed by. ``action`` is ROOT's ``ESearchAction``: a lookup that may autoload -
        ``kAutoload`` or ``kALoadAndInterpLookup``, the default, which is what ``GetEnum``
        with no second argument does - loads the library a rootmap lists the enumeration in;
        ``kNone`` and ``kInterpLookup`` ask the interpreter alone, which here is the table.
        """
        spelled = name if isinstance(name, str) else str(name)
        found = find_enum(spelled)
        if found is not None:
            return found
        if action not in (TEnum.kAutoload, TEnum.kALoadAndInterpLookup):
            return None
        return _autoload_enum(spelled)


def _autoload_enum(spelled: str) -> TEnum | None:
    """Load the library a rootmap lists ``spelled`` in, and answer with the enumeration it
    notes - unless the interpreter already has the scope the name is qualified with, which is
    where ROOT looks and goes no further.

    ROOT asks for a library declaring the scope first, then for one declaring the enumeration,
    which is how a class's ``Holder::Mode`` is found before ``Holder`` is. A name with no
    ``::`` in it is in no scope, so the library declaring the enumeration itself is asked for.
    """
    scope = spelled.rpartition("::")[0].strip()
    if scope and _owner_known(scope):
        return None
    load_providing = _translator("autoload_enum")
    if load_providing is None:
        return None
    if scope:
        load_providing(scope)
        found = find_enum(spelled)
        if found is not None:
            return found
    return find_enum(spelled) if load_providing(spelled.strip()) else None


def _owner_known(scope: str) -> bool:
    """Does the interpreter already know the namespace or class ``scope``?

    Every part of it must be here for it to be ROOT's: a declared ``myns`` does not make
    ``myns::inner`` a scope the interpreter has.
    """
    if not scope:
        return False
    from ...pycxx.runtime.namespace import DECLARED

    parts = scope.split("::")
    found = DECLARED.get(parts[0])
    for part in parts[1:]:
        found = getattr(found, part, None) if found is not None else None
    return found is not None


class TGlobal(TNamed):
    """``TGlobal``: an enumerator declared outside every namespace, as the interpreter knows
    it, with the address its value is at.

    ROOT keeps one list of these, ``gROOT->GetListOfGlobals()``, and a program looking for a
    constant a global enumeration declared finds it there and reads it through the address
    (``*(Long64_t*)global->GetAddress()``, which is what roottest's ``execEnumsTest`` does).
    A variable a line declares at the prompt is not in the list yet; ROOT keeps a
    ``TEnumConstant`` for the enumerator of a dictionary's global enumeration and a
    ``TGlobal`` for one a line declares, and here every enumerator is a ``TGlobal``.
    """

    def __init__(self, name: str, title: str = "", typename: str = "int",
                 value: Any = 0, *, address: Any = None) -> None:  # fmt: skip
        super().__init__(str(name), str(title))
        self._typename = str(typename)
        self._address = address if address is not None else Cell(value, str(typename))
        self._from_session: Any = None
        self._from_variables: Any = None

    def GetAddress(self) -> Any:
        """``GetAddress``: where the value is, which a program reads through."""
        return self._address

    def GetTypeName(self) -> str:
        """``GetTypeName``: the type as C++ declares it, ``int`` for a plain enumerator."""
        return self._typename

    GetFullTypeName = GetTypeName

    def Property(self) -> int:
        """``Property``: ``EProperty`` bits for a global constant."""
        from .reflection import kIsConstant, kIsStatic

        return kIsConstant | kIsStatic

    def GetArrayDim(self) -> int:
        return 0

    def GetMaxIndex(self, dim: int) -> int:
        del dim
        return -1


def _global_type_name(key: str, value: Any) -> str:
    """The C++ type of a global, from the session's declaration or its cells."""
    lookup = _translator("global_data_member")
    member = lookup(key) if lookup is not None else None
    if member is not None:
        found = str(member.GetTypeName())
        if found and found != "auto":
            return found
    from ...pycxx.variables import SESSION, VARIABLES

    for table in (SESSION, VARIABLES):
        cell = table.get(key)
        ctype = getattr(cell, "ctype", "")
        if ctype:
            return str(ctype)
    return type(value).__name__


def _variable_address(name: str, variable: Any) -> Any:
    """Where a program's global lives: the cell its declaration made, else the variable itself."""
    module = getattr(variable, "module", None)
    held = module.get(name) if isinstance(module, dict) else None
    return held if isinstance(held, Cell) else variable


def global_constants(owner: str = "") -> list[TGlobal]:
    """A ``TGlobal`` for each enumerator of each enumeration declared in ``owner`` - ``""``
    for the global namespace - in the order they were declared."""
    return [TGlobal(constant.GetName(), "", enum.GetName(), constant.GetValue())
            for enum in _ENUMS.values() if enum._owner == owner
            for constant in enum.GetConstants() if isinstance(constant, TEnumConstant)]  # fmt: skip


class TypedefInfo:
    """``TypedefInfo_t``: one typedef of the session's, and where a walk of them has reached.

    Cling hands a program a handle over its own table of typedefs and steps it with
    ``TypedefInfo_Next``; the table here is the one names are resolved through - ROOT's own
    typedefs and the ones a dictionary or a declaration added - since it is that resolution a
    program walking the table is after. A handle no name has been given walks nothing, which is
    what ROOT's ``TypedefInfo_Factory()`` with no name gives back.
    """

    def __init__(self, name: str = "") -> None:
        self._names: list[str] = []
        self._at = -1
        if name:
            self.Init(name)

    def Init(self, name: Any) -> bool:
        """``TypedefInfo_Init``: point the handle at the typedef ``name``, ready to walk on from
        there - and answer ``False`` for a name no typedef of the session's is, leaving it with
        nothing to walk."""
        from .reflection import TYPEDEFS

        self._names = list(TYPEDEFS) if str(name) in TYPEDEFS else []
        self._at = self._names.index(str(name)) if self._names else -1
        return bool(self._names)

    def Next(self) -> bool:
        """``TypedefInfo_Next``: the next typedef of the table, ``False`` once there is none."""
        if self._at + 1 >= len(self._names):
            return False
        self._at += 1
        return True

    def IsValid(self) -> bool:
        """``TypedefInfo_IsValid``: is the handle at a typedef?"""
        return self._at >= 0

    def GetName(self) -> str:
        """``TypedefInfo_Name``: the name the handle is at."""
        return self._names[self._at] if self._at >= 0 else ""

    def GetTrueName(self) -> str:
        """``TypedefInfo_TrueName``: the type that name is of."""
        from .reflection import TYPEDEFS

        return TYPEDEFS.get(self.GetName(), "")


class TListOfEnums(TList):
    """``TListOfEnums``: a list of ``TEnum`` - the session's, and a class's own part of it."""


class TListOfEnumsWithLock(TListOfEnums):
    """``TListOfEnumsWithLock``: the list ROOT 6.40 gives the session's enums, written and
    read under the interpreter's lock, which one program running alone has no need of."""


def note_enum(qualified: Any, items: Any = (), title: str = "", underlying: Any = None,
              scoped: bool = False) -> TEnum:  # fmt: skip
    """Note an enumeration C++ has just declared, which is what grows ROOT's table.

    ``qualified`` is the name as C++ writes it (``N::E``, ``A::B::C::enumC1``, ``E``);
    ``items`` its enumerators and their values, in the order written; ``title`` the comment
    written after it; ``underlying`` the integer type after ``:``, if it has one, whose
    ``EDataType`` code the enum answers with - derived from the values when it has none. An
    enum declared again - a header included twice, a macro rerun - is the one already noted,
    as ROOT's table keeps one ``TEnum`` per enumeration.
    """
    full = str(qualified).strip()
    known = _ENUMS.get(full)
    if known is not None:
        return known
    owner, _, own = full.rpartition("::")
    values = [(str(item), int(value)) for item, value in items]
    stored = _underlying_type(str(underlying), values, bool(scoped))
    made = TEnum(own, values, title, stored, scoped, owner)
    _ENUMS[full] = made
    return made


def find_enum(name: Any) -> TEnum | None:
    """The enumeration declared as ``name``, or ``None`` - ROOT's table is keyed by the name
    C++ writes, so ``N::E`` is found and a bare ``E`` is not (the oracle finds neither)."""
    return _ENUMS.get(str(name).strip())


def class_enums(owner: Any = None) -> TListOfEnums:
    """The enums ``owner`` - a class or namespace name, ``""`` for the global namespace, or
    ``None`` for every one the interpreter knows - in the list a caller asks them in.

    The session's ``GetListOfEnums`` is all of them, as ROOT's ``fEnums`` is, and is the
    locked list ROOT 6.40 gives it; a class's is its own, the same objects filtered by the
    class that owns them.
    """
    made = TListOfEnumsWithLock() if owner is None else TListOfEnums()
    names = None if owner is None else str(owner).strip()
    for enum in _ENUMS.values():
        if names is None or enum._owner == names:
            made.Add(enum)
    return made


class _Cleanups(TList):
    """Look up a live chain by identity without keeping it or its files alive."""

    def FindObject(self, name: Any) -> Any:
        return super().FindObject(getattr(name, "_cleanup_proxy", name))

    def discard(self, proxy: Any) -> None:
        """A finaliser can only compare the dead proxy by identity."""
        index = self.IndexOf(proxy)
        if index >= 0:
            self._items.pop(index)
            self._changed()


class TROOT(TDirectory):
    """``TROOT``: the session, and the directory at the top of every other."""

    def __init__(self, name: str = "PyROOT", title: str = "The ROOT of EVERYTHING") -> None:
        super().__init__(name, title)
        from ... import session

        #: The xrdroot session beneath.
        self._xrd = session.gROOT
        self._batch = True
        self._lists = {
            key: TList()
            for key in (
                "Files", "Canvases", "Functions", "Styles", "Specials", "Globals",
                "GlobalFunctions",
                "Browsers", "Geometries", "Colors", "Types", "Cleanups", "Tasks",
                "ClosedObjects", "DataSets", "MappedFiles", "Sockets", "Classes",
                "MessageHandlers", "StreamerInfo", "SecContexts",
            )
        }  # fmt: skip
        self._lists["Cleanups"] = _Cleanups()
        self._def_canvas = "c1"
        self._must_clean = True

    def _destruct(self) -> None:
        """What ``~TROOT()`` does: the session comes down, and its own handler answers again.

        ROOT installs the minimal error handler in its destructor, because everything the other
        one would reach - the plugin manager, the lists - is gone by then, and a program that
        tears the session down and still says something must not fall over saying it. The object
        is left readable here, as PyROOT's own ``gROOT`` cannot be freed from under a script.
        """
        from . import messages

        messages.MINIMAL_ERROR_HANDLER = True

    # -- the lists -------------------------------------------------------------------

    def _listed(self, key: str) -> TList:
        return self._lists[key]

    def GetListOfFiles(self) -> TList:
        return self._listed("Files")

    def GetPluginManager(self) -> Any:
        """``gROOT->GetPluginManager()``: session plugin manager."""
        manager = getattr(self, "_plugin_manager", None)
        if manager is None:
            from .systemsession import TPluginHandler, TPluginManager

            manager = TPluginManager()
            manager._handlers["TFile"] = TPluginHandler("", "")
            self._plugin_manager = manager
        return manager

    def GetListOfCanvases(self) -> TList:
        """``GetListOfCanvases``: the graphics' canvases, when the graphics are installed."""
        canvases = _graphics("pads", "CANVASES")
        if canvases is None:
            return self._listed("Canvases")
        made = TList()
        for canvas in canvases:
            made.Add(canvas)
        return made

    def MakeDefCanvas(self) -> Any:
        """``MakeDefCanvas``: the graphics' default canvas, ``c1``."""
        maker = _graphics("canvas", "default_canvas")
        if maker is None:
            raise UnsupportedFeatureError(
                "gROOT.MakeDefCanvas makes a canvas, and xrdroot.pyroot.graphics - which draws "
                "them - is not installed"
            )
        return maker()

    def GetListOfFunctions(self) -> TList:
        return self._listed("Functions")

    def GetListOfStyles(self) -> TList:
        return self._listed("Styles")

    def GetListOfSpecials(self) -> TList:
        return self._listed("Specials")

    def _drop_stale_globals(self, made: TList) -> None:
        """Remove a listed global whose session's or program's variable has gone."""
        from ...pycxx.variables import SESSION, VARIABLES

        for item in list(made):
            for attribute, table in (("_from_session", SESSION),
                                     ("_from_variables", VARIABLES)):
                origin = getattr(item, attribute, None)
                if origin is not None and table.get(item.GetName()) is not origin:
                    made.Remove(item)
                    break

    def _add_session_globals(self, made: TList) -> None:
        from ...pycxx.variables import SESSION

        for name, variable in SESSION.items():
            if made.FindObject(name) is not None:
                continue
            made_global = TGlobal(name, "", str(getattr(variable, "ctype", "int")),
                                  address=variable)
            made_global._from_session = variable
            made.Add(made_global)

    def _add_program_globals(self, made: TList) -> None:
        from ...pycxx.variables import VARIABLES

        for name, variable in VARIABLES.items():
            if made.FindObject(name) is not None:
                continue
            made_global = TGlobal(name, "", _global_type_name(name, variable),
                                  address=_variable_address(name, variable))
            made_global._from_variables = variable
            made.Add(made_global)

    def GetListOfGlobals(self, load: bool = False) -> TList:
        """``GetListOfGlobals``: the globals the session knows - every enumerator of every
        enumeration declared outside a namespace, and the variables the prompt or a program
        declared.

        The list outlives the call, as ROOT's does, and is filled from the tables as it is
        asked for: an enumerator or a variable a line, a dictionary or a macro declared is a
        global a program finds by name and reads through its address, and each is added once.
        A variable a macro declared is at the cell its declaration made when it took an address.

        ``load`` is the autoloading ROOT would do first, which changes nothing here because
        nothing waits to be read.
        """
        made = self._listed("Globals")
        self._drop_stale_globals(made)
        for found in global_constants():
            if made.FindObject(found.GetName()) is None:
                made.Add(found)
        self._add_session_globals(made)
        self._add_program_globals(made)
        return made

    def GetListOfBrowsers(self) -> TList:
        return self._listed("Browsers")

    def GetListOfGeometries(self) -> TList:
        return self._listed("Geometries")

    def GetColor(self, index: Any) -> Any:
        """``GetColor(n)``: the graphics' ``TColor`` of index ``n``, or ``None``."""
        found = _graphics("colors", "color_object")
        return None if found is None else found(index)

    def GetListOfColors(self) -> TList:
        return self._listed("Colors")

    def GetGlobal(self, name: Any, load: bool = False) -> Any:
        """``GetGlobal(name)``: a ``TGlobal`` for a global constant or namespace attribute."""
        key = str(name)
        found = self.GetListOfGlobals().FindObject(key)
        if found is not None:
            return found
        namespace = sys.modules.get("xrdroot.pyroot")
        if namespace is not None and key in namespace.__dict__:
            value = namespace.__dict__[key]
            made = TGlobal(key, "", _global_type_name(key, value), value)
            self._listed("Globals").Add(made)
            return made
        from ...pycxx.runtime.namespace import DECLARED

        lookup = _translator("global_data_member")
        member = lookup(key) if lookup is not None else None
        if member is not None and key in DECLARED:
            value = DECLARED[key]
            if isinstance(value, Cell):
                value = value.value
            made = TGlobal(key, "", _global_type_name(key, value), value)
            self._listed("Globals").Add(made)
            return made
        return None

    def GetListOfGlobalFunctions(self, load: bool = False) -> TList:
        """``GetListOfGlobalFunctions``: ROOT fills it with those of its dictionaries when one is
        looked for, and it is empty until then, as it is here: a macro's own functions are found
        by name, and not listed."""
        return self._listed("GlobalFunctions")

    def GetListOfTypes(self, load: bool = False) -> TList:
        """``GetListOfTypes``: built-in fundamental ``TDataType``s and registered typedefs."""
        types = self._lists["Types"]
        if len(types) == 0:
            from .interpmeta import make_types_list

            types = self._lists["Types"] = make_types_list()
        return types

    def GetListOfEnums(self, load: bool = False) -> TList:
        """``GetListOfEnums``: every enumeration the interpreter has declared.

        ROOT's ``load`` asks the interpreter to read the declarations still waiting to be
        parsed before answering; a declaration here is noted as it is run, so nothing waits
        and it changes nothing. The list is made afresh from the table each time, so an enum
        declared since the last call is in it - which is what a caller looks for.
        """
        return class_enums()

    def GetListOfCleanups(self) -> _Cleanups:
        from typing import cast

        return cast(_Cleanups, self._listed("Cleanups"))

    def MustClean(self) -> bool:
        """``MustClean``: is the cleanup list kept up to date on each object's deletion?"""
        return self._must_clean

    def SetMustClean(self, must_clean: bool) -> None:
        """``SetMustClean``: whether deleted objects are removed from the cleanups."""
        self._must_clean = bool(must_clean)

    def RecursiveRemove(self, obj: Any) -> None:
        """``RecursiveRemove``: tell the cleanup list that ``obj`` is being deleted."""
        self._lists["Cleanups"].RecursiveRemove(obj)

    def GetListOfClosedObjects(self) -> TList:
        return self._listed("ClosedObjects")

    def GetListOfDataSets(self) -> TList:
        return self._listed("DataSets")

    def GetListOfMappedFiles(self) -> TList:
        return self._listed("MappedFiles")

    def GetListOfSockets(self) -> TList:
        return self._listed("Sockets")

    def GetListOfTasks(self) -> TList:
        return self._listed("Tasks")

    def GetListOfClasses(self) -> TList:
        from .reflection import LOADED_CLASSES, TClass

        if "TObject" not in LOADED_CLASSES:
            TClass.GetClass("TObject")
        classes = self._listed("Classes")
        classes.Clear()
        for cl in LOADED_CLASSES.values():
            classes.Add(cl)
        return classes

    def GetListOfMessageHandlers(self) -> TList:
        return self._listed("MessageHandlers")

    def GetFunctionTemplate(self, name: Any) -> Any:
        """``GetFunctionTemplate(name)``: the function template called ``name`` - one a
        declaration made at global scope first, then one of a class the session has.

        ROOT searches the interpreter's table of a macro's own functions before the classes,
        so a free template of a name beats a member one; the free templates a declaration made
        are the ones it left in the namespace it translated to.
        """
        from .reflection import global_function_template

        wanted = str(name)
        made = global_function_template(wanted)
        if made is not None:
            return made
        for found in self.GetListOfClasses():
            member = found.GetFunctionTemplate(wanted)
            if member is not None:
                return member
        return None

    def GetListOfStreamerInfo(self) -> TList:
        return self._listed("StreamerInfo")

    def GetListOfSecContexts(self) -> TList:
        return self._listed("SecContexts")

    # -- what a browser opens --------------------------------------------------------------

    def GetRootFolder(self) -> Any:
        """``GetRootFolder``: ``//root``, a folder over each list the session keeps."""
        from .rootfolder import root_folder

        return root_folder(self)

    def GetListOfBrowsables(self) -> TList:
        """``GetListOfBrowsables``: what a new browser shows first."""
        from .rootfolder import browsables

        return browsables(self)

    def Browse(self, b: Any = None) -> None:
        """``TROOT::Browse``: the browsables handed to the browser, each under its name."""
        from .rootfolder import browse

        browse(self, b)

    def GetDefCanvasName(self) -> str:
        """``GetDefCanvasName``: the name ``MakeDefCanvas`` gives the canvas it makes."""
        return self._def_canvas

    def SetDefCanvasName(self, name: Any = "c1") -> None:
        """``SetDefCanvasName``: a browser sets ``Canvas_1``, which its first canvas is called."""
        self._def_canvas = str(name)

    def FindObject(self, name: Any) -> Any:
        """``FindObject``: the open files, the functions, canvases, styles, what each geometry
        holds, then ``gDirectory``."""
        if not isinstance(name, str):
            return self._list.FindObject(name)
        found = self._found_listed(name)
        if found is not None:
            return found
        here = current_directory()
        found = here.Get(name) if here is not self else self._list.FindObject(name)
        anywhere = _graphics("pads", "find_anywhere")
        return found if found is not None or anywhere is None else anywhere(name)

    def _found_listed(self, name: str) -> Any:
        """The first object of that name in ROOT's own lists, or inside one of its geometries."""
        for key in ("Files", "MappedFiles", "Functions", "Geometries", "Canvases", "Styles",
                    "Specials"):  # fmt: skip
            found = self._lists[key].FindObject(name)
            if found is not None:
                return found
        inside = (geometry.FindObject(name) for geometry in self._lists["Geometries"])
        return next((one for one in inside if one is not None), None)

    def FindObjectAny(self, name: Any) -> Any:
        """``FindObjectAny``: as ``FindObject``, then in every directory in memory below."""
        found = self.FindObject(name)
        return found if found is not None else TDirectory.FindObjectAny(self, name)

    def GetFunction(self, name: Any) -> Any:
        """``GetFunction``: a function made by name - ``gaus`` and the rest made when asked."""
        found = self.GetListOfFunctions().FindObject(str(name))
        if found is None:
            from .funcs import standard_function

            found = standard_function(str(name))
        return found

    def GetStyle(self, name: Any) -> Any:
        """``GetStyle``: the graphics' style of that name - or one listed here."""
        getter = _graphics("get_style")
        return self.GetListOfStyles().FindObject(str(name)) if getter is None else getter(str(name))

    def SetStyle(self, name: Any = "Default") -> None:
        """``SetStyle``: make the style called ``name`` current - by the graphics, when there."""
        setter = _graphics("set_style")
        if setter is not None:
            setter(str(name))
            return
        found = self.GetStyle(name)
        if found is None:
            message("Error", "TROOT::SetStyle", "Unknown style:%s", str(name))
            return
        found.cd()

    def ForceStyle(self, force: bool = True) -> None:
        """``ForceStyle``: whether objects read are drawn in the current style; noted."""
        self._forced = bool(force)

    def GetForceStyle(self) -> bool:
        return bool(getattr(self, "_forced", False))

    # -- the session ----------------------------------------------------------------------

    def SetBatch(self, batch: bool = True) -> None:
        self._batch = bool(batch)

    def IsBatch(self) -> bool:
        return self._batch

    def SetWebDisplay(self, where: Any = "") -> None:
        """``SetWebDisplay``: there is no browser to display in."""

    def IsWebDisplay(self) -> bool:
        return False

    def GetClass(self, name: Any, load: bool = True, silent: bool = False) -> Any:
        """``GetClass(name)``: the ``TClass`` of that name, ``nullptr`` for one not known."""
        from .reflection import TClass

        return TClass.GetClass(name, load, silent)

    def GetVersion(self) -> str:
        """``GetVersion``: ROOT's release this namespace follows, ``6.40.04``."""
        return RELEASE

    def GetVersionInt(self) -> int:
        return VERSION_INT

    def GetVersionDate(self) -> int:
        """``GetVersionDate``: the release's day as ``YYYYMMDD``, which macros compare."""
        return VERSION_DATE

    def GetVersionTime(self) -> int:
        """``GetVersionTime``: the release's time of day as ``HHMMSS``."""
        return VERSION_TIME

    def GetVersionCode(self) -> int:
        return VERSION_CODE

    def GetGitCommit(self) -> str:
        return ""

    def GetConfigFeatures(self) -> str:
        """``GetConfigFeatures``: the features built in - this kit's own Python ones."""
        return "pyroot"

    @staticmethod
    def GetTutorialDir() -> TString:
        """``GetTutorialDir``: ``$ROOT_TUTORIAL_DIR``, else ``$ROOTSYS/tutorials``. A static in
        ROOT, as every one of its directories is."""
        return TString(tutorials())

    @staticmethod
    def GetTutorialsDir() -> TString:
        return TString(tutorials())

    @staticmethod
    def GetEtcDir() -> TString:
        """``GetEtcDir``: where the files ROOT keeps in its ``etc`` are, as far as they are here."""
        return TString(str(ETC))

    @staticmethod
    def GetDataDir() -> TString:
        """``GetDataDir``: ``$ROOTSYS``, where ROOT keeps the data its own classes read - the
        fonts ``TWebCanvas::AddFont`` loads among them - and ``.`` when it is not set.

        A static in ROOT, as ``TROOT::GetDataDir()`` is called by a macro.
        """
        return TString(os.environ.get("ROOTSYS", "."))

    #: The one macro path of the session, which ROOT keeps in a static too.
    _macro_path = "."

    @staticmethod
    def GetMacroPath() -> str:
        return TROOT._macro_path

    @staticmethod
    def SetMacroPath(path: Any) -> None:
        TROOT._macro_path = str(path)

    @staticmethod
    def GetDirLevel() -> int:
        from .objects import Indent

        return Indent.level

    def Reset(self, option: str = "") -> None:
        """``Reset``: forget what is in memory, and go back to it."""
        self.Clear()
        set_current(self)

    def Time(self, casetime: int = 1) -> None:
        """``Time``: timing each prompt command, which there is no prompt for."""

    def GetFile(self) -> Any:
        return None

    def GetPath(self) -> str:
        return f"{self.GetName()}:/"

    def GetApplication(self) -> Any:
        return None

    def IsInterrupted(self) -> bool:
        return False

    def GetSelectedPad(self) -> Any:
        return None

    def RefreshBrowsers(self) -> None:
        """``RefreshBrowsers``: there are none."""

    def SaveContext(self) -> None:
        """``SaveContext``: keep the session's state for the session that comes back to it.

        What ROOT saves is cling's context - the globals and the objects a later
        ``root`` would read back - and a batch run that ends leaves nothing to restore:
        ROOT's own ``root -b -q`` writes no file and prints nothing for it, which is
        what this is here for. Nothing of a macro's survives this process either.
        """

    def CloseFiles(self) -> None:
        """``CloseFiles``: close every file still open."""
        for opened in list(self.GetListOfFiles()):
            opened.Close()

    def EndOfProcessCleanups(self) -> None:
        self.CloseFiles()

    # -- C++ -------------------------------------------------------------------------------

    def ProcessLine(self, line: Any, error: Any = None) -> Any:
        """``ProcessLine``: a line of C++, run by :mod:`xrdroot.pycint`."""
        said = "TRint::ProcessLine" if str(line).lstrip()[:2] == ".L" else _EXECUTING
        return self._processed(str(line), error, said, None if said != _EXECUTING else 1)

    def _processed(self, line: str, error: Any, place: str, code: int | None) -> Any:
        """The line run; or, where the macro it names is missing, that said by ``place`` and
        ``code`` put in ``error``, as ROOT does - and nothing raised, so what asked goes on."""
        run = _processor(f"gROOT.ProcessLine({line!r})")
        try:
            value = _line_run(run, macrofiles.placed(line, self.GetMacroPath()))
        except MissingMacroError as why:
            Error(place, f"macro {why.path} not found in path {self._macro_path}")
            value = 0
        else:
            code = 0
            _note_namespace_refresh(line)
        if hasattr(error, "value") and code is not None:
            error.value = code
        return value

    def ProcessLineSync(self, line: Any, error: Any = None) -> Any:
        return self.ProcessLine(line, error)

    def ProcessLineFast(self, line: Any, error: Any = None) -> Any:
        """``ProcessLineFast``: a line run without the prompt's echo of what it comes to."""
        return _line_run(_fast_processor(f"gROOT.ProcessLineFast({str(line)!r})"), str(line))

    def Macro(self, filename: Any, error: Any = None, padUpdate: bool = True) -> Any:
        """``Macro``: ``.x filename``, run by :mod:`xrdroot.pycint`."""
        return self._processed(f".x {expanded(filename)}", error, "TROOT::Macro", 3)

    def LoadMacro(self, filename: Any, error: Any = None, check: bool = False) -> int:
        """``LoadMacro``: ``.L filename``, loaded by :mod:`xrdroot.pycint`; ``-1`` if there is
        none. ``check`` only looks whether there is, and says nothing."""
        if check:
            there = macrofiles.found(expanded(filename), self.GetMacroPath()) is not None
            if error is not None and not there:
                error.value = TInterpreter.kFatal
            return 0 if there else -1
        status = Cell(0)
        self._processed(f".L {expanded(filename)}", status, "TROOT::LoadMacro", 3)
        if error is not None:
            error.value = status.value
        return -1 if status.value else 0

    def LoadClass(self, classname: Any, libname: Any = "") -> int:
        """``LoadClass``: make the dictionary of ``classname`` known, which ROOT does by
        loading ``libname``, and answer 0 when it is known and 1 when it is not.

        There is no library to load here: a dictionary describes a class the interpreter has
        declared, so a class this session can describe is one a dictionary would have given it,
        and a name it cannot describe is the failure ROOT reports - which is what a program
        calling it before ``new TClonesArray(\"Foo\")`` is asking.
        """
        from .reflection import TClass

        found = TClass.GetClass(str(classname))
        described = found is not None and (found.HasDictionary() or found.HasInterpreterInfo())
        return 0 if described else 1


#: ``ROOT.SetHeuristicMemoryPolicy``'s deprecation text, as ROOT 6.40 gives it.
_HEURISTIC_DEPRECATED = (
    "ROOT.SetHeuristicMemoryPolicy() is deprecated and will be removed in ROOT 6.44.\n"
    "        Since ROOT 6.40, the heuristic memory policy is disabled by default, and with\n"
    "        ROOT 6.44 it won't be possible to re-enable it with "
    "ROOT.SetHeuristicMemoryPolicy(),\n"
    "        which was only meant to be used during a transition period and will be removed.\n"
)

#: Where a translator that owns the policy keeps its switch - the binding is what runs a
#: translated destructor, so the answer belongs there.
_HEURISTIC_SWITCH = ("xrdroot.pycxx.runtime.objects", "set_heuristic")

#: The policy as this namespace remembers it, for a translator with no switch of its own:
#: ROOT 6.40 turned the heuristic memory policy off, so ``False``.
_heuristic_policy = False


def SetHeuristicMemoryPolicy(enabled: Any) -> bool:
    """``ROOT.SetHeuristicMemoryPolicy``: whether a call that passes an object to a non-const
    pointer parameter is taken as leaving it to C++, and what the answer was before.

    Off since 6.40, and deprecated: a translated class's destructor runs when its Python
    object is collected, where the policy used to say the callee had taken the object over.
    The switch is the translator's, since that is what destroys; one without a switch gets the
    value remembered here, so a program that sets and restores the policy still reads the
    sequence it wrote.
    """
    global _heuristic_policy
    warnings.warn(_HEURISTIC_DEPRECATED, FutureWarning, stacklevel=0)
    module, name = _HEURISTIC_SWITCH
    switch = getattr(_submodule(module), name, None)
    if switch is not None:
        return bool(switch(bool(enabled)))
    previous, _heuristic_policy = _heuristic_policy, bool(enabled)
    return previous


#: ``gROOT``.
gROOT = TROOT()


def _already_bound(pyroot: Any, name: str, value: Any) -> bool:
    """Whether the namespace's own lookup already answers ``name`` with ``value``.

    Only the namespace's dictionary, a macro's variables and the session's declared table
    are consulted; asking the namespace further would autoload the translator for the name
    being declared.
    """
    if name in pyroot.__dict__:
        return bool(pyroot.__dict__[name] is value)
    variables = pyroot.__dict__["_VARIABLES"]
    if name in variables:
        return bool(variables[name].read() is value)

    from ...pycxx.runtime.namespace import DECLARED
    from ..pythonizing import looked_up

    for each in (name, name + "_"):
        if each in DECLARED:
            return bool(looked_up(DECLARED[each], name) is value)
    return False


def _name_declared(name: str, value: Any) -> None:
    """``ROOT.name`` of what ``gInterpreter.Declare`` declared: a class, or a global.

    The name is an attribute from now on, so a class is bound here, where its first use would
    have been. A function is none unless ROOT has the name too: it is found in its set, with
    those of its name that macros and lines run later declare.
    """
    from ..pythonizing import looked_up

    pyroot = sys.modules["xrdroot.pyroot"]
    if isinstance(value, type) or not _already_bound(pyroot, name, value):
        setattr(pyroot, name, looked_up(value, name))


def _publish_declared(running: Any, declared: dict[str, Any]) -> None:
    """Expose newly declared C++ symbols on ``xrdroot.pyroot``, excluding prelude names."""
    if not _PRELUDE:
        _PRELUDE.update(running("", "<Declare>", call=False))
    for name, value in declared.items():
        ours = getattr(value, "__module__", None) == "__cint__" or name not in _PRELUDE
        if ours and not name.startswith("_"):
            _name_declared(name, value)


class TInterpreter:
    """``gInterpreter``: C++ declared and run - by :mod:`xrdroot.pycint`, when it is there."""

    #: ``TInterpreter::EErrorCode``: what a declaration or a call reports back, which a macro
    #: compares ``gInterpreter->Declare(...)`` with.
    class EErrorCode(int):
        """``TInterpreter::EErrorCode``: scoped enum values returned by interpreter calls."""

        kNoError, kRecoverable, kDangerous, kFatal, kProcessing = 0, 1, 2, 3, 99

    kNoError, kRecoverable, kDangerous, kFatal, kProcessing = 0, 1, 2, 3, 99

    class SuspendAutoParsing:
        """``TInterpreter::SuspendAutoParsing``: RAII guard suspending autoparsing."""

        def __init__(self, interp: Any, value: bool = True) -> None:
            self._interp = interp
            self._previous = getattr(interp, "_autoparsing", True)
            interp._autoparsing = not bool(value)

        def _destruct(self) -> None:
            self._interp._autoparsing = self._previous

        def __del__(self) -> None:
            self._destruct()

    def Declare(self, code: Any) -> bool:
        """``Declare``: C++ declarations, translated, and what they declare put in the namespace.

        As PyROOT makes ``ROOT.f`` of a function declared, the functions and
        classes the translation defines become names of ``xrdroot.pyroot``.
        """
        running = _translator("run_source")
        if running is None:
            _processor("gInterpreter.Declare")(str(code))
            return True
        from ...pycxx.runtime.namespace import DECLARED
        from .interpmeta import record_declared_sources
        from .reflection import note_declarations
        from .stringmembers import keep_strings

        record_declared_sources(str(code))
        before = dict(DECLARED)
        declared = running(str(code), "<Declare>", call=False)
        # cling keeps a ``#define`` a declaration carried for every translation after it, as
        # ``gROOT.ProcessLine`` already does: a macro that declares its own macros - ROOT's
        # own dataframe tests do, through ``gInterpreter.Declare("#define RDF_DO_FILTER 1")``
        # - then reads them in the code it processes next. Record them after running ``code``
        # so an include guard (``#ifndef GUARD`` / ``#define GUARD``) does not suppress itself.
        define_fn = _translator("define")
        if define_fn is not None:
            define_fn(str(code))
        note_declarations(str(code), declared)
        keep_strings([one for name, one in DECLARED.items() if before.get(name) is not one])
        _publish_declared(running, declared)
        return True

    def LoadText(self, code: Any) -> None:
        """``LoadText``: C++ read as a file's contents - declared now, as if a header were
        included, so a script can call what it declares straight away.

        ROOT keeps the text in the interpreter and parses it there; nothing is compiled
        here, so what the text declares is what :meth:`Declare` puts in the namespace.
        """
        if _translator("run_source") is None:
            _processor("gInterpreter.LoadText")(str(code))
            return
        self.Declare(code)

    def ProcessLine(self, line: Any, error: Any = None) -> Any:
        return gROOT.ProcessLine(line, error)

    def Calc(self, line: Any, error: Any = None) -> Any:
        """``Calc``: an expression evaluated and its value given back, with nothing printed.

        ROOT's ``TCling::Calc`` reads the value out of the interpreter without cling's prompt
        echo - ``gInterpreter->Calc("1+2")`` prints nothing where ``ProcessLine("1+2")``
        prints ``(int) 3`` - so this is the silent path, the one ``ProcessLineFast`` takes.
        """
        return _line_run(_fast_processor(f"gInterpreter.Calc({str(line)!r})"), str(line))

    def Load(self, filename: Any, system: bool = False) -> int:
        """``Load``: ``gSystem->Load`` of the library."""
        from .system import gSystem

        return gSystem.Load(filename)

    def IsLoaded(self, filename: Any) -> bool:
        """Look for macros kept by the interpreter and libraries loaded by the system."""
        text = str(filename)
        if text in self.__dict__.get("_loaded", set()):
            return True
        listed = _translator("loaded_libraries")
        stem = os.path.splitext(os.path.basename(text))[0]
        return listed is not None and any(
            os.path.splitext(os.path.basename(name))[0] == stem for name in listed()
        )

    def LoadMacro(self, filename: Any, error: Any = None, check: bool = False) -> None:
        """``LoadMacro``: ``.L filename``, by the translator."""
        if gROOT.LoadMacro(filename, error, check) == 0:
            self.__dict__.setdefault("_loaded", set()).add(str(filename))

    def ExecuteMacro(self, filename: Any, error: Any = None) -> Any:
        return gROOT.ProcessLine(f".x {filename}", error)

    def AddIncludePath(self, path: Any) -> None:
        """Add a header directory to the same search path ACLiC and dictionaries use."""
        from .system import gSystem

        gSystem.AddIncludePath(shlex.quote("-I" + str(path).removeprefix("-I").strip()))

    def GenerateDictionary(self, classes: Any, headers: Any = "", *rest: Any) -> int:
        """Read the headers before registering the dictionary for the requested classes.

        Without a header the declarations are already in the session, as they are
        for a container such as ``std::vector<int>``. The answer is ROOT's: one
        when a dictionary was generated and zero when it could not be.
        """
        from .reflection import note_generated_dictionary

        if classes is None or str(classes) == "":
            message("Error", "TInterpreter::TCling::GenerateDictionary",
                    "Cannot generate dictionary without passing classes.")
            return 0
        if headers:
            generate = plugins.require("interpreter.generate_dictionary")
            return int(generate(str(classes), str(headers)))
        note_generated_dictionary(classes)
        return 1

    #: Whether a name nothing declared is looked for in the libraries a rootmap lists.
    autoloading = True

    def SetClassAutoloading(self, autoload: Any = 1) -> int:
        """``SetClassAutoloading``: turn autoloading on or off; whether it was on."""
        before, self.autoloading = self.autoloading, bool(autoload)
        return int(before)

    SetClassAutoLoading = SetClassAutoloading

    def FindSym(self, symbol: Any) -> Any:
        """``FindSym(name)``: resolve well-known ROOT C symbols (such as IMT hooks)."""
        from .rootns import DisableImplicitMT, EnableImplicitMT

        table = {
            "ROOT_TImplicitMT_EnableImplicitMT": EnableImplicitMT,
            "ROOT_TImplicitMT_DisableImplicitMT": DisableImplicitMT,
        }
        return table.get(str(symbol))

    def SetClassAutoparsing(self, autoparse: Any = 1) -> int:
        """``SetClassAutoparsing``: headers are read when a library is built, not parsed late."""
        return 1

    def AutoParse(self, name: Any) -> int:
        """Resolve the dictionaries of a template and each of its argument types."""
        from .reflection import _arguments

        spelling = str(name).strip().rstrip("*& ")
        loaded = self.AutoLoad(spelling)
        for argument in _arguments(spelling):
            loaded |= self.AutoParse(argument)
        return loaded

    def AutoLoad(self, classname: Any, knowDictNotLoaded: bool = False) -> int:
        """``AutoLoad``: ``1`` if the library providing ``classname`` is loaded now."""
        autoload = _translator("autoload")
        return int(bool(autoload is not None and autoload(str(classname))))

    def LoadLibraryMap(self, rootmapfile: Any = None) -> int:
        """``LoadLibraryMap``: a translated library carries its own map, read when needed."""
        return 0

    def GetMapfile(self, library: Any = None) -> Any:
        """``GetMapfile``: the ``.rootmap`` of a library as a ``TEnv``, which nothing here has.

        ROOT reads a library's map at load time and keeps it in the interpreter's; this
        has none, so the answer is ``nullptr`` - which a program that walks the map
        already checks for and skips, as roottest's ``libraryLister.h`` does.
        """
        return None

    def GetCurrentMacroName(self) -> str | None:
        """``GetCurrentMacroName``: the macro being run, as ``.x`` named it - ``nullptr`` when no
        macro is running, as at the prompt.

        A macro reads it to find the files beside itself: ``demos.C`` puts its own directory
        on the macro path. The answer is therefore the whole path, with the working directory
        in front of a relative one, which is the name cling records. A macro that runs another
        with ``.x`` sees the inner name while it runs and gets its own back when it returns.
        """
        found = _translator("current_macro")
        return None if found is None else found()

    def GetInterpreterTypeName(self, name: Any, output: Any = None, quiet: bool = False) -> str:
        """``GetInterpreterTypeName(name, output, quiet)``: the type ``name`` as the interpreter
        knows it, into ``output`` and handed back.

        The interpreter recognises standard-library names without their namespace.
        """
        spelled = str(name).strip().removeprefix("std::")
        if hasattr(output, "assign"):
            output.assign(spelled)
        elif hasattr(output, "value"):
            output.value = spelled
        return spelled

    def UnloadLibraryMap(self, library: Any) -> int:
        """``UnloadLibraryMap``: nothing is autoloaded that a macro has not asked for by name."""
        return 0

    def CreateTemporary(self) -> Any:
        """``CreateTemporary()``: a fresh :class:`TInterpreterValue` for ``Evaluate``."""
        from .interpmeta import TInterpreterValue

        return TInterpreterValue()

    MakeInterpreterValue = CreateTemporary

    def Evaluate(self, expr: Any, value: Any) -> bool:
        """``Evaluate(expr, val)``: evaluate ``expr`` into ``value``."""
        from .interpmeta import evaluate_into

        return evaluate_into(expr, value)

    def SetClassSharedLibs(self, classname: Any, libs: Any) -> None:
        """``SetClassSharedLibs``: register which library provides ``classname`` for autoloading."""
        from .interpmeta import set_class_shared_libs

        set_class_shared_libs(classname, libs)

    def GetClassSharedLibs(self, classname: Any, skipCore: Any = True) -> str:
        """``GetClassSharedLibs``: the registered library for ``classname``, or empty string.

        ``skipCore`` is ROOT's flag for leaving ``libCore.so`` out of the answer."""
        from .interpmeta import get_class_shared_libs

        return get_class_shared_libs(classname, skip_core=bool(skipCore)) or ""

    def GetSharedLibDeps(self, libname: Any, tryDyld: Any = False) -> str | None:
        """``GetSharedLibDeps``: the dependencies of ``libname``, or null when ROOT cannot find
        it, with ROOT's error. ``tryDyld`` is accepted and has nothing to ask here: the library
        names of this kit carry no dynamic-loader table of their own."""
        del tryDyld
        from .interpmeta import get_shared_lib_deps

        return get_shared_lib_deps(libname)

    def GetEnum(self, cl: Any, name: Any) -> TEnum | None:
        """``GetEnum(cl, name)``: the enumeration ``name`` a class declares, or one at global
        scope when ``cl`` is null. ROOT's ``cl`` gives the scope; a bare name is still looked up
        when the class does not name one, as cling's lookup helper falls back to the TU scope."""
        owner = "" if cl is None else f"{cl.GetName()}::"
        return find_enum(f"{owner}{name}") or find_enum(name)

    def GetDataMember(self, cl: Any, name: Any) -> Any:
        """``GetDataMember(cl, name)``: the data member ``name`` of the class ``cl`` describes,
        or a variable at translation-unit scope when ``cl`` is null (or the global scope's
        ``ClassInfo``)."""
        klass = getattr(cl, "_klass", cl)
        if klass is None:
            lookup = _translator("global_data_member")
            return None if lookup is None else lookup(str(name))
        return klass.GetDataMember(str(name))

    def ClassInfo_Factory(self, name: Any = "") -> Any:
        """``ClassInfo_Factory(name)``: a ``ClassInfo_t`` for ``name`` (empty = global scope)."""
        from .reflection import ClassInfo, TClass

        text = str(name).strip()
        if not text:
            return ClassInfo(None)
        found = TClass.GetClass(text)
        return ClassInfo(found) if found is not None else None

    def ClassInfo_Delete(self, ci: Any) -> None:
        """``ClassInfo_Delete``: Python garbage-collects the handle."""

    def ClassInfo_IsValid(self, ci: Any) -> bool:
        return ci is not None and bool(ci.IsValid())

    def ClassInfo_Name(self, ci: Any) -> str:
        return "" if ci is None else str(ci.GetName())

    def ClassInfo_FullName(self, ci: Any) -> str:
        return self.ClassInfo_Name(ci)

    def ClassInfo_FileName(self, ci: Any) -> str:
        return "" if ci is None else str(ci.FileName())

    def ClassInfo_Property(self, ci: Any) -> int:
        return 0 if ci is None else int(ci.Property())

    def ClassInfo_ClassProperty(self, ci: Any) -> int:
        """``ClassInfo_ClassProperty``: ROOT's ``EClassProperty`` bits for the class ``ci``
        describes, or zero for the global scope and a namespace."""
        return 0 if ci is None else int(ci.ClassProperty())

    def ClassInfo_Size(self, ci: Any) -> int:
        return 0 if ci is None else int(ci.Size())

    def ClassInfo_New(self, ci: Any) -> Any:
        """``ClassInfo_New(ci)``: an object of the class the handle describes, made by the
        class's own default constructor - and ``nullptr``, which is what ROOT answers for a
        class nothing describes and one with no constructor to make it with.
        """
        from .reflection import TClass

        found = TClass.GetClass(self.ClassInfo_Name(ci))
        if found is None:
            return None
        try:
            return found.New()
        except TypeError:
            return None

    def TypedefInfo_Factory(self, name: Any = "") -> TypedefInfo:
        """``TypedefInfo_Factory(name)``: a handle at the typedef ``name`` - or, with no name,
        as ROOT's own call is made, one that has not started to walk the table."""
        return TypedefInfo(str(name))

    def TypedefInfo_Init(self, info: Any, name: Any) -> bool:
        return bool(info.Init(name))

    def TypedefInfo_Next(self, info: Any) -> bool:
        return bool(info.Next())

    def TypedefInfo_IsValid(self, info: Any) -> bool:
        return bool(info.IsValid())

    def TypedefInfo_Name(self, info: Any) -> str:
        return str(info.GetName())

    def TypedefInfo_TrueName(self, info: Any) -> str:
        return str(info.GetTrueName())

    def TypedefInfo_Delete(self, info: Any) -> None:
        """``TypedefInfo_Delete``: Python garbage-collects the handle."""

    def MethodInfo_Factory(self, decl_id: Any) -> Any:
        """``MethodInfo_Factory``: the method a declaration identifier names."""
        from .reflection import _DECL_METHODS

        return _DECL_METHODS.get(int(decl_id))

    def MethodInfo_Delete(self, info: Any) -> None:
        """``MethodInfo_Delete``: Python garbage-collects the handle."""

    def CallFunc_Factory(self) -> Any:
        """``CallFunc_Factory()``: a fresh ``CallFunc_t`` handle."""
        from .interpmeta import CallFunc

        return CallFunc()

    def CallFunc_Delete(self, cf: Any) -> None:
        """``CallFunc_Delete``: Python garbage-collects the handle."""

    def CallFunc_IsValid(self, cf: Any) -> bool:
        return cf is not None and bool(cf.valid)

    def CallFunc_SetFunc(
        self, cf: Any, ci: Any, method: Any = None, params: Any = "", offset: Any = None
    ) -> None:
        """``CallFunc_SetFunc``: set a call from a class and name, or from a ``TMethod``."""
        if method is None:
            cf.set_func_method(ci)
            return
        cf.set_func(ci, method, params)

    def CallFunc_IFacePtr(self, cf: Any) -> Any:
        """``CallFunc_IFacePtr``: the callable interface whose ``fGeneric`` invokes ``cf``."""
        from .interpmeta import CallFuncIFacePtr

        return CallFuncIFacePtr(cf)

    def Execute(
        self, obj: Any, cl: Any, method: Any, params: Any = None, error: Any = None
    ) -> None:
        """``TInterpreter::Execute``: invoke ``method`` on ``obj`` with arity diagnostics."""
        from .interpmeta import execute_method

        del cl
        execute_method(obj, method, params, error)

    def CallFunc_SetFuncProto(
        self,
        cf: Any,
        ci: Any,
        method: Any,
        proto: Any = "",
        offset: Any = None,
        mode: Any = 1,
    ) -> None:
        del offset
        cf.set_func_proto(ci, method, proto, mode)

    def CallFunc_SetArgs(self, cf: Any, params: Any) -> None:
        cf.set_args(params)

    def CallFunc_ResetArg(self, cf: Any) -> None:
        cf.reset_arg()

    def CallFunc_SetArg(self, cf: Any, value: Any) -> None:
        cf.set_arg(value)

    def CallFunc_Exec(self, cf: Any, address: Any = None, result: Any = None) -> Any:
        return cf.exec_on(address, result)

    def CallFunc_ExecInt(self, cf: Any, address: Any = None) -> Any:
        returned = cf.exec_on(address)
        if returned is None:
            return 0
        if hasattr(returned, "value"):
            return int(returned.value)
        return int(returned) if isinstance(returned, (int, float, bool)) else returned

    def CallFunc_ExecDouble(self, cf: Any, address: Any = None) -> float:
        return float(cf.exec_on(address))

    def CallFunc_ExecWithReturn(self, cf: Any, address: Any = None, ret: Any = None) -> None:
        """``CallFunc_ExecWithReturn``: call through ``cf`` and write its pointer result."""
        cf.exec_with_return(address, ret)

    def CallFunc_GetWrapperCode(self, cf: Any) -> str:
        """``CallFunc_GetWrapperCode``: the C++ wrapper for calling ``cf`` through its C API."""
        from .interpmeta import wrapper_code

        return _WrapperCode(wrapper_code(cf))

    def ExecuteWithArgsAndReturn(
        self,
        method: Any,
        address: Any,
        args: Any = None,
        nargs: Any = 0,
        ret: Any = None,
    ) -> None:
        """``TInterpreter::ExecuteWithArgsAndReturn``: call a ``TMethod`` on raw arguments."""
        from .interpmeta import execute_with_args_and_return

        execute_with_args_and_return(method, address, args, int(nargs), ret)

    def ReportDiagnosticsToErrorHandler(self, enable: bool = True) -> None:
        """``ReportDiagnosticsToErrorHandler``: toggle routing diagnostics to ``Error``."""
        self._report_diagnostics = bool(enable)


class _WrapperCode(str):
    """The wrapper's C++ text; ``std::string::npos`` is reachable as ``wrapper.npos``."""

    npos = -1


#: ``gInterpreter``.
gInterpreter = TInterpreter()

#: ``gCling``: ROOT's cling interpreter, which this kit does not have - its interpreter is
#: :data:`gInterpreter`. ROOT's own unit tests ask whether it is null before one is started, so
#: it is nothing at all rather than a stand-in that would answer wrongly.
gCling = None
