"""``TObject`` and ``TNamed``, and the ``TAtt`` mixins every drawable one carries.

Every class in the namespace is a :class:`TObject`: it has ROOT's name and
title, ``ClassName``, ``IsA``, ``InheritsFrom``, ``Clone``, ``Draw`` through
the hook in :mod:`.hooks`, ``Write`` to the current directory, and ``Print``
and ``ls`` in ROOT's words. A wrapper of an xrdroot object keeps it in
``._xrd`` and keeps its state there too - its name in its ``TNamed`` members,
its line colour in its ``TAttLine`` - so what a script sets is what is written.

The ``TAtt`` setters and getters are made from tables, one pair per member,
rather than written out: ``SetLineColor`` is ``fLineColor`` in the object's
``TAttLine`` members, found where the xrdroot object keeps them or kept on
the wrapper for an object that has none.
"""

from __future__ import annotations

import copy
import inspect
import weakref
from numbers import Integral
from typing import Any

from ...rootobject import TObjectBase
from . import hooks
from .colors import BITS
from .strings import MemberString, TString

#: The names a ``SaveAs`` writes a macro for: ROOT's own sends ``.C`` and its ``.cc`` sibling to
#: ``SavePrimitive``, and everything but a ROOT file to the same place (a gap this kit's
#: ``SaveAs`` still fills with a ROOT file, `W0-193`).
MACRO_SUFFIXES = (".C", ".cc")

#: ``gROOT->ClassSaved`` and ``TObject::SavePrimitiveVector``'s counter: what the macro being
#: written has already spelled out and numbered. ROOT keeps both for the whole of a save, so the
#: second ``TGraph`` of one macro is ``graph = new TGraph(...)`` without its type, and every
#: array it writes takes the next ``_vectN``. :func:`reset_save_state` starts a new macro.
SAVE_STATE: dict[str, Any] = {"classes": set(), "vectors": 0}


def reset_save_state() -> None:
    """Start a new macro: no class spelled out yet, no array numbered."""
    SAVE_STATE["classes"] = set()
    SAVE_STATE["vectors"] = 0


def _cpp_string(text: Any) -> str:
    """``TString::ReplaceSpecialCppChars``: the escapes a C++ string literal needs."""
    return str(text).replace("\\", "\\\\").replace('"', '\\"')


def _vector_text(values: list[Any]) -> str:
    """``SavePrimitiveVector``'s braced list: a space before every number, ten to a line once
    there are more than fifteen of them - which is where ROOT breaks the line."""
    parts = []
    for at, value in enumerate(values):
        lead = "\n      " if len(values) > 15 and at % 10 == 0 else " "
        comma = "," if at < len(values) - 1 else ""
        parts.append(f"{lead}{float(value):.16g}{comma}")
    return "{" + "".join(parts) + ("\n   }" if len(values) > 15 else " }")


__all__ = [
    "SAVE_STATE",
    "reset_save_state",
    "MakeNullPointer",
    "TObject",
    "TNamed",
    "TAttLine",
    "TAttFill",
    "TAttMarker",
    "TAttText",
    "TAtt3D",
    "SetOwnership",
    "addressof",
    "AddressOf",
    "AsCObject",
    "BindObject",
    "CallRecursiveRemoveIfNeeded",
    "nullptr",
]

#: ``TObject::kIsOnHeap | kNotDeleted``: the two private bits ROOT's ``fBits`` carries for an
#: object made with ``new`` and not yet deleted, which every object here is. A file never
#: holds them - ``TObject::Streamer`` masks them out when it writes, since where the reading
#: process made the object is not the writer's to say - so a reader puts them back, and they
#: are in every bits word an object hands out.
HEAP_BITS = 0x03000000
#: ``TObject::kNotDeleted`` alone: what an object built again in memory ROOT kept for it - a slot
#: of a ``TClonesArray`` that held one before - carries, ``kIsOnHeap`` being only for memory
#: ``TObject::operator new`` handed out fresh.
NOT_DELETED = 0x02000000

#: ROOT's ``nullptr``, which PyROOT spells as Python's ``None``.
nullptr = None


def _take_defaults(cls: type, name: str, method: Any) -> None:
    """Give ``method`` of ``cls`` the trailing defaults the method it overrides declares, where
    it declares none of its own."""
    base = next((k.__dict__[name] for k in cls.__mro__[1:] if name in k.__dict__), None)
    if not inspect.isfunction(base) or not base.__defaults__:
        return
    if method.__code__.co_argcount != base.__code__.co_argcount:
        return
    mine, theirs = method.__defaults__ or (), base.__defaults__
    if len(mine) < len(theirs):
        method.__defaults__ = theirs[: len(theirs) - len(mine)] + mine


