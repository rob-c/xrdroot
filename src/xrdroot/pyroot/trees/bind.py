"""``SetBranchAddress`` of a branch of objects: what each entry is read into.

``Vector3 *v = 0; T->SetBranchAddress("v3", &v)`` hands the tree a pointer
it is to make an object for and fill at every ``GetEntry``. A split object
is read a member at a time - each branch under it into its member of the one
object, so ``T->GetBranch("fY")->GetEntry(i)`` fills ``v->fY`` alone, as
ROOT's does - and a whole object, a histogram or a collection is made again
from what the entry holds.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ...errors import UnsupportedFeatureError
from ...wbranch import CLONES
from .addresses import Address

__all__ = ["bind_object", "is_object"]

#: GenVector's Cartesian four-vector, by the name its branches are written under.
LORENTZ = "ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<double> >"
#: Where each of its coordinates is among ``(x, y, z, t)``.
COORDINATES = {"fX": 0, "fY": 1, "fZ": 2, "fT": 3}


def is_object(branch: Any) -> bool:
    """Is this a branch of objects - not of numbers, nor of a standard container of them?

    A branch of a container is read into the container's own address - a ``std::vector``
    leaf already is one, and a map or a set is named by its class - as a container made
    whole again from a rebuilt copy could never be read into the pointer bound. A
    ``std::pair`` stands among the containers, but a branch of one is an object's: it is
    the pair itself the address points at that a reader fills, member by member.
    """
    if not branch.classname or not branch.leaves:
        return bool(branch.children)
    from ..core.reflection import _synthetic_pair

    if _synthetic_pair(branch.classname) and not branch.leaves[0].vector:
        return True
    if not branch.leaves[0].vector and not _is_container(branch.classname):
        return True
    return bool(branch.children)


def _is_container(classname: str) -> bool:
    """Does ``classname`` name a standard container this kit makes?"""
    from ...cppstd.containers import is_container_class

    return is_container_class(classname)


def _class(classname: str) -> Any:
    """What makes an object of ``classname``: a macro's class, or ROOT's.

    A ``std::pair`` is none of those, but it is as makeable as any of them: a default-made
    one holds a zero of each member, which is what reading a null pointer's branch into one
    needs. Every other class this session has not declared stays refused, with the macro that
    would declare it named.
    """
    import importlib

    from ..core.declared import find_class
    from ..core.reflection import _synthetic_pair

    found = find_class(classname)
    if found is not None:
        return found
    if classname == LORENTZ:
        return importlib.import_module("xrdroot.pyroot.core.genvector").XYZTVector
    if _synthetic_pair(classname):
        from ..core.declared import new_value

        return lambda: new_value(classname)
    raise UnsupportedFeatureError(
        f"the branch holds {classname} split member by member, and this session has no "
        f"declaration of {classname} to make one of; run the macro that declares it first, "
        f"or read each member's branch on its own"
    )


def _object(address: Any, classname: str) -> Any:
    """The object a pointer points at, made of ``classname`` if it points at nothing yet."""
    from ..core.declared import NativeObject

    if isinstance(address, NativeObject) or not hasattr(address, "value"):
        return address
    held = address.value
    if held is None or (isinstance(held, int) and held == 0):
        held = address.value = _class(classname)()
    return held


class _Member(Address):
    """One member of the object a split branch is read into."""

    def __init__(self, obj: Any, name: str) -> None:
        from ...pycxx.symbols import member_name

        self.obj, self.name = obj, member_name(name)

    def get(self, count: int | None = None) -> Any:
        return getattr(self.obj, self.name)

    def put(self, value: Any) -> None:
        setattr(self.obj, self.name, value)


class _ObjectMember(Address):
    """A member of the class a split branch holds, given its column's value as the member's
    own type holds it.

    A member that is a class becomes an object of the class the session declares for it -
    the record's members filled by name - which is how ROOT reads a file an older model
    wrote: the loaded dictionary's class takes what the record holds, a renamed member
    class and all, so a dump walked by the new dictionary answers what the old one wrote.
    """

    def __init__(self, obj: Any, name: str, made: Callable[[Any, Any], Any]) -> None:
        from ...pycxx.symbols import member_name

        self.obj, self.name, self.made = obj, member_name(name), made

    def get(self, count: int | None = None) -> Any:
        return getattr(self.obj, self.name, None)

    def put(self, value: Any) -> None:
        setattr(self.obj, self.name, self.made(value, self.get()))


class _BaseMember(Address):
    """A column holding a base class's members: the base of a split object's class, named
    as a column of its own - filled onto the object, whose attributes the base's members
    are, exactly as the same base nested in a whole record's row is filled."""

    def __init__(self, obj: Any, base: str) -> None:
        self.obj, self.base = obj, base

    def get(self, count: int | None = None) -> Any:
        return None

    def put(self, value: Any) -> None:
        from ..core.declared import fill_base

        fill_base(self.obj, type(self.obj), self.base, value)


