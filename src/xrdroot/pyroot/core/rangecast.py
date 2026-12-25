"""``ROOT::Detail::TRangeStaticCast``/``TRangeDynCast``, and the type a range's element has.

``for (auto bcl : *cl->GetListOfBases())`` hands its body a ``TObject *`` whatever each
object really is, because that is the type the collection's iterators name. ``Class()`` is
a *static* member of the class in C++, so the compiler resolves ``bcl->Class()`` to
``TObject::Class()`` and ROOT prints ``TObject`` for a ``TBaseClass`` a list holds. Python
finds ``Class`` on the object and so prints the class each object really is, which is right
for a call the macro wrote on a variable it declared itself and wrong for one a range gave
it. An element a collection hands out is therefore wrapped: the wrapper is the object in
every respect but ``Class``, which answers the range's static type.

``TRangeStaticCast<T>`` and ``TRangeDynCast<T>`` are what a macro writes to say that type
itself: the first gives every object as a ``T *`` as ``static_cast`` does - no check, the
object unchanged - and the second only the objects that really are a ``T``, ``nullptr``
for the rest, as ``dynamic_cast`` does.
"""

from __future__ import annotations

import copy
from typing import Any

__all__ = ["TypedElement", "TRangeStaticCast", "TRangeDynCast", "RangeStaticCast",
           "RangeDynCast", "Detail", "TKeyMapNode"]


class TypedElement:
    """One object of a collection as C++'s range-for gives it: statically of the range's type.

    Everything asked of it is the object's own, save ``Class``, which is the *static*
    member of the type the range declared - so ``for (auto bcl : *list) bcl->Class()``
    answers what ROOT answers. ``isinstance`` sees the object's own class, so what the
    macro hands on to the library is still the object C++ would hand it.
    """

    __slots__ = ("_object", "_static")

    def __init__(self, obj: Any, static: Any) -> None:
        object.__setattr__(self, "_object", obj)
        object.__setattr__(self, "_static", static)

    @property  # type: ignore[misc]  # an object's class is not settable, as ROOT's is not
    def __class__(self) -> Any:
        return type(self._object)

    def Class(self) -> Any:
        """``bcl->Class()``: the declared type's own, which C++ resolves the call to."""
        return self._static.Class()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._object, name)

    def __copy__(self) -> Any:
        """``auto v = *element``: a copy of the object itself, which is what C++ copies."""
        return copy.copy(self._object)

    def __deepcopy__(self, memo: dict[int, Any]) -> Any:
        """A copy sharing nothing with the object, as a C++ copy of it shares nothing."""
        return copy.deepcopy(self._object, memo)

    def __setattr__(self, name: str, value: Any) -> None:
        setattr(self._object, name, value)

    def __delattr__(self, name: str) -> None:
        delattr(self._object, name)

    def __eq__(self, other: object) -> bool:
        return bool(self._object == _unwrapped(other))

    def __ne__(self, other: object) -> bool:
        return bool(self._object != _unwrapped(other))

    def __hash__(self) -> int:
        return hash(self._object)

    def __str__(self) -> str:
        return str(self._object)

    def __repr__(self) -> str:
        return repr(self._object)

    def __bool__(self) -> bool:
        return bool(self._object)

    def __getitem__(self, index: Any) -> Any:
        """``v[i]``: the element the object itself holds, as C++'s own subscript does."""
        return self._object[index]


def _unwrapped(other: object) -> Any:
    """What another wrapper of these holds, so two wrappers of one object compare as it does."""
    return other._object if isinstance(other, TypedElement) else other


def elements_of(collection: Any, static: Any) -> list[TypedElement]:
    """A collection's objects, each as the range gives it, statically of ``static``."""
    return [TypedElement(item, static) for item in collection]