class _Bound:
    """A template method as Python calls it: ``f.Get["TTree"]("T")`` or ``f.Get("T")``."""

    def __init__(self, fn: Any, obj: Any) -> None:
        self._fn, self._obj = fn, obj

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self._fn(self._obj, *args, **kwargs)

    def __getitem__(self, kind: Any) -> _Bound:
        """``Get<TTree>``: the same method - the object found says what class it is."""
        return self


class templated:
    """A method ROOT's C++ declares as a template, callable with the type in brackets or not."""

    def __init__(self, fn: Any) -> None:
        self._fn = fn
        self.__doc__ = fn.__doc__
        self.__name__ = fn.__name__

    def __get__(self, obj: Any, owner: Any = None) -> Any:
        return self if obj is None else _Bound(self._fn, obj)


class _Typed:
    """A template method with its type given: ``model.MakeField["int"]("n")``."""

    def __init__(self, fn: Any, obj: Any, kind: Any) -> None:
        self._fn, self._obj, self._kind = fn, obj, kind

    def __call__(self, *args: Any) -> Any:
        return self._fn(self._obj, self._kind, *args)


class _Untyped:
    """A template method not yet given its type, which it is by ``[...]``."""

    def __init__(self, fn: Any, obj: Any) -> None:
        self._fn, self._obj = fn, obj

    def __getitem__(self, kind: Any) -> _Typed:
        return _Typed(self._fn, self._obj, kind)

    def __call__(self, *args: Any) -> Any:
        """Called without a type: the method finds it from what it is given, if it can."""
        return self._fn(self._obj, None, *args)


class typed:
    """A method C++ declares as a template on a type it needs: called as ``f[T](...)``."""

    def __init__(self, fn: Any) -> None:
        self._fn = fn
        self.__doc__ = fn.__doc__

    def __get__(self, obj: Any, owner: Any = None) -> Any:
        return self if obj is None else _Untyped(self._fn, obj)


class Indent:
    """``TROOT::IndentLevel``: how deep ``ls`` is, one space per level."""

    level = 0

    @classmethod
    def text(cls) -> str:
        """The spaces an ``ls`` line starts with at this depth."""
        return " " * cls.level

    @classmethod
    def deeper(cls, by: int = 1) -> None:
        """``IncreaseDirLevel``, or ``DecreaseDirLevel`` with a negative ``by``."""
        cls.level = max(0, cls.level + by)


#: Python ownership overrides recorded via ``ROOT.SetOwnership`` or ``__python_owns__``.
_OWNED_WEAK: weakref.WeakKeyDictionary[Any, bool] = weakref.WeakKeyDictionary()
_OWNED_FALLBACK: dict[int, bool] = {}


def get_ownership(obj: Any) -> bool:
    """Return whether Python owns ``obj``'s lifetime (default ``True``)."""
    try:
        return _OWNED_WEAK.get(obj, True)
    except TypeError:
        return _OWNED_FALLBACK.get(id(obj), True)


def SetOwnership(obj: Any, owned: bool) -> None:
    """``ROOT.SetOwnership``: record whether Python or ROOT owns ``obj``'s lifetime."""
    flag = bool(owned)
    try:
        _OWNED_WEAK[obj] = flag
    except TypeError:
        _OWNED_FALLBACK[id(obj)] = flag


class _NullPointer:
    """A pointer to nothing, of the class it was asked for.

    PyROOT hands back a typed null rather than ``None``: it is false, it points nowhere, and it
    still says what it is - ``<TTree object at 0x0>`` - which a test checks.
    """

    #: The class the pointer names, which is all it has.
    _name: str = "TObject"

    def __init__(self, name: str = "TObject") -> None:
        self._name = str(name)

    def __bool__(self) -> bool:
        return False

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _NullPointer) and other._name == self._name

    def __hash__(self) -> int:
        return hash(self._name)

    def __repr__(self) -> str:
        return f"<{self._name} object at 0x0>"

    def __str__(self) -> str:
        return self.__repr__()


def MakeNullPointer(t: Any = None) -> Any:
    """``ROOT.MakeNullPointer``: a null pointer of the class ``t`` names - its name as a string,
    which is how the PyROOT test that checks one spells it - or of the class itself."""
    named = t if isinstance(t, str) else getattr(t, "__name__", "TObject")
    return _NullPointer(named)


#: Objects remembered by ``id`` so ``BindObject(addressof(x), cls)`` recovers ``x``.
_ADDRESSED_WEAK: weakref.WeakValueDictionary[int, Any] = weakref.WeakValueDictionary()
#: Lists and other objects unable to hold a weak reference need an explicit keeper.
_ADDRESSED_STRONG: dict[int, Any] = {}