class _Inside(Address):
    """A column of a member's own members - ``m_d.m_a`` - into the member's object.

    The branch lists a member's whole column before the split leaves of it, so the member
    is already the object its class makes when a leaf of it is read; a member left a row -
    a class this session does not declare - takes the leaf into the row's own key, where a
    reader that hands the row on finds it.

    A member that holds a ``TClonesArray`` is a collection ROOT splits into a count and a
    column per member of every object, which the reader hands over as one row of columns
    under the collection's own name: the array the constructor made is filled from that row
    (:func:`.rebuild.rebuilt`), as a branch of the array on its own is. The leaves under it
    are those columns, so there is nothing left for them to write.
    """

    def __init__(self, obj: Any, path: list[str], clones: str = "") -> None:
        from ...pycxx.symbols import member_name

        self.obj = obj
        self.clones = clones
        self.path = [member_name(part) for part in path[:-1]]
        self.last, self.raw = member_name(path[-1]), path[-1]

    def get(self, count: int | None = None) -> Any:
        held = self.obj
        for part in self.path:
            held = getattr(held, part, None)
            if held is None:
                return None
        return held[self.raw] if isinstance(held, dict) else getattr(held, self.last, None)

    def put(self, value: Any) -> None:
        from ..core.collections import TClonesArray

        held = self.obj
        for part in self.path:
            held = getattr(held, part, None)
            if held is None:
                return
        if isinstance(held, dict):
            held[self.raw] = value
            return
        if isinstance(held, TClonesArray):
            return  # the array's objects are made from the columns of the array itself
        current = getattr(held, self.last, None)
        if self.clones or isinstance(current, TClonesArray):
            from .rebuild import rebuilt

            setattr(held, self.last, rebuilt("TClonesArray", value, current, self.clones))
            return
        setattr(held, self.last, value)


class _Coordinate(Address):
    """One Cartesian coordinate of a GenVector four-vector read into."""

    def __init__(self, obj: Any, at: int) -> None:
        self.obj, self.at = obj, at

    def get(self, count: int | None = None) -> Any:
        return self.obj._cartesian()[self.at]

    def put(self, value: Any) -> None:
        now = list(self.obj._cartesian())
        now[self.at] = float(value)
        self.obj._set_cartesian(now)


