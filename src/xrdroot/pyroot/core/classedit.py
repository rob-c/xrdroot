"""``TClassEdit``: ROOT's opinions about how a C++ type name is spelled.

A dictionary, a rootmap and a branch title all name types, and ROOT's own code
arguments with itself about how: the standard library's long names shortened
(``basic_string<char,char_traits<char>,allocator<char> >`` is ``string``), the
default template arguments left out, two closing brackets written apart, and the
type a ``unique_ptr`` member is read and written by. The parsing is
:mod:`xrdroot.cppstd.typenames`; what is here is ROOT's class and the flags a
macro passes it.
"""

from __future__ import annotations

from typing import Any

from ...cppstd import typenames

__all__ = ["TClassEdit"]


class _NoName:
    """``GetNormalizedName(name)``'s one-argument form: the name, and nowhere to put it."""


#: The default of :meth:`TClassEdit.GetNormalizedName`'s second argument.
NO_NAME = _NoName()


def _written_into(target: Any, text: str) -> None:
    """``text`` into the ``std::string &`` ROOT writes a name through - a ``TString``'s
    ``assign``, or a translated local's cell, whose ``value`` is the string it holds."""
    if hasattr(target, "assign"):
        target.assign(text)
    elif hasattr(target, "value"):
        target.value = text


class TClassEdit:
    """``TClassEdit``: the class whose functions answer how a name is spelled.

    ``ShortType(name, mode)`` takes a mode of the ``EModType`` bits below, which
    a macro writes as ``TClassEdit::kDropAllDefault`` and reaches here as an
    attribute of the class.
    """

    #: ``EModType``: what ``ShortType`` leaves out. Only the ones a macro passes are here
    #: by name; the others' bits are honoured where they matter.
    kDropStlDefault = 0x1
    kDropDefaultTemplate = 0x4
    kKeepOuterConst = 0x8
    kDropStd = typenames.DROP_STD
    kDropTrailSpace = 0x20
    kDropRootTypedef = 0x40
    kInternalNamespace = 0x80
    kDropAllDefault = 0x100

    #: ``TClassEdit::EModType``'s names for the kinds of STL container, which a macro
    #: compares ``IsSTLcontainers``' answer with.
    kNotSTL, kVector, kList, kDeque, kMap, kMultiMap, kSet, kMultiSet = range(1, 9)
    kEnd = kMultiSet + 1

    @staticmethod
    def ShortType(name: Any, mode: Any = 0) -> str:
        """``ShortType(name, mode)``: the name with the standard library's long spellings
        shortened and its default arguments dropped."""
        return typenames.short_type(str(name), int(mode or 0))

    @staticmethod
    def GetNameForIO(name: Any) -> str:
        """``GetNameForIO(name)``: the name a member of this type is read and written by -
        a ``unique_ptr<T>`` inside standard containers reads as a ``T*``."""
        return typenames.name_for_io(str(name))

    @staticmethod
    def GetNormalizedName(target: Any = None, written: Any = NO_NAME) -> str:
        """``GetNormalizedName(target, name)``: the name ROOT registers a class under, into
        ``target`` - and handed back, so a caller with one name and no local can use it.
        ``GetNormalizedName(name)`` asks for the name alone.

        This is the function behind ``TClass::GetClass``: a name in any spelling comes back
        normalised, and a type's own ``const`` in front of it - ``int const`` is ``const int``,
        ``vector<int> const`` is ``const vector<int>`` - while a constant *pointer*
        (``int* const``) keeps its ``const`` against the star, written ``int*const``.
        ``ShortType`` leaves the order alone; the whole rule is in
        :func:`~xrdroot.cppstd.typenames.normalize_name`, measured on the 6.40 oracle.
        """
        alone = isinstance(written, _NoName)
        normal = typenames.normalize_name(target if alone else written)
        if not alone:
            _written_into(target, normal)
        return normal

    @staticmethod
    def CleanType(name: Any, *rest: Any) -> str:
        """``CleanType(name)``: the name without ROOT's own typedefs or a trailing space -
        which, for the names a macro writes, is the name as written."""
        return str(name).strip()

    @staticmethod
    def GetStdArrayProperties(
        typeName: Any, typeNameBuf: Any, maxIndices: Any, ndim: Any
    ) -> bool:
        """``GetStdArrayProperties(name, buf, maxIndices, ndim)``: what an ``std::array``
        spelling holds - the type of its values into ``buf``, how many dimensions into
        ``ndim``, and each one's size into ``maxIndices``, outermost first - or ``False``
        for a name that is not an ``array<...>``.

        An array nested in another holds an array of its own, so the walk takes each
        front argument's spelling in turn until it is no array's - and the last
        front's own ``GetName``, not its full spelling, is what sits in the buffer
        while the walk goes on. Five nestings is where ROOT's own ``for`` stops: the
        sixth front's name is left in the buffer and the count one past the cap, a
        spelling the oracle answers ``array``/``6`` for - and the type named is
        the innermost one's with its own arguments kept - ``array<array<A<array<int,6>>,4>,3>``
        is two dimensions of three and four holding ``A<array<int,6> >``.
        """
        whole = str(typeName)
        if not whole.startswith("array<"):
            return False
        node = typenames.parse(whole)
        for dims in range(1, 6):
            _index_into(maxIndices, dims - 1, _count_of(node.arguments[-1].name))
            front = typenames.render(node.arguments[0])
            if not front.startswith("array<"):
                _written_into(typeNameBuf, front)
                _count_into(ndim, dims)
                return True
            _written_into(typeNameBuf, front.partition("<")[0])
            node = typenames.parse(front)
        _count_into(ndim, 6)  # the loop's own increment, one past the cap
        return True


def _count_of(text: str) -> int:
    """What C's ``atoi`` reads of a name: the whole number it starts with, else nothing."""
    spelled = text.strip()
    at = 1 if spelled[:1] in ("-", "+") and len(spelled) > 1 and spelled[1].isdigit() else 0
    while at < len(spelled) and spelled[at].isdigit():
        at += 1
    return int(spelled[:at] or 0)


def _index_into(maxIndices: Any, at: int, size: int) -> None:
    """One maximum index into the array ROOT writes them through - the local a macro
    passes by reference, or the cell a translated local is."""
    held = getattr(maxIndices, "value", maxIndices)
    held[at] = size


def _count_into(ndim: Any, dims: int) -> None:
    """The count into the ``int &`` ROOT writes it through: a translated local's cell."""
    if hasattr(ndim, "value"):
        ndim.value = dims