def _remember_addressed(obj: Any) -> int:
    address = id(obj)
    try:
        _ADDRESSED_WEAK[address] = obj
    except TypeError:
        _ADDRESSED_STRONG[address] = obj
    return address


def addressof(obj: Any, field: Any = None) -> Any:
    """``ROOT.addressof``: a number standing for the object, unique while it lives - or, with
    a member's name, that member's place: a cell reading and writing it, which is what a tree
    handed ``addressof(s, "x")`` reads at ``Fill`` and writes at ``GetEntry``."""
    if field is None:
        return _remember_addressed(obj)
    from ...cppstd.cells import AttrRef

    return AttrRef(obj, str(field))


#: Legacy PyROOT spelling of :func:`addressof`.
AddressOf = addressof


def AsCObject(obj: Any) -> int:
    """``ROOT.AsCObject``: opaque integer handle for ``obj`` accepted by :func:`BindObject`."""
    return int(addressof(obj))


def BindObject(address: Any, kind: Any = "TObject") -> Any:
    """``ROOT.BindObject``: recover an object from its address, or return a null pointer."""
    if address is None or (isinstance(address, int) and address == 0):
        return MakeNullPointer(kind)
    if isinstance(address, int):
        found = _ADDRESSED_WEAK.get(address, _ADDRESSED_STRONG.get(address))
        if found is not None:
            return found
        raise TypeError(f"no object is known at address {address:#x}")
    return address


#: How many times an object's name has been set since the process started: a collection's
#: index by name is stale after any of them. An object is named as it is made, not by
#: ``SetName``, so making a thousand of them counts nothing.
RENAMED = 0


def renamed(obj: Any) -> None:
    """Note that ``obj``'s name has been set, which every collection's index must see."""
    global RENAMED
    RENAMED += 1