def _class_named(name: str) -> Any:
    """The class ROOT has by that name - else the refusal.

    The template argument is the class itself (``TRangeStaticCast<TBaseClass>``) or, in
    the ``ROOT::`` pair that works on any range, a pointer type - ``RangeStaticCast<const
    ClassB *>`` - whose class is the one the pointer names. A class the program declared
    is not in the namespace, so the interpreter's own table is asked second.
    """
    bare = name.strip().removeprefix("const ").strip().rstrip("* ").strip()
    import xrdroot.pyroot as namespace  # asked for a name, it gathers the module holding it

    found = getattr(namespace, bare, None)
    if not isinstance(found, type):
        from .declared import find_class

        found = find_class(bare)
    if not isinstance(found, type):
        raise TypeError(
            f"ROOT::RangeStaticCast<{name}> names no class this namespace has; "
            f"name a ROOT class, such as TBaseClass, that it declares"
        )
    return found


class _RangeCast:
    """A typed range over a collection: ``TRangeStaticCast<T>``, or ``TRangeDynCast<T>``.

    A macro writes ``TRangeStaticCast<TBaseClass>(*list)``, which is this factory indexed
    by the class's name - the argument a template is named by here - and then called with
    the collection.
    """

    __slots__ = ("_checked",)

    def __init__(self, checked: bool) -> None:
        self._checked = checked

    def __getitem__(self, name: str) -> Any:
        return lambda collection: self._range(str(name), collection)

    def _range(self, name: str, collection: Any) -> list[Any]:
        static = _class_named(name)
        if not self._checked:
            return elements_of(collection, static)
        return [item if isinstance(item, static) else None for item in collection]


#: ``ROOT::Detail::TRangeStaticCast<T>(c)``: ``c``'s objects as ``T *``, unchecked.
TRangeStaticCast = _RangeCast(checked=False)

#: ``ROOT::Detail::TRangeDynCast<T>(c)``: ``c``'s objects that are a ``T``, ``None`` for the
#: rest, as ``dynamic_cast`` gives ``nullptr``.
TRangeDynCast = _RangeCast(checked=True)

#: ``ROOT::RangeStaticCast<T *>(r)``: any range's elements as ``T *``, unchecked - what the
#: ``Detail`` pair is to a collection, and the one a C array of pointers is cast with.
RangeStaticCast = _RangeCast(checked=False)

#: ``ROOT::RangeDynCast<T *>(r)``: the elements that really are a ``T``, ``None`` for the rest.
RangeDynCast = _RangeCast(checked=True)


class RActionImpl:
    """``ROOT::Detail::RDF::RActionImpl<T>``: the base a custom RDataFrame action is written on.

    A program's helper derives from it - ``class Helper : public RActionImpl<Helper>`` - and
    defines ``Exec``, ``Initialize``, ``Finalize`` and ``GetResultPtr`` itself;
    ``RDataFrame::Book`` then calls them. Written as ``RActionImpl<Helper>`` with the
    helper's own name, as ``KahanSum<float>`` is one class for every spelling.
    """

    def __class_getitem__(cls, helper: Any) -> type[RActionImpl]:
        return cls

    def __init__(self, *arguments: Any, **options: Any) -> None:
        pass


#: ``ROOT::Detail::RDF``'s mergeable values, which :mod:`..rdf.mergeable` has.
MERGEABLE = frozenset({
    "GetMergeableValue", "MergeValues", "RMergeableValue", "RMergeableVariations",
})  # fmt: skip


class _DetailRDF:
    """``ROOT::Detail::RDF::``: the class a program derives its own action from, and the
    mergeable values results are added up as."""

    RActionImpl = RActionImpl

    def __getattr__(self, name: str) -> Any:
        if name in MERGEABLE:
            from ..rdf import mergeable

            return getattr(mergeable, name)
        if name == "RLoopManager":
            from ..rdf.treeutils import RLoopManager

            return RLoopManager
        if name == "RColumnReaderBase":
            from ..rdf.readers import RColumnReaderBase

            return RColumnReaderBase
        raise AttributeError(f"ROOT has Detail.RDF.{name}; xrdroot.pyroot does not yet")


