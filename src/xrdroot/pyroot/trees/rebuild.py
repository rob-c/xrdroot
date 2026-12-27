"""An object made again from what one entry of a branch of objects holds.

The reader hands back a whole object as its members - a dictionary, by
the names its class's streamer gives them - and a split collection as a
column of each member. :func:`rebuilt` makes the object a macro's pointer
points at from that: the histogram, the ``TLorentzVector``, the
``std::vector`` of four-vectors or the ``TClonesArray``, reusing the one
already there where ROOT would fill it in place.
"""

from __future__ import annotations

from typing import Any, NamedTuple

import numpy as np

__all__ = ["clones_of_columns", "rebuilt"]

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
        return clones_of_columns(value, current, clones)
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
    from ..core.wrapping import from_members, wrap

    made = from_members(classname, value)  # a ``TNamed``, a ``TList``: as a key of one is read
    if made is not None:
        return made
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


def clones_of_columns(value: Any, current: Any, clones: str = "") -> Any:
    """A ``TClonesArray``: each object the entry held, made again from its members - which
    a split one's branches hand back as a column of each member, a row per object.

    An element of a class the session declared is made by that declaration, which is what
    fills the ``TNamed`` part of ``roottest``'s ``tref_test_pid``: no branch under the
    collection names a base of the class, so a member set one at a time leaves every element
    of the array empty. A class ROOT or the kit describes instead is made by name, as before.
    """
    from ..core.collections import TClonesArray
    from ..core.files import TOther
    from ..core.references import filed_object
    from ..core.wrapping import flat_members, from_members

    classname = str(getattr(value, "classname", None) or getattr(current, "_class", clones))
    made = current if isinstance(current, TClonesArray) else TClonesArray(classname)
    made.Clear()
    rows = _Rows(classname)
    for at, members in enumerate(_objects(value)):
        obj = rows.made(members)
        if obj is None:
            flat = flat_members(members)
            obj = from_members(classname, flat)
            if obj is None:
                obj = TOther(classname, flat)  # it says what it was, and no more
        filed_object(obj)
        made.AddAt(obj, at)
    return made


class _Rows:
    """The objects of one read of a class C++ declared in this session, from their members.

    The branches under a split object name a member by its own name alone, never by the base
    that declares it, so the row a class's reader takes - a base's members under the base's
    name - is put together here from the declaration, which is all ROOT's dictionary knows
    of a class too. Where each member goes is the same for every object with the same
    columns, so it is worked out once for a read: an entry of ``tree130_jets``'s events holds
    thousands of hits, and the classes declared are searched by name to place each member.
    """

    def __init__(self, classname: str) -> None:
        self._classname = classname
        self._cls = _described(classname)
        self._plans: dict[tuple[str, ...], _Plan] = {}

    def made(self, members: Any) -> Any:
        """One object from its members - or ``None`` when no class of that name was declared,
        and a part of the kit makes it instead."""
        from ..core.declared import made_from

        if self._classname == "TLorentzVector":
            return _lorentz(members, None)
        if self._classname == "TVector3":
            return _spatial(members, None)
        if self._cls is None or not isinstance(members, dict):
            return None
        names = tuple(members)
        plan = self._plans.get(names)
        if plan is None:
            plan = self._plans[names] = _plan(self._cls, names)
        return made_from(self._classname, _by_base(plan, members))


def _described(classname: str) -> Any:
    """The class ``classname`` if C++ declared it - if its translation says its members."""
    from ..core.declared import find_class

    cls = find_class(classname)
    return cls if getattr(cls, "__dict__", {}).get("_cxx_layout_") is not None else None


class _Plan(NamedTuple):
    """Where the columns of one object's row go, as a class's reader takes its members."""

    #: The members the class declares itself, each with the column that holds it - or, for a
    #: member that is an object split in its turn, the columns of that object's own members.
    own: tuple[tuple[str, str | dict[str, str]], ...]
    #: The columns no declared class names, which are those of a base the namespace describes.
    rest: tuple[str, ...]
    #: The bases by name, each with its own plan where C++ declared it.
    bases: tuple[tuple[str, _Plan | None], ...]


def _plan(cls: Any, names: tuple[str, ...]) -> _Plan:
    """Which of the columns ``names`` belong to ``cls`` itself, and which to each base."""
    _name, bases, fields = cls.__dict__["_cxx_layout_"]
    columns = ((str(key), _column(names, str(key))) for key, *_ in fields)
    return _Plan(
        own=tuple((key, column) for key, column in columns if column),
        rest=tuple(name for name in names if not _declares(cls, name)),
        bases=tuple((str(base), _plan_of_base(str(base), names)) for base in bases),
    )


def _plan_of_base(base: str, names: tuple[str, ...]) -> _Plan | None:
    """The plan of a base C++ declared, or ``None`` for one of the namespace's own."""
    owner = _described(base)
    return None if owner is None else _plan(owner, names)


def _by_base(plan: _Plan, flat: dict[str, Any]) -> dict[str, Any]:
    """One object's members grouped under the base each belongs to, as a class's reader takes
    them: the members its class declares itself, and under each of its bases - declared, or
    one of the namespace's own - the members of that base.
    """
    row: dict[str, Any] = {
        key: flat[column]
        if isinstance(column, str)
        else {inner: flat[name] for inner, name in column.items()}
        for key, column in plan.own
    }
    for base, owner in plan.bases:
        row[base] = (
            {name: flat[name] for name in plan.rest} if owner is None else _by_base(owner, flat)
        )
    return row


def _column(names: tuple[str, ...], key: str) -> str | dict[str, str]:
    """The column that holds one member: the one named for it, or the one named for it and the
    dimensions of a fixed array - ``fEventTime[3]`` is ``fEventTime``'s three numbers, which
    the branch is named after and the member is not. A member that is an object split in its
    turn has a column for each of its own, ``fTriggerBits.fNbits``; one with no column at all
    has none of those either.
    """
    if key in names:
        return key
    for name in names:
        if name.startswith(f"{key}["):
            return name
    return {name.partition(".")[2]: name for name in names if name.startswith(f"{key}.")}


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
    how wide one object's value is, which is what the column alone cannot. A list column
    already holds each object's own array, as an array of objects does, and needs no cut.
    """
    if not isinstance(value, dict):
        return list(value)
    columns = {
        # A list holds each object's own array, as long as the object says: no rows to count.
        name: column if isinstance(column, list) else np.asarray(column).tolist()
        for name, column in value.items()
    }
    widths = {name: _column_width(name, value[name]) for name in columns}
    count = max((len(rows) // widths[name] for name, rows in columns.items()), default=0)
    return [
        {name: _of_object(column, at, widths[name]) for name, column in columns.items()}
        for at in range(count)
    ]


def _of_object(column: list[Any], at: int, width: int) -> Any:
    """One object's part of a member's column: its number, or its ``width`` of them."""
    return column[at] if width == 1 else column[at * width : (at + 1) * width]


def _width(name: str) -> int:
    """How many numbers of a column one object's value of it takes: a fixed array's length."""
    _, _, rest = name.partition("[")
    return int(rest.rstrip("]")) if rest else 1


def _column_width(name: str, column: Any) -> int:
    """How much of a column one object takes: a list column is already one entry per object."""
    return 1 if isinstance(column, list) else _width(name)