class TObject(TObjectBase):
    """``TObject``: the root of ROOT's classes, and of every class here."""

    #: What ``ClassDef`` says of the class, which is a ``TObject``'s title.
    CLASS_TITLE = "Basic ROOT object"

    #: ``TObject::EStatusBits`` and ``EReadStatus``: the bits every object carries, which a
    #: macro writes as ``TObject::kZombie`` and a dictionary lists among the class's own
    #: members - C++ makes no difference between an enum constant and a data member there.
    kCanDelete = 1 << 0
    kMustCleanup = 1 << 3
    kIsReferenced = 1 << 4
    kHasUUID = 1 << 5
    kCannotPick = 1 << 6
    kNoContextMenu = 1 << 8
    kInvalidObject = 1 << 13
    kIsOnHeap = 0x01000000
    kNotDeleted = 0x02000000
    kZombie = 0x04000000
    kInconsistent = 0x08000000
    kBitMask = 0x00FFFFFF

    _unique_id = 0

    def __init__(self, *args: Any) -> None:
        self._unique_id = 0
        if args and isinstance(args[0], TObject):
            args[0].Copy(self)

    @property
    def __python_owns__(self) -> bool:
        """Whether Python owns this object's lifetime (matches PyROOT/cppyy)."""
        return get_ownership(self)

    @__python_owns__.setter
    def __python_owns__(self, owned: bool) -> None:
        SetOwnership(self, owned)

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """A class C++ derives from one of ROOT's: its overrides take the defaults the base
        declares, as C++ calls a virtual function with the defaults of the type it is called
        through - ``p->Print()`` of a ``TObject *`` reaches ``Print(Option_t *opt) const``."""
        super().__init_subclass__(**kwargs)
        if "_cxx_layout_" in cls.__dict__:
            for name, method in list(cls.__dict__.items()):
                if inspect.isfunction(method):
                    _take_defaults(cls, name, method)

    # -- what it is -------------------------------------------------------------

    def ClassName(self) -> str:
        """The ROOT class this is, such as ``TH1F`` - one C++ declared by its C++ name."""
        layout = type(self).__dict__.get("_cxx_layout_")
        return str(layout[0]) if layout is not None else type(self).__name__

    def IsA(self) -> Any:
        """``IsA``: the ``TClass`` of this object."""
        from .reflection import TClass

        return TClass(self.ClassName(), type(self))

    def InheritsFrom(self, other: Any) -> bool:
        """Is this object's class ``other``, or derived from it?"""
        return bool(self.IsA().InheritsFrom(other))

    @classmethod
    def Class(cls) -> Any:
        """``TH1F::Class()``: the class it is called on - ``TObject``'s for ``TObject::Class()``."""
        from .reflection import TClass

        layout = cls.__dict__.get("_cxx_layout_")
        return TClass(str(layout[0]) if layout is not None else cls.__name__, cls)

    #: Whether ROOT logs every object it makes in a list of all objects. A program that runs
    #: several threads turns it off, because that list is not safe to append to from each.
    _object_stat = True

    @classmethod
    def SetObjectStat(cls, on: Any = True) -> None:
        """``TObject::SetObjectStat``: stop (``false``) or resume logging every object made."""
        TObject._object_stat = bool(on)

    @classmethod
    def GetObjectStat(cls) -> bool:
        """``TObject::GetObjectStat``: is every object made being logged?"""
        return TObject._object_stat

    def GetName(self) -> str:
        """A ``TObject``'s name is its class's."""
        return self.ClassName()

    def GetTitle(self) -> str:
        """A ``TObject``'s title is its class's description, as ``ClassDef`` gave it."""
        return self.CLASS_TITLE

    def GetIconName(self) -> str:
        """``GetIconName``: none - ROOT's is null, which PyROOT gives as ``""`` - so the
        browser picks an icon by the class; a class with icons of its own says which."""
        return ""

    def GetObjectInfo(self, px: int, py: int) -> str:
        return ""

    def IsFolder(self) -> bool:
        return False

    def IsZombie(self) -> bool:
        """``IsZombie``: made but not to be used, which nothing here is left as."""
        return False

    def Hash(self) -> int:
        return hash(self.GetName())

    def _destruct(self) -> None:
        """What ``~TObject()`` does: a cleanup-marked object leaves its containers."""
        if self.TestBit(TObject.kMustCleanup):
            _remove_if_needed(self, TObject.Hash(self))

    def CheckedHash(self) -> int:
        """``CheckedHash``: note whether this class has a consistent Hash/RecursiveRemove setup."""
        if not self.CheckTObjectHashConsistency():
            self.SetBit(TObject.kInconsistent)
        return self.Hash()

    def HasInconsistentHash(self) -> bool:
        """``HasInconsistentHash``: did a ``CheckedHash`` find the setup inconsistent?"""
        return bool(self._bitword() & TObject.kInconsistent)

    def CheckTObjectHashConsistency(self) -> bool:
        """Check this class's ``Hash`` and destructor, as ``ClassDef``'s method does."""
        from .reflection import TClass

        found = TClass.GetClass(self.ClassName())
        return True if found is None else found.HasConsistentHashMember()

    # -- comparing, as PyROOT's operators do through IsEqual and Compare ----------

    def IsEqual(self, obj: Any) -> bool:
        """``IsEqual``: the same object, which is what ``TObject``'s compares."""
        return obj is self

    def Compare(self, obj: Any) -> int:
        """``Compare``: ``TObject``'s is to be overridden; it warns so, and says equal."""
        self.Warning("Compare", "this method must be overridden!")
        return 0

    def __eq__(self, other: object) -> bool:
        """``IsEqual``'s yes; else the other side's answer, if it has one, and then Python's."""
        return True if isinstance(other, TObject) and self.IsEqual(other) else NotImplemented

    __hash__ = object.__hash__

    def __lt__(self, other: Any) -> bool:
        return self.Compare(other) < 0 if isinstance(other, TObject) else NotImplemented

    def __le__(self, other: Any) -> bool:
        return self.Compare(other) <= 0 if isinstance(other, TObject) else NotImplemented

    def __gt__(self, other: Any) -> bool:
        return self.Compare(other) > 0 if isinstance(other, TObject) else NotImplemented

    def __ge__(self, other: Any) -> bool:
        return self.Compare(other) >= 0 if isinstance(other, TObject) else NotImplemented

    # -- bits --------------------------------------------------------------------

    def _bitword(self) -> int:
        """The object's bits; a wrapper keeps them in its xrdroot object's ``fBits``.

        The heap's two bits are always there, as they are in ROOT's own objects: they say
        what the *reader* did, not what the file says, so :meth:`_store_bits` drops them and
        they come back here. ``TTree::Show`` prints this word, which is what makes it ROOT's -
        and an object built again in a slot of a ``TClonesArray`` (see
        ``TClonesArray.AddAt``) is not on the heap, as ROOT's placement ``new`` leaves it.
        """
        held = self.__dict__
        return int(held.get("_bits", 0)) | (NOT_DELETED if held.get("_placed") else HEAP_BITS)

    def _store_bits(self, bits: int) -> None:
        """Keep the bits a file or a script set; the heap's own are not its to keep."""
        self.__dict__["_bits"] = int(bits) & ~HEAP_BITS

    def SetBit(self, bit: int, value: bool = True) -> None:
        """``SetBit(f, set)``: set - or with ``set`` false, clear - the bits ``f``."""
        bits = self._bitword()
        self._store_bits(bits | int(bit) if value else bits & ~int(bit))

    def ResetBit(self, bit: int) -> None:
        self._store_bits(self._bitword() & ~int(bit))

    def TestBit(self, bit: int) -> bool:
        return bool(self._bitword() & int(bit))

    def TestBits(self, bits: int) -> int:
        return self._bitword() & int(bits)

    def InvertBit(self, bit: int) -> None:
        self._store_bits(self._bitword() ^ int(bit))

    def GetUniqueID(self) -> int:
        return self._unique_id

    def SetUniqueID(self, uid: int) -> None:
        self._unique_id = int(uid)

    @property
    def fUniqueID(self) -> int:
        """``TObject::fUniqueID``, the public member ``GetUniqueID`` answers.

        A file keeps an object as its members, ``fUniqueID`` among them, so a record of the
        class is written and read through the member's name and not through the accessor.
        """
        return self._unique_id

    @fUniqueID.setter
    def fUniqueID(self, uid: int) -> None:
        self._unique_id = int(uid)

    @property
    def fBits(self) -> Any:
        """``TObject::fBits``, the public member ``TestBits`` and ``SetBit`` work on."""
        if "fBits" in self.__dict__:
            return self.__dict__["fBits"]
        return self._bitword()

    @fBits.setter
    def fBits(self, bits: Any) -> None:
        if isinstance(bits, Integral):
            self._store_bits(int(bits))
        else:
            self.__dict__["fBits"] = bits

    # -- copies -----------------------------------------------------------------

    def Copy(self, obj: Any) -> None:
        """``Copy(obj)``: make ``obj`` this object over again, sharing nothing."""
        obj.__dict__.update(copy.deepcopy(self.__dict__))

    def Clone(self, newname: str = "") -> Any:
        """``Clone``: a copy of this object sharing nothing, renamed if ``newname`` is given."""
        made = copy.deepcopy(self)
        if newname and hasattr(made, "SetName"):
            made.SetName(newname)
        return made

    # -- drawing, printing and writing -------------------------------------------------

    def Draw(self, option: str = "") -> None:
        """``Draw``: onto the current pad, by whatever hook the graphics installed."""
        hooks.draw_hook(self, str(option))

    def DrawClone(self, option: str = "") -> Any:
        """``DrawClone``: draw a copy, which stays as drawn whatever happens to this one."""
        made = self.Clone()
        made.Draw(option)
        return made

    def Paint(self, option: str = "") -> None:
        """``Paint``: what a pad calls to draw, which the graphics part of the kit does."""

    def Pop(self) -> None:
        """``Pop``: bring to the front of its pad, which needs a pad to mean anything."""

    def Print(self, option: str = "") -> None:
        """``Print``: ``OBJ: class<TAB>name<TAB>title``."""
        print(f"OBJ: {self.ClassName()}\t{self.GetName()}\t{self.GetTitle()}")

    def ls(self, option: str = "") -> None:
        """``ls``: the ``OBJ:`` line, indented as deep as the listing is."""
        line = f"{Indent.text()}OBJ: {self.ClassName()}\t{self.GetName()}\t{self.GetTitle()} : "
        line += str(int(self.TestBit(BITS["kCanDelete"])))
        if "noaddr" not in str(option):
            line += f" at: {hex(id(self))}"
        print(line)

    def Dump(self) -> None:
        """``Dump``: every data member, one to a line."""
        for name, value in sorted(vars(self).items()):
            print(f"{name:<20}{value!r}")

    def Write(self, name: Any = None, option: int = 0, bufsize: int = 0) -> int:
        """``Write``: write this object to the current directory, under ``name`` or its own."""
        from .directories import current_directory

        return int(current_directory().WriteTObject(self, name, option))

    def Streamer(self, buffer: Any) -> None:
        """``Streamer``: this object into a ``TBuffer``, or the buffer's bytes into this object.

        Every class of ROOT's has one, made from its dictionary, and a program that hands an
        object back and forth through a ``TBufferFile`` calls it on the object itself rather
        than on its ``TClass`` - which asks the buffer the same question the file format does,
        so what is written here is what a file would hold, and what is read back is made by
        the same description of the class.
        """
        buffer.StreamObject(self, self.IsA())

    def SaveAs(self, filename: str = "", option: str = "") -> None:
        """``SaveAs``: a ``.root`` file holding this object alone - or, for a ``.C`` or ``.cc``
        name, the macro that remakes it, which is what ROOT's own ``SaveAs`` writes there by
        calling the object's ``SavePrimitive``."""
        if str(filename).endswith(MACRO_SUFFIXES):
            self._save_macro(str(filename), option)
            return
        from .files import TFile

        target = TFile(filename or f"{self.GetName()}.root", "RECREATE")
        target.WriteTObject(self)
        target.Close()
        print(f"Info in <TObject::SaveAs>: ROOT file {target.GetName()} has been created")

    def _save_macro(self, target: str, option: str) -> None:
        """The macro ``TObject::SaveAs`` writes: the two comment lines naming the object and
        ROOT's own version, then whatever ``SavePrimitive`` writes, all in braces."""
        from pathlib import Path

        from .troot import gROOT

        reset_save_state()
        named = f"{self.GetName()}/{self.GetTitle()}"
        lines = ["{", f"//========= Macro generated from object: {named}"]
        lines.append(f"//========= by ROOT version{gROOT.GetVersion()}")
        self.SavePrimitive(lines, option)
        lines.append("}")
        Path(target).write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        self.Info("SaveAs", "C++ Macro file: %s has been generated", target)

    @staticmethod
    def SavePrimitiveConstructor(out: list[str], classname: str, variable: str,
                                 arguments: str, empty_line: bool = False) -> None:  # fmt: skip
        """``SavePrimitiveConstructor``: the line that makes an object of ``classname``.

        The type is spelled out only the first time a macro makes that class, which is what
        ``gROOT->ClassSaved`` is for: ROOT's own macro for a canvas holding two graphs writes
        ``TGraph *graph = new TGraph(...)`` and then ``graph = new TGraph(...)`` again.
        """
        if empty_line:
            out.append("   ")
        declaration = "" if classname in SAVE_STATE["classes"] else f"{classname} *"
        SAVE_STATE["classes"].add(classname)
        out.append(f"   {declaration}{variable} = new {classname}({arguments});")

    @staticmethod
    def SavePrimitiveVector(out: list[str], prefix: str, values: Any, flag: int = 0) -> str:
        """``SavePrimitiveVector``: an array a macro is given as a ``std::vector<Double_t>``.

        ROOT writes the points of a graph that way rather than one ``SetPoint`` a point. The
        name is ``prefix`` and the next number of the macro's own count, ten numbers to a line
        once there are more than fifteen, and each at sixteen significant digits. ``flag`` 1 puts
        an empty line first; ``flag`` 111 answers ``nullptr`` for an array of nothing but zeros,
        and otherwise hands back the name to call ``data()`` on.
        """
        if flag == 1:
            out.append("   ")
        elif flag == 111 and not any(values):
            return "nullptr"
        name = f"{prefix}_vect{SAVE_STATE['vectors']}"
        SAVE_STATE["vectors"] += 1
        out.append(f"   std::vector<Double_t> {name}{_vector_text(list(values))};")
        return name + (".data()" if flag == 111 else "")

    def SavePrimitiveNameTitle(self, out: list[str], variable: str) -> None:
        """``TNamed::SavePrimitiveNameTitle``: the name and title a macro gives back."""
        out.append(f'   {variable}->SetName("{_cpp_string(self.GetName())}");')
        out.append(f'   {variable}->SetTitle("{_cpp_string(self.GetTitle())}");')

    def SavePrimitive(self, out: list[str], option: str = "") -> None:
        """``SavePrimitive``: the statements a macro needs to remake this object, appended to
        ``out`` - each line with its three-space indent and its newline.

        ROOT's own writes nothing at all: a class that keeps state in its own members overrides
        this one, which is why a bare ``TObject``'s macro is two comment lines in braces.
        """

    @staticmethod
    def SavePrimitiveDraw(out: list[str], name: str, option: str = "") -> None:
        """``SavePrimitiveDraw``: the ``Draw`` a macro ends with, unless the option says
        ``nodraw`` - which a histogram being saved as part of something larger asks for."""
        if "nodraw" in str(option):
            return
        drawn = f'"{option}"' if option else ""
        out.append(f"   {name}->Draw({drawn});")

    def Delete(self, option: str = "") -> None:
        """``Delete``: forget this object where it is listed, which is all Python lets go of."""
        from .directories import forget

        forget(self)

    def RecursiveRemove(self, obj: Any) -> None:
        """``RecursiveRemove``: what a container does when something in it is deleted."""

    def AppendPad(self, option: str = "") -> None:
        """``AppendPad``: onto the current pad, as ``Draw`` puts it there."""
        self.Draw(option)

    def FindObject(self, name: Any) -> Any:
        """A plain object holds nothing to find."""
        return None

    def Execute(self, method: Any, params: Any = None, error: Any = None) -> None:
        """``TObject::Execute``: invoke ``method`` (a name or ``TMethod``) on this object."""
        from .interpmeta import execute_method

        execute_method(self, method, params, error)

    def Error(self, method: str, fmt: str, *args: Any) -> None:
        """``Error``: ROOT's message, from this object's class and ``method``."""
        from .messages import message

        message("Error", f"{self.ClassName()}::{method}", fmt, *args)

    def Warning(self, method: str, fmt: str, *args: Any) -> None:
        """``Warning``: ROOT's message, from this object's class and ``method``."""
        from .messages import message

        message("Warning", f"{self.ClassName()}::{method}", fmt, *args)

    def Info(self, method: str, fmt: str, *args: Any) -> None:
        """``Info``: ROOT's message, from this object's class and ``method``."""
        from .messages import message

        message("Info", f"{self.ClassName()}::{method}", fmt, *args)

    def __repr__(self) -> str:
        return f"<cppyy.gbl.{self.ClassName()} object at {hex(id(self))}>"

    def __str__(self) -> str:
        """What PyROOT's ``print`` shows of any ``TObject``: cling's name and title of it."""
        return f"Name: {self.GetName()} Title: {self.GetTitle()}"


