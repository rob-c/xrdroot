"""ROOT's core objects as the writer takes them: a class and its members.

A ``TNamed``, a ``TObjString``, a bare ``TObject``, a ``TList`` of any of
them, a ``TRef``, a ``TRefArray`` and a ``TBits`` are no xrdroot object of
their own - they are ROOT's bookkeeping, and here they are the pyroot classes
of those names - so writing one hands the writer a
:class:`~xrdroot.writer.Record`: the class, and its members as a reader would
have read them back. A list's members are what it holds, each made the same
way, or the xrdroot object a pyroot one stands for.

An object a ``TRef`` may point at, and every reference, is written with the
index of its process among the file's ``ProcessID`` records, which the writer
adds to the file the first time a process is met.

Only the classes themselves are made into records: a macro's class derived
from ``TNamed`` has members of its own, which this does not know of.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ...writer import Record
from .wrapping import from_members, register, register_members, unwrap, wrap

__all__ = ["process_index", "recorded", "tobject_members", "user_list"]

#: ``TObject::kIsOnHeap | kNotDeleted``, the bits every object made with ``new`` carries.
HEAP_BITS = 0x03000000
#: ``TObject::kIsReferenced``: a ``TRef`` may point at the object.
IS_REFERENCED = 1 << 4


def process_index(pid: Any, writer: Any) -> int:
    """The index of ``pid`` - the session's current process when there is none - in the file
    ``writer`` writes into."""
    if pid is None:
        from .references import TProcessID

        pid = TProcessID.GetPID()
    return int(writer.process_index(pid.GetTitle(), pid.GetUniqueID()))


def tobject_members(obj: Any, writer: Any = None) -> dict[str, int]:
    """The ``TObject`` of ``obj``: its identifier and bits, and - written into a file - which
    process numbered it, when a ``TRef`` may point at it."""
    found = {"fUniqueID": int(obj.GetUniqueID()), "fBits": HEAP_BITS | obj._bitword()}
    if writer is not None and obj.TestBit(IS_REFERENCED):
        from .references import TProcessID

        found["pidf"] = process_index(TProcessID.GetProcessWithUID(obj, obj), writer)
    return found


def _named(obj: Any, writer: Any) -> dict[str, Any]:
    held = tobject_members(obj, writer)
    return {"TObject": held, "fName": obj.GetName(), "fTitle": obj.GetTitle()}


def _objstring(obj: Any, writer: Any) -> dict[str, Any]:
    return {"TObject": tobject_members(obj, writer), "fString": obj.GetName()}


def _held(obj: Any, writer: Any) -> list[Any]:
    from ...buffer import Listed

    # TObjArray iteration skips vacant slots, which are part of its on-file layout.
    memo: dict[int, Any] = {}
    for item in obj._items:
        if id(item) not in memo:
            memo[id(item)] = recorded(item, writer)
    items = [memo[id(item)] for item in obj._items]
    if hasattr(obj, "option_of"):
        return Listed(items, [obj.option_of(item) for item in obj])
    return items


def _slots(obj: Any, writer: Any) -> list[Any]:
    """What each slot of a ``TObjArray`` holds, as ROOT writes them: an empty one too."""
    return [None if item is None else recorded(item, writer) for item in obj._items]


def _tref(obj: Any, writer: Any) -> dict[str, Any]:
    plain = {"fUniqueID": obj.GetUniqueID(), "fBits": HEAP_BITS | obj._bitword()}
    return {"TObject": plain, "pidf": process_index(obj.GetPID(), writer)}


def _trefarray(obj: Any, writer: Any) -> dict[str, Any]:
    plain = {"fUniqueID": obj.GetUniqueID(), "fBits": HEAP_BITS | obj._bitword()}
    uids = obj._uids[: obj.GetEntriesFast()]
    return {
        "TObject": plain,
        "fName": obj.GetName(),
        "fLowerBound": obj.GetLowerBound(),
        "pidf": process_index(obj.GetPID(), writer),
        "fUIDs": uids,
    }


def _tbits(obj: Any, writer: Any) -> dict[str, Any]:
    return {"TObject": tobject_members(obj, writer), **obj._members()}


def _macro(obj: Any, writer: Any) -> dict[str, Any]:
    """A ``TMacro``'s members: its name, its lines as records and their parameters.

    The lines are a list ROOT always books, however few, so an empty one is
    written as an empty ``TList`` rather than as no list at all.
    """
    from ...writer import BookedList

    return {
        "TNamed": _named(obj, writer),
        "fLines": BookedList(recorded(line, writer) for line in obj.GetListOfLines()),
        "fParams": obj._params,
    }


def _vector3(obj: Any, writer: Any) -> dict[str, Any]:
    return {"TObject": tobject_members(obj, writer), "fX": obj.X(), "fY": obj.Y(), "fZ": obj.Z()}


def _lorentz(obj: Any, writer: Any) -> dict[str, Any]:
    space = _vector3(obj.Vect(), writer)
    return {"TObject": tobject_members(obj, writer), "fP": space, "fE": obj.E()}


def _entrylist(obj: Any, writer: Any) -> dict[str, Any]:
    return dict(obj._members(_named(obj, writer), tobject_members(obj, writer)))


def _eventlist(obj: Any, writer: Any) -> dict[str, Any]:
    return dict(obj._members(_named(obj, writer)))


def _poly(obj: Any, writer: Any) -> dict[str, Any]:
    from ..polyrecords import poly_members

    return poly_members(obj, tobject_members(obj, writer))


def _polybin(obj: Any, writer: Any) -> dict[str, Any]:
    from ..polyrecords import polybin_members

    return polybin_members(obj, tobject_members(obj, writer))


def _profile_poly(obj: Any, writer: Any) -> dict[str, Any]:
    from ..polyrecords import profile_members

    return profile_members(obj, tobject_members(obj, writer))


def _profile_polybin(obj: Any, writer: Any) -> dict[str, Any]:
    from ..polyrecords import profilebin_members

    return profilebin_members(obj, tobject_members(obj, writer))


#: How each class is made into members, by the name ROOT gives it.
MEMBERS: dict[str, Callable[[Any, Any], Any]] = {
    "TObject": tobject_members,
    "TNamed": _named,
    "TObjString": _objstring,
    "TList": _held,
    "THashList": _held,
    "TObjArray": _slots,
    "TRef": _tref,
    "TRefArray": _trefarray,
    "TBits": _tbits,
    "TMacro": _macro,
    "TVector3": _vector3,
    "TLorentzVector": _lorentz,
    "TEntryList": _entrylist,
    "TEventList": _eventlist,
    "TH2Poly": _poly,
    "TH2PolyBin": _polybin,
    "TProfile2Poly": _profile_poly,
    "TProfile2PolyBin": _profile_polybin,
}
#: The classes that, written, need a file to say which of its processes they name.
PROCESSED = ("TRef", "TRefArray", "TFoam")
#: The collections that keep a name of their own, which ROOT streams inside their record -
#: ``TCollection::fName`` - rather than as part of the members it describes.
NAMED_COLLECTIONS = ("TList", "THashList", "TObjArray")


def recorded(obj: Any, writer: Any = None) -> Any:
    """What the writer is handed for ``obj``: a record of one of ROOT's core classes, the
    xrdroot object a pyroot one stands for, or ``obj`` itself. ``writer`` is the file being
    written into, which an object a reference names, and a reference, are numbered in."""
    made = unwrap(obj)
    if made is not obj:
        return made
    classname = _classname(obj)
    members = MEMBERS.get(classname)
    if members is None or (writer is None and classname in PROCESSED):
        return obj
    # The name it was given, and not the class's that ``GetName`` answers for one given none.
    name = obj._name if classname in NAMED_COLLECTIONS else ""
    return Record(classname, members(obj, writer), obj.GetTitle(), name)


def _classname(obj: Any) -> str:
    """The class a pyroot object of ROOT's own is - and nothing for anything else, such as a
    macro's class derived from one of them."""
    module = type(obj).__module__
    if not module.startswith("xrdroot.pyroot."):
        return ""
    return str(obj.ClassName())


