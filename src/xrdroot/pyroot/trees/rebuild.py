"""An object made again from what one entry of a branch of objects holds.

The reader hands back a whole object as its members - a dictionary, by
the names its class's streamer gives them - and a split collection as a
column of each member. :func:`rebuilt` makes the object a macro's pointer
points at from that: the histogram, the ``TLorentzVector``, the
``std::vector`` of four-vectors or the ``TClonesArray``, reusing the one
already there where ROOT would fill it in place.
"""

from __future__ import annotations

from typing import Any

import numpy as np

__all__ = ["rebuilt"]

#: GenVector's Cartesian coordinates, in the order ``SetCoordinates`` takes them.
COORDINATES = ("fX", "fY", "fZ", "fT")

#: What a helper answers for a class it does not shape, which is no object of any class.
_NOTHING = object()


def rebuilt(classname: str, value: Any, current: Any, clones: str = "") -> Any:
    """The object ``value`` - one entry's members - stands for, ``current`` filled if it can be;
    ``clones`` is the class a ``TClonesArray`` branch says its objects are."""
    from ..vectors import TARRAYS

    if classname in TARRAYS:
        return _tarray(TARRAYS[classname], value, current)
    shaped = _shaped(classname, value, current)
    if shaped is not _NOTHING:
        return shaped
    if classname == "TClonesArray":
        return _clones(value, current, clones)
    declared = _declared(classname, value, current)
    return _streamed(classname, value, current) if declared is None else declared


def _shaped(classname: str, value: Any, current: Any) -> Any:
    """The classes whose members are no rows: a four-vector, a spatial one, a ``std::pair``.

    ``_NOTHING`` for a class this does not shape, which the caller reads the other ways.
    """
    from ...cppstd.containers import is_container_class
    from ..core.reflection import _synthetic_pair

    if is_container_class(classname) and "PxPyPzE4D" in classname:
        return _four_vectors(value, current)
    if classname == "TLorentzVector":
        return _lorentz(value, current)
    if classname == "TVector3":
        return _spatial(value, current)
    if _synthetic_pair(classname):
        return _pair(classname, value, current)
    return _NOTHING


def _streamed(classname: str, value: Any, current: Any) -> Any:
    """A graph read through SetBranchAddress must retain the caller's object identity."""
    from ...kinds import dress
    from ..core.graphs import TGraph
    from ..core.wrapping import wrap

    obj = dress(classname, value)
    if isinstance(current, TGraph):
        current._adopted(obj)
        return current
    return wrap(obj)


def _pair(classname: str, value: Any, current: Any) -> Any:
    """A ``std::pair`` read whole, made again from one entry's members.

    A pair is no class this session declared, but it is as makeable as one: a default-made
    one holds a zero of each member, and one entry's members fill it as any whole object's
    fill the object a pointer points at.
    """
    from ..core.declared import new_value

    made = current if hasattr(current, "first") else new_value(classname)
    for member in ("first", "second"):
        setattr(made, member, value.get(member))
    return made


def _declared(classname: str, value: Any, current: Any) -> Any:
    """An object of a class C++ declared, made again from one entry's members - into the one
    the pointer points at already, as ROOT reads into it - or ``None`` for any other class."""
    from ...wdeclared import parse_type
    from ..core.declared import converted, find_class

    cls = find_class(classname)
    if cls is None:
        return None
    return converted(value, parse_type(classname), current)


def _tarray(cls: Any, value: Any, current: Any) -> Any:
    """One of ROOT's ``TArray`` classes, read whole: the values its count word says.

    A branch of a ``TArrayD`` holds each entry as that count and then the values, which is what
    the class's own ``Streamer`` writes, so the object a reader hands a macro is the array of
    them; an array the caller already holds is filled in place, as ROOT fills it.
    """
    made = current if isinstance(current, cls) else cls(0)
    values = np.asarray(value).ravel()
    made.Set(len(values), values)
    return made


def _four_vectors(value: dict[str, Any], current: Any) -> Any:
    """A ``std::vector<XYZTVector>``, one vector per row of each coordinate's column."""
    from ..core.genvector import XYZTVector
    from ..stl import std

    made = current if hasattr(current, "push_back") else std.vector["ROOT::Math::XYZTVector"]()
    made.clear()
    columns = [np.asarray(value[f"fCoordinates.{name}"]) for name in COORDINATES]
    for row in zip(*columns, strict=True):
        made.push_back(XYZTVector(*(float(x) for x in row)))
    return made


def _spatial(value: dict[str, Any], current: Any) -> Any:
    from ..core.vectors import TVector3

    made = current if isinstance(current, TVector3) else TVector3()
    made.SetXYZ(value["fX"], value["fY"], value["fZ"])
    return made


def _lorentz(value: dict[str, Any], current: Any) -> Any:
    from ..core.vectors import TLorentzVector

    made = current if isinstance(current, TLorentzVector) else TLorentzVector()
    p = value["fP"]
    made.SetPxPyPzE(p["fX"], p["fY"], p["fZ"], value["fE"])
    return made