# ``TObject::kSingleKey``, ``TObject::kCanDelete``...: the bits and write options, as members.
for _bit, _value in BITS.items():
    setattr(TObject, _bit, _value)


def _requires_cleanup(obj: Any) -> bool:
    """``ROOT::Internal::RequiresCleanup``: marked as needing cleanup and unnumbered."""
    return bool(obj.TestBit(TObject.kIsReferenced) and obj.GetUniqueID() == 0)


def SetRequireCleanup(obj: Any) -> None:
    """``ROOT::Internal::SetRequireCleanup``: mark an object as needing cleanup."""
    obj.SetBit(TObject.kIsReferenced)
    obj.SetUniqueID(0)


def RequiresCleanup(obj: Any) -> bool:
    """``ROOT::Internal::RequiresCleanup``: the mark :func:`SetRequireCleanup` leaves."""
    return _requires_cleanup(obj)


def _remove_if_needed(obj: Any, hash_value: int | None) -> None:
    """``ROOT::CallRecursiveRemoveIfNeeded``'s body, the hash fixed for a destructor's vtable."""
    if not obj.TestBit(TObject.kMustCleanup):
        return
    from .troot import gROOT

    if gROOT is obj or not (gROOT.MustClean() or _requires_cleanup(obj)):
        return
    if hash_value is None:
        writer = obj.__dict__.get("_destruct_hash_class")
        hash_value = obj.Hash() if writer is None else writer.Hash(obj)
    obj.__dict__["_cleanup_hash"] = hash_value
    gROOT.RecursiveRemove(obj)
    obj.ResetBit(TObject.kMustCleanup)