def _member(
    obj: Any,
    column: str,
    members: dict[str, Any] | None = None,
    branch: str = "",
    bases: tuple[str, ...] = (),
    clones: str = "",
) -> Address:
    # ROOT names the branch of a member that is a fixed array with its dimensions - `foo[2]` -
    # and the member the numbers go to is `foo`.
    # A split branch prefixes its members' columns with its own name - and an object branch
    # keeps the trailing dot ROOT's `TBranchElement` gives it, so `TestA.`'s columns are
    # `TestA.m_c`: the prefix is the branch's name without its dot, which may have others in it.
    own = column.removeprefix(f"{branch.rstrip('.')}.") if branch else column
    parts = [part.partition("[")[0] for part in own.split(".")]
    if getattr(obj, "SYSTEM", None) is not None and parts[-1] in COORDINATES:
        return _Coordinate(obj, COORDINATES[parts[-1]])  # an engine object: its last part names it
    # A split base contributes a branch name, but its fields live on the derived object.
    if len(parts) > 1 and parts[0] in bases:
        parts = parts[1:]
    if clones:
        return _Inside(obj, parts, clones)
    return _class_member(obj, parts, members, bases)


def _class_member(obj: Any, parts: list[str], members: dict[str, Any] | None,
                  bases: tuple[str, ...]) -> Address:
    """A column of a class a session declares - or of an engine object, whose members the
    engine's own lookup answers - given the parts of the column's name.

    A declared class binds a member by the class's own members: one member of its own, a base
    named as a column of its own, or a member's members one at a time. An engine object takes
    the last part of the name, as it always did.
    """
    head = parts[0]
    if members is not None and head in members and len(parts) == 1:
        return _ObjectMember(obj, head, members[head])
    if head in bases and len(parts) == 1:
        return _BaseMember(obj, head)
    if len(parts) > 1 and (members or bases):
        return _Inside(obj, parts)  # a declared class: member by member
    return _Member(obj, parts[-1])


class _Whole(Address):
    """A whole object, made again from each entry's members and put where the pointer is."""

    def __init__(self, address: Any, classname: str, clones: str = "") -> None:
        self.address, self.classname, self.clones = address, classname, clones

    def get(self, count: int | None = None) -> Any:
        from ..core.declared import NativeObject

        if isinstance(self.address, NativeObject):
            return self.address
        return getattr(self.address, "value", self.address)

    def put(self, value: Any) -> None:
        from .rebuild import rebuilt

        made = rebuilt(self.classname, value, self.get(), self.clones)
        if made is not self.address and hasattr(self.address, "value"):
            self.address.value = made

    def __getattr__(self, name: str) -> Any:
        """Anything else is the object's own: ``GetAddress()`` gives the pointer a macro set,
        so ``ptr->at(0)`` and ``ptr->size()`` reach the vector the pointer holds."""
        if name == "address":  # before ``address`` exists, as ``__init__`` sets it last
            raise AttributeError(name)
        return getattr(self.get(), name)


class _Gathered(Address):
    """One column of an object of ROOT's own - a ``TNamed``'s title - split by member.

    The kit makes such an object of all its members at once, as it makes one of a key in a
    file, so each column goes into a row they share, and the object is made anew when an entry
    has put the last of them. A base is the row too: what it names is among the same columns.
    """

    def __init__(self, whole: _Whole, row: dict[str, Any], name: str, last: bool) -> None:
        self.whole, self.row, self.name, self.last = whole, row, name, last

    def get(self, count: int | None = None) -> Any:
        return self.row.get(self.name)

    def put(self, value: Any) -> None:
        self.row[self.name] = value
        if self.last:
            self.whole.put(self.row)


def _gathered(branch: Any, address: Any) -> dict[str, Address] | None:
    """The addresses of an object of ROOT's own that a branch holds split by member, or
    ``None`` for one of another class."""
    from ...writer import _closure
    from ..core.wrapping import FROM_MEMBERS

    classname = _requested(address, branch.classname)
    if classname not in FROM_MEMBERS:
        return None
    whole = _Whole(address, classname)
    row: dict[str, Any] = {}
    row.update(dict.fromkeys(_closure({classname: None}), row))
    columns = [leaf.column for child in branch.children for b in child.walk() for leaf in b.leaves]
    return {
        column: _Gathered(whole, row, column.rpartition(".")[2].partition("[")[0],
                          column == columns[-1])
        for column in columns
    }  # fmt: skip