# -- read back ----------------------------------------------------------------------------


def _identity(made: Any, members: Any) -> Any:
    """``made`` given the identifier and bits its record kept."""
    tobject = members if "fBits" in members else members.get("TObject", {})
    made.SetUniqueID(int(tobject.get("fUniqueID", 0)))
    made._store_bits(int(tobject.get("fBits", 0)) & ~HEAP_BITS)
    return made


def _named_from(members: Any) -> Any:
    from .objects import TNamed

    return _identity(TNamed(members.get("fName", ""), members.get("fTitle", "")), members)


def _objstring_from(members: Any) -> Any:
    from .collections import TObjString

    return _identity(TObjString(members.get("fString", "")), members)


def _tobject_from(members: Any) -> Any:
    from .objects import TObject

    return _identity(TObject(), members)


def _axis_from(members: Any) -> Any:
    """An axis that is no histogram's, as ``Event::fMapTAxisp`` of ``roottest/root/io/bigevent``
    holds its keys: a made one's members with what was read in their places. ``TAxis *f //[n]``
    is as many of them."""
    from .axes import TAxis

    if isinstance(members, list):
        return [_axis_from(one) for one in members]
    made = TAxis()
    made._row.update(members)
    return made


def _bits_from(members: Any) -> Any:
    from .bits import TBits

    return _identity(TBits._from_members(members), members)


def _macro_from(members: Any) -> Any:
    from .macros import TMacro

    return _identity(TMacro._from_members(members), members)