def CallRecursiveRemoveIfNeeded(obj: Any) -> None:
    """``ROOT::CallRecursiveRemoveIfNeeded``: let the cleanups remove a dying object."""
    _remove_if_needed(obj, None)


class TNamed(TObject):
    """``TNamed``: an object with a name and a title."""

    _name = ""
    _title = ""

    def __init__(self, name: Any = "", title: Any = "") -> None:
        super().__init__()
        if isinstance(name, TNamed):
            name.Copy(self)
            return
        self._name = str(name)
        self._title = str(title)

    def GetName(self) -> str:
        return self._name

    def GetTitle(self) -> str:
        return self._title

    def Hash(self) -> int:
        """``Hash``: the name's, so that a table finds the object by it."""
        return TString(self.GetName()).Hash()

    def _destruct(self) -> None:
        """What ``~TNamed()`` does: a cleanup-marked object leaves its containers."""
        if self.TestBit(TObject.kMustCleanup):
            _remove_if_needed(self, TNamed.Hash(self))

    @property
    def fName(self) -> TString:
        """``TNamed::fName``: the name as the member C++ gives, so that ``fName.Form(...)``
        formats into this object and ``fName = "x"`` renames it - a macro of ROOT's writes
        ``fName.Form("%s_%d", name, GetID())`` in a constructor and relies on it."""
        return MemberString(self.GetName, self.SetName)

    @fName.setter
    def fName(self, name: Any) -> None:
        self.SetName(name)

    @property
    def fTitle(self) -> TString:
        """``TNamed::fTitle``: the title as the member C++ gives, so that it reads and
        assigns as ``fTitle = "x"`` does there rather than only through ``SetTitle``."""
        return MemberString(self.GetTitle, self.SetTitle)

    @fTitle.setter
    def fTitle(self, title: Any) -> None:
        self.SetTitle(title)

    def SetName(self, name: Any) -> None:
        renamed(self)
        self._name = str(name)

    def SetTitle(self, title: Any = "") -> None:
        self._title = str(title)

    def SetNameTitle(self, name: Any, title: Any) -> None:
        self.SetName(name)
        self.SetTitle(title)

    def Compare(self, other: Any) -> int:
        """``Compare``: by name, as a sorted list orders them."""
        mine, theirs = self.GetName(), other.GetName()
        return int(mine > theirs) - int(mine < theirs)

    def IsSortable(self) -> bool:
        """``IsSortable``: a name is something to be ordered by."""
        return True

    def Sizeof(self) -> int:
        return len(self.GetName()) + len(self.GetTitle())