def _clones(value: Any, current: Any, clones: str = "") -> Any:
    """A ``TClonesArray``: each object the entry held, made again from its members - which
    a split one's branches hand back as a column of each member, a row per object.

    An element of a class the session declared is made by that declaration, which is what
    fills the ``TNamed`` part of ``roottest``'s ``tref_test_pid``: no branch under the
    collection names a base of the class, so a member set one at a time leaves every element
    of the array empty. A class ROOT or the kit describes instead is made by name, as before.
    """
    from ..core.collections import TClonesArray
    from ..core.references import filed_object
    from ..core.wrapping import from_members

    classname = str(getattr(value, "classname", None) or getattr(current, "_class", clones))
    made = current if isinstance(current, TClonesArray) else TClonesArray(classname)
    made.Clear()
    for at, members in enumerate(_objects(value)):
        obj = _member(classname, members)
        if obj is None:
            flat = _flat(members)
            obj = from_members(classname, flat)
            if obj is None:
                obj = _drawn(classname, flat)
        filed_object(obj)
        made.AddAt(obj, at)
    return made


def _member(classname: str, members: Any) -> Any:
    """One object of a class C++ declared in this session, from the members read for it - or
    ``None`` when no class of that name was declared, and a part of the kit makes it instead.

    The branches under a split object name a member by its own name alone, never by the base
    that declares it, so the row a class's reader takes - a base's members under the base's
    name - is put together here from the declaration, which is all ROOT's dictionary knows
    of a class too.
    """
    from ..core.declared import made_from

    cls = _described(classname)
    if cls is None or not isinstance(members, dict):
        return None
    return made_from(classname, _by_base(cls, members))


def _described(classname: str) -> Any:
    """The class ``classname`` if C++ declared it - if its translation says its members."""
    from ..core.declared import find_class

    cls = find_class(classname)
    return cls if getattr(cls, "__dict__", {}).get("_cxx_layout_") is not None else None


def _by_base(cls: Any, flat: dict[str, Any]) -> dict[str, Any]:
    """One object's members grouped under the base each belongs to, as a class's reader takes
    them: the members ``cls`` declares itself, and under each of its bases - declared, or one
    of the namespace's own - the members of that base.
    """
    _name, bases, fields = cls.__dict__["_cxx_layout_"]
    row = {}
    for key, *_ in fields:
        found = _column(flat, str(key))
        if found is not _MISSING:
            row[str(key)] = found
    rest = {key: value for key, value in flat.items() if not _declares(cls, key)}
    for base in bases:
        owner = _described(str(base))
        row[str(base)] = _by_base(owner, flat) if owner is not None else dict(rest)
    return row


#: What :func:`_column` answers for a member the row has no column for.
_MISSING = object()


def _column(flat: dict[str, Any], key: str) -> Any:
    """One member's value from an object's row: the column named for it, or the one named for
    it and the dimensions of a fixed array - ``fEventTime[3]`` is ``fEventTime``'s three
    numbers, which the branch is named after and the member is not.
    """
    if key in flat:
        return flat[key]
    for name, value in flat.items():
        if name.startswith(f"{key}["):
            return value
    return _MISSING


def _declares(cls: Any, key: str) -> bool:
    """Does ``cls`` or a base of it name ``key`` among the members it declares?"""
    _name, bases, fields = cls.__dict__["_cxx_layout_"]
    if any(str(name) == key for name, *_ in fields):
        return True
    return any(
        owner is not None and _declares(owner, key)
        for owner in map(_described, (str(base) for base in bases))
    )


def _objects(value: Any) -> list[Any]:
    """The objects of an entry: as they are, or, from a column per member, a row each.

    A member that is a fixed-size array - ``TParticle::fMother``, whose branch ROOT names
    ``fMother[2]`` - is that many numbers in the column for every object, so one object's
    row takes its own two and the next one's follow: the bracket in the branch's name says
    how wide one object's value is, which is what the column alone cannot.
    """
    if not isinstance(value, dict):
        return list(value)
    columns = {name: list(np.asarray(column).tolist()) for name, column in value.items()}
    widths = {name: _width(name) for name in columns}
    count = max((len(rows) // widths[name] for name, rows in columns.items()), default=0)
    return [
        {
            name: column[at] if widths[name] == 1
            else column[at * widths[name] : (at + 1) * widths[name]]
            for name, column in columns.items()
        }
        for at in range(count)
    ]


def _width(name: str) -> int:
    """How many numbers of a column one object's value of it takes: a fixed array's length."""
    _, _, rest = name.partition("[")
    return int(rest.rstrip("]")) if rest else 1


def _drawn(classname: str, members: dict[str, Any]) -> Any:
    """A drawing object - a ``TLine``, a ``TMarker`` - made and given the members it keeps."""
    import importlib

    obj = getattr(importlib.import_module("xrdroot.pyroot"), classname)()
    kept = getattr(obj, "members", {})
    kept.update({name: value for name, value in members.items() if name in kept})
    return obj


def _flat(members: dict[str, Any]) -> dict[str, Any]:
    """An object's members with its bases' members beside its own, as ROOT names them."""
    flat: dict[str, Any] = {}
    for name, value in members.items():
        if isinstance(value, dict):
            flat.update(_flat(value))
        else:
            flat[name] = value
    return flat