def _entry(item: Any, classname: str) -> Any:
    """One object a list read holds, as the namespace has it."""
    from .files import TOther
    from .objects import TObject

    made = wrap(item)
    if isinstance(made, TObject) or not isinstance(made, (dict, list)):
        return made
    found = from_members(classname, made)
    return TOther(classname or "TObject", made) if found is None else found


def _folder_from(members: Any) -> Any:
    """A ``TFolder``, and what is in it: a folder in a folder is one too."""
    from .collections import TList
    from .folders import TFolder

    named = members.get("TNamed", {})
    made = _identity(TFolder(named.get("fName", ""), named.get("fTitle", "")), named)
    made.SetOwner(bool(members.get("fIsOwner", False)))
    for one in _list_from(TList)(members.get("fFolders") or []):
        made.Add(one)
    return made


def _entries(items: Any) -> list[Any]:
    """What a collection read holds, as the namespace has it, an empty slot as ``None``."""
    named = getattr(items, "classes", None) or [""] * len(items)
    return [None if item is None else _entry(item, classname)
            for item, classname in zip(items, named, strict=True)]  # fmt: skip


def _called(held: Any, items: Any) -> Any:
    """The collection ``held`` under the name it was written with, if it was given one."""
    if getattr(items, "name", ""):
        held.SetName(items.name)
    return held


def _list_from(cls: Any) -> Any:
    def made(items: Any) -> Any:
        held = _called(cls(), items)
        named = getattr(items, "classes", None) or [""] * len(items)
        options = getattr(items, "options", None) or [""] * len(items)
        memo: dict[int, Any] = {}
        for item, classname, option in zip(items, named, options, strict=True):
            if id(item) not in memo:
                memo[id(item)] = _entry(item, classname)
            entry = memo[id(item)]
            if option:
                held.link(entry, option)
            else:
                held.Add(entry)
        return held

    return made


def _array_from(items: Any) -> Any:
    """A ``TObjArray``, each object in the slot it had: one that held nothing holds nothing."""
    from .collections import TObjArray

    held = _called(TObjArray(), items)
    for at, entry in enumerate(_entries(items)):
        if entry is not None:
            held.AddAt(entry, at)
    return held


def user_list(items: Any) -> Any:
    """A tree's ``UserInfo``: the ``TList`` of that name, of the ``items`` a file had for it."""
    from .collections import TList

    made = _list_from(TList)(items)
    made.SetName("UserInfo")
    return made


def _poly_from(members: Any) -> Any:
    """A ``TH2Poly`` again, by the part of the kit that has the class, gathered for it."""
    from ..polyrecords import poly_from

    return poly_from(members)


def _profile_poly_from(members: Any) -> Any:
    """A ``TProfile2Poly`` again, likewise."""
    from ..polyrecords import profile_from

    return profile_from(members)


def _polybin_from(members: Any) -> Any:
    from ..polyrecords import polybin_from

    return polybin_from(members)


def _profile_polybin_from(members: Any) -> Any:
    from ..polyrecords import profilebin_from

    return profilebin_from(members)


def _entrylist_from(source: Any) -> Any:
    from ..trees.entrylist import TEntryList

    return _identity(TEntryList._from_engine(source), source.members.get("TNamed", {}))


def _eventlist_from(source: Any) -> Any:
    from ..trees.entrylist import TEventList

    return _identity(TEventList._from_engine(source), source.members.get("TNamed", {}))


def _geometry_from(members: Any) -> Any:
    """A ``TGeoManager`` record, made into the geometry it describes, as ROOT reads one: by
    the geometry part of the kit, loaded only when a file holds a geometry."""
    from ..geom.rootfile import geometry_from_record

    return geometry_from_record(members)


def _extract_from(members: Any) -> Any:
    """A solid of the event display, with those below it, by the display's own part of the
    kit, loaded only when a file holds one."""
    from ..eve7.extracts import read_extract

    return read_extract(members)


def _register() -> None:
    from .collections import THashList, TList

    register_members("TObjArray", _array_from)
    register_members("TGeoManager", _geometry_from)
    register_members("ROOT::Experimental::REveGeoShapeExtract", _extract_from)
    register_members("TH2Poly", _poly_from)
    register_members("TH2PolyBin", _polybin_from)
    register_members("TProfile2Poly", _profile_poly_from)
    register_members("TProfile2PolyBin", _profile_polybin_from)
    register("TEntryList", factory=_entrylist_from)
    register("TEventList", factory=_eventlist_from)
    register_members("TNamed", _named_from)
    register_members("TObjString", _objstring_from)
    register_members("TObject", _tobject_from)
    register_members("TFolder", _folder_from)
    register_members("TList", _list_from(TList))
    register_members("THashList", _list_from(THashList))
    register_members("TAxis", _axis_from)
    register_members("TBits", _bits_from)
    register_members("TMacro", _macro_from)


_register()