def HasBeenDeleted(obj: Any) -> bool:
    """``ROOT::Detail::HasBeenDeleted(obj)``: whether the object the macro holds is gone.

    ROOT asks whether the destructor has run, by looking at the marker ``~TObject``
    leaves in the memory; here an object is a Python one, so what it asks is
    ``IsDestructed``, which this kit answers ``False`` for every live object. A macro
    that breaks out of its loop when the user closes a window therefore keeps going,
    which is what a program with no window does.
    """
    return obj is None or bool(getattr(obj, "IsDestructed", _not_destructed)())


def _not_destructed() -> bool:
    """An object with no ``IsDestructed`` of its own: nothing here deletes memory in place."""
    return False


#: Reserved ``TObject::EStatusBits`` bit positions checked by :class:`TStatusBitsChecker`.
_TOBJECT_STATUS_BITS: dict[int, str] = {
    0: "kCanDelete",
    3: "kMustCleanup",
    4: "kIsReferenced",
    5: "kHasUUID",
    6: "kCannotPick",
    8: "kNoContextMenu",
    13: "kInvalidObject",
}


#: ``EStatusBits`` of the ROOT classes whose enumerations the interpreter's table does not
#: carry, in ROOT 6.40's own words: ``TStreamerElement.h`` declares these eight, and the verbose
#: dump of ``roottest/root/core``'s ``execStatusBitsCheck.ref`` prints them with the bits its
#: base class already claims.
_STATUS_BITS_BY_CLASS: dict[str, dict[int, str]] = {
    "TStreamerElement": {
        6: "kHasRange",
        9: "kCache",
        10: "kRepeat",
        11: "kRead",
        12: "kWrite",
        13: "kDoNotDelete",
        14: "kWholeObject",
        21: "kWarned",
    },
}

#: ``EStatusBitsDupExceptions``: the constants a class declares to say its bit deliberately
#: repeats a base class's, because the older meaning cannot be changed without breaking a file
#: written by an older release. ROOT's checker prints them - ``TStreamerElement``'s ``kHasRange``
#: and ``kDoNotDelete`` both appear in ``execStatusBitsCheck.ref`` - but never counts them.
_INTENTIONAL_DUP_BITS: dict[str, frozenset[str]] = {
    "TStreamerElement": frozenset({"kHasRange", "kDoNotDelete"}),
}


def _bit_index(value: int) -> int | None:
    """Return bit position ``0..23`` when ``value`` is a single-bit mask, else ``None``."""
    if value <= 0 or (value & (value - 1)) != 0:
        return None
    bit = value.bit_length() - 1
    return bit if bit < 24 else None


def _class_status_bits(cls_name: str) -> dict[int, str]:
    """Return ``bit_position -> enumerator_name`` for ``cls_name::EStatusBits``."""
    if cls_name in _STATUS_BITS_BY_CLASS:
        return dict(_STATUS_BITS_BY_CLASS[cls_name])
    if cls_name == "TObject":
        return dict(_TOBJECT_STATUS_BITS)
    from .troot import find_enum

    found = find_enum(f"{cls_name}::EStatusBits")
    if found is None:
        return {}
    bits: dict[int, str] = {}
    for const in found.GetConstants():
        pos = _bit_index(const.GetValue())
        if pos is not None:
            bits.setdefault(pos, const.GetName())
    return bits


def _class_status_bit_exceptions(cls_name: str) -> frozenset[str]:
    """The enumerators ``cls_name`` declares in ``EStatusBitsDupExceptions``, as names."""
    held = _INTENTIONAL_DUP_BITS.get(cls_name)
    if held is not None:
        return held
    from .troot import find_enum

    found = find_enum(f"{cls_name}::EStatusBitsDupExceptions")
    if found is None:
        return frozenset()
    return frozenset(str(const.GetName()) for const in found.GetConstants())