def _clones_name(branch: Any) -> str:
    """Only the count branch owns the collection. Its children just hold columns."""
    return str(branch.clones) if branch.btype == CLONES else ""


def bind_object(branch: Any, address: Any) -> dict[str, Address]:
    """What each column of a branch of objects is read into, given the pointer to read into."""
    if branch.fid == -2 and branch.children:  # split: a member at a time, into one object
        gathered = _gathered(branch, address)
        return _by_member(branch, address) if gathered is None else gathered
    # A whole object's branch is read into the class the pointer asked for where the session
    # declares it - the same law the split read keeps above - and the branch's own otherwise.
    whole = _Whole(address, _requested(address, branch.classname), branch.clones)
    return {branch.leaves[0].column: whole}


def _by_member(branch: Any, address: Any) -> dict[str, Address]:
    """Each column of a split object of a class C++ declared, into that member of the object."""
    classname = _requested(address, branch.classname)
    obj = _object(address, classname)
    members = _members_of(classname)
    bases = _bases_of(classname)
    held = [b for child in branch.children for b in child.walk()]
    return {
        leaf.column: _BaseMember(obj, bases[b.fid]) if b.name == branch.name and bases
        else _member(obj, leaf.column, members, branch.name, bases, _clones_name(b))
        for b in held for leaf in b.leaves
    }  # fmt: skip


def _requested(address: Any, classname: str) -> str:
    """The class a branch of objects is read into: the pointer's own declared type where the
    session declares it, and the branch's otherwise.

    Reading a file an older model wrote is exactly this: the macro declares the new model's
    classes and asks the tree to read into one of them, so the branch's class - the old
    name, which nothing here declares - gives way to the class that was asked for, and the
    record's members fill by name into it. ROOT's own data-model-evolution tests live here.
    """
    from ...pycxx.runtime.namespace import DECLARED

    spelled = str(getattr(address, "ctype", "") or "").replace("*", "").strip()
    # A base pointer can receive a derived object. Keep the branch's dynamic layout.
    if spelled in DECLARED and spelled not in _bases_of(classname):
        return spelled
    return classname


def _members_of(classname: str) -> dict[str, Callable[[Any, Any], Any]]:
    """How each member a session-declared class declares is given the value read for it and the
    one it has, by member name.

    A split branch binds one column per member - and per member of a member - so the type
    the class declares is what says how a column's value becomes the member. Empty for a
    class this session has not declared, whose members keep the plain set they always had.
    A ``std::pair`` is no session-declared class, but its two members are as rooted as any
    class's: the ``TClass`` of one answers them, so a split branch of one - a pair a writer
    splits into ``first`` and ``second`` - binds them as any class's members.
    """
    from ..core.reflection import _pair_fields

    pair = _pair_fields(classname)
    if pair is not None:
        return {name: _maker(spelled, comment) for name, spelled, comment, _dims in pair}
    cls = _declared_class(classname)
    if cls is None:
        return {}
    return {
        str(name): _maker(str(spelled), str(comment))
        for name, spelled, comment, _dims in cls.__dict__["_cxx_layout_"][2]
        if not str(comment).startswith("!")
    }


def _maker(spelled: str, comment: str) -> Callable[[Any, Any], Any]:
    """How a member of the type ``spelled`` is given what was read for it."""
    from ...wdeclared import parse_type
    from ..core.declared import acting, converted

    found = parse_type(spelled)
    return acting(comment, lambda value, current: converted(value, found, current))


def _declared_class(classname: str) -> Any:
    from ..core.declared import find_class

    return find_class(classname)


def _bases_of(classname: str) -> tuple[str, ...]:
    """The base classes a session-declared class starts with, by name."""
    cls = _declared_class(classname)
    return () if cls is None else tuple(str(base) for base in cls.__dict__["_cxx_layout_"][1])