# -- the attribute mixins ---------------------------------------------------------------------

#: Each attribute group's members and the value each starts at, as ROOT's
#: default constructors leave them.
ATTRIBUTES: dict[str, dict[str, Any]] = {
    "TAttLine": {"fLineColor": 1, "fLineStyle": 1, "fLineWidth": 1},
    "TAttFill": {"fFillColor": 1, "fFillStyle": 0},
    "TAttMarker": {"fMarkerColor": 1, "fMarkerStyle": 1, "fMarkerSize": 1.0},
    "TAttText": {
        "fTextAngle": 0.0,
        "fTextSize": 0.05,
        "fTextAlign": 11,
        "fTextColor": 1,
        "fTextFont": 62,
    },
}

#: What each member is kept as: a colour or a style is an int, a size a float.
_FLOATS = {"fMarkerSize", "fTextAngle", "fTextSize"}


def attribute_home(obj: Any, group: str) -> dict[str, Any]:
    """Where ``obj`` keeps one group's members: its xrdroot object's, or its own."""
    held = obj._attribute_holder()
    home = held.get(group) if isinstance(held, dict) else None
    if isinstance(home, dict):
        for member, value in ATTRIBUTES[group].items():
            home.setdefault(member, value)
        return home
    own: dict[str, dict[str, Any]] = obj.__dict__.setdefault("_atts", {})
    return own.setdefault(group, dict(ATTRIBUTES[group]))