def _hierarchy_names(tclass: Any) -> list[str]:
    """Return ``tclass`` and its base class names from root-most base to derived class."""
    visited: list[str] = []

    def walk(cls: Any) -> None:
        if cls is None:
            return
        name = str(cls.GetName())
        if name in visited:
            return
        for base in cls.GetListOfBases() or ():
            walk(base.GetClassPointer())
        visited.append(name)

    walk(tclass)
    return visited


def _report_bit_overlaps(target_name: str, duplicates: list[tuple[int, str, str]]) -> None:
    """Emit ROOT's ``TStatusBitsChecker`` header and its one line per duplicated bit.

    ``ROOT::Detail::TStatusBitsChecker::Registry::Check`` words them `In %s class hierarchy,
    there are duplicates bits:` and `   Bit %3d used in %s as %s` - the three leading spaces and
    the width-3 bit number are its own, and ``core/meta/test/testStatusBitsChecker.cxx`` looks
    for the second one's `13 used in`.
    """
    from .messages import message

    message("Error", "TStatusBitsChecker", "In %s class hierarchy, there are duplicates bits:",
            target_name)
    for bit, cls_name, const_name in duplicates:
        message("Error", "TStatusBitsChecker", "   Bit %3d used in %s as %s", bit, cls_name,
                const_name)


def _status_bit_register(tclass: Any) -> dict[int, list[tuple[str, str, bool]]]:
    """Every bit ``tclass``'s hierarchy declares, in ROOT's ``Registry::RegisterBits`` order.

    A class's own enumeration is registered before its bases', so a bit two classes both claim
    is listed derived class first, which is the order ``execStatusBitsCheck.ref`` prints.
    """
    register: dict[int, list[tuple[str, str, bool]]] = {}
    for cls_name in reversed(_hierarchy_names(tclass)):
        exceptional = _class_status_bit_exceptions(cls_name)
        for bit, const_name in _class_status_bits(cls_name).items():
            register.setdefault(bit, []).append((cls_name, const_name, const_name in exceptional))
    return register


def _duplicated_bits(
    register: dict[int, list[tuple[str, str, bool]]],
) -> list[tuple[int, str, str]]:
    """The bits more than one class of the hierarchy claims, deliberate repeats aside."""
    found: list[tuple[int, str, str]] = []
    for bit in sorted(register):
        claimed = [held for held in register[bit] if not held[2]]
        if len(claimed) > 1:
            found.extend((bit, cls_name, const_name) for cls_name, const_name, _ in claimed)
    return found


class TStatusBitsChecker:
    """``ROOT::Detail::TStatusBitsChecker``: detect overlapping ``EStatusBits`` across bases."""

    @staticmethod
    def Check(target: Any, verbosity: bool = False) -> bool:
        """Check ``target`` (a class name or a ``TClass``) for duplicated ``EStatusBits``.

        ``verbosity`` is ROOT's second argument: it also prints every bit the hierarchy declares,
        `Bit %3d declared in %s as %s`, sorted by bit - the fifteen lines
        ``execStatusBitsCheck.ref`` shows for ``TStreamerElement``, a deliberate duplicate among
        them, since ROOT prints what is registered and only complains about what it may not
        repeat.
        """
        from .reflection import TClass

        tclass = target if isinstance(target, TClass) else TClass.GetClass(str(target))
        if tclass is None:
            return True
        register = _status_bit_register(tclass)
        if verbosity:
            for bit in sorted(register):
                for cls_name, const_name, _intentional in register[bit]:
                    print(f"Bit {bit:3d} declared in {cls_name} as {const_name}")
        duplicates = _duplicated_bits(register)
        if not duplicates:
            return True
        _report_bit_overlaps(tclass.GetName(), duplicates)
        return False

    @staticmethod
    def CheckAllClasses(verbosity: bool = False) -> bool:
        """``CheckAllClasses``: every class the dictionary table holds, each with its own register.

        ROOT builds a fresh ``Registry`` per call, so two unrelated classes that both claim a bit
        is not a report - only a hierarchy's own duplicate is - and the answer is whether every
        hierarchy was clean.
        """
        from .reflection import TClass, TClassTable

        result = True
        for name in TClassTable.GetTable():
            found = TClass.GetClass(name, False, True)
            if found is not None and not TStatusBitsChecker.Check(found, verbosity):
                result = False
        return result


class _KeyNodeType:
    """``TKeyMapNode::EType``: what a file's walk found where it was told to look.

    A record, the free room a deleted record left, or a place no record's bytes make sense
    of - which ends the walk, since nothing after it can be found again.
    """

    kError = 0
    kGap = 1
    kKey = 2

    def __repr__(self) -> str:
        return "<enum ROOT::Detail::TKeyMapNode::EType>"


class TKeyMapNode:
    """``ROOT::Detail::TKeyMapNode``: one thing ``TFile::WalkTKeys`` found in a file.

    A file is walked byte by byte rather than by its key list, so the records a list does
    not name are found too - the hidden ``RBlob``s an RNTuple's header, footer and pages
    are kept in - and so is the free room a deleted record left, which is a *gap*: the
    writer states it as a negative length and the walker reports it as a positive one.
    The key fields are ROOT's own, empty for a gap.
    """

    #: ``TKeyMapNode::kError`` and its two siblings: what ``fType`` answers.
    kError = _KeyNodeType.kError
    kGap = _KeyNodeType.kGap
    kKey = _KeyNodeType.kKey

    #: ``TKeyMapNode::EType``, which a macro may spell out - ``TKeyMapNode::EType::kGap``.
    EType = _KeyNodeType()

    def __init__(self, address: int = 0, kind: int = _KeyNodeType.kError,
                 length: int = 0) -> None:  # fmt: skip
        self.fAddr = int(address)
        self.fType = int(kind)
        self.fLen = int(length)
        self.fKeyVersion = 0
        self.fObjLen = 0
        self.fDatime = 0
        self.fKeyLen = 0
        self.fCycle = 0
        self.fSeekKey = 0
        self.fSeekPdir = 0
        self.fClassName = ""
        self.fKeyName = ""
        self.fKeyTitle = ""

    def __repr__(self) -> str:
        return (
            f"<ROOT::Detail::TKeyMapNode {self.fType} at {self.fAddr} of {self.fLen} "
            f"{self.fClassName!r} {self.fKeyName!r}>"
        )


class _DetailVecOps:
    """``ROOT::Detail::VecOps``: what ROOT asks of an ``RVec``'s own storage.

    ``IsSmall`` is whether the elements are still the vector's inline buffer and
    ``IsAdopting`` whether the memory is one it was handed, which is what an ``RVec`` built
    over a pointer and a count holds until it grows.
    """

    @staticmethod
    def IsSmall(v: Any) -> bool:
        """Whether the elements are still the ``RVec``'s inline buffer, as ROOT asks it."""
        return bool(v.isSmall())

    @staticmethod
    def IsAdopting(v: Any) -> bool:
        """Whether the memory is one the ``RVec`` adopted rather than one of its own."""
        return not bool(v.Owns())

    def __repr__(self) -> str:
        return "<namespace ROOT::Detail::VecOps>"


class Detail:
    """``ROOT::Detail::``: the namespace the range casts and RDF's action base are ROOT's under."""

    TKeyMapNode = TKeyMapNode
    TRangeStaticCast = TRangeStaticCast
    VecOps = _DetailVecOps()
    TRangeDynCast = TRangeDynCast
    HasBeenDeleted = staticmethod(HasBeenDeleted)
    TStatusBitsChecker = TStatusBitsChecker
    RDF = _DetailRDF()