def _kept(member: str, value: Any) -> Any:
    """A value as the member keeps it: a colour cast to int, a size to float."""
    if member in _FLOATS:
        return float(value)
    if isinstance(value, str):  # SetLineColor("kBlue"), as PyROOT takes it
        from .colors import named

        return named(value)
    return int(value)


def _setter(group: str, member: str) -> Any:
    def setter(self: Any, value: Any = ATTRIBUTES[group][member]) -> None:
        attribute_home(self, group)[member] = _kept(member, value)

    setter.__doc__ = f"``Set{member[1:]}``: ``{member}`` in the object's ``{group}``."
    return setter


def _getter(group: str, member: str) -> Any:
    def getter(self: Any) -> Any:
        return attribute_home(self, group)[member]

    getter.__doc__ = f"``Get{member[1:]}``: ``{member}`` in the object's ``{group}``."
    return getter


def _alpha_setter(group: str, member: str) -> Any:
    def setter(self: Any, color: Any, alpha: float) -> None:
        from ..graphics.colors import TColor

        seen_through = TColor.GetColorTransparent(int(color), float(alpha))
        attribute_home(self, group)[member] = seen_through

    setter.__doc__ = (
        f"``Set{member[1:]}Alpha``: a colour let through, which is a colour of its own - the one "
        f"``TColor::GetColorTransparent`` finds or makes, whose number ``{member}`` then is."
    )
    return setter


def _dressed(cls: type, group: str) -> None:
    """Give an attribute mixin a ``Set`` and a ``Get`` for each of its group's members."""
    for member in ATTRIBUTES[group]:
        setattr(cls, f"Set{member[1:]}", _setter(group, member))
        setattr(cls, f"Get{member[1:]}", _getter(group, member))
        if member.endswith("Color"):
            setattr(cls, f"Set{member[1:]}Alpha", _alpha_setter(group, member))
    setattr(cls, f"Reset{group[1:]}", _reset(group))
    setattr(cls, f"Copy{group}", _copy_to(group))


class _Attributes:
    """What the attribute mixins share: where the object keeps its members."""

    def _attribute_holder(self) -> Any:
        """The xrdroot members holding the groups, or ``None`` to keep them on the wrapper."""
        return None


class TAttLine(_Attributes):
    """``TAttLine``: a line's colour, style and width."""


class TAttFill(_Attributes):
    """``TAttFill``: a fill's colour and style."""


class TAttMarker(_Attributes):
    """``TAttMarker``: a marker's colour, style and size."""


class TAttText(_Attributes):
    """``TAttText``: text's angle, size, alignment, colour and font."""


def _reset(group: str) -> Any:
    def reset(self: Any, option: str = "") -> None:
        attribute_home(self, group).update(ATTRIBUTES[group])

    return reset


def _copy_to(group: str) -> Any:
    def copied(self: Any, other: Any) -> None:
        attribute_home(other, group).update(attribute_home(self, group))

    return copied


for _mixed in (TAttLine, TAttFill, TAttMarker, TAttText):
    _dressed(_mixed, _mixed.__name__)


class TAtt3D:
    """``TAtt3D``: the mark of a class drawn in three dimensions, with nothing in it."""
