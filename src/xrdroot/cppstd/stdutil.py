"""The standard's small utility classes: allocators, ``bind``, ``char_traits`` and the tags.

These are the names a program *declares against* - an ``allocator`` a container is made with,
``char_traits`` a string type is described by, ``binary_function`` a functor derives from - and
the few of their members that a translation actually calls. They are plain Python classes whose
behaviour is the standard's: an allocator hands out a block of values, ``bind`` fixes some
arguments of a callable and leaves the placeholders to the call.
"""

from __future__ import annotations

from typing import Any

__all__ = [
    "allocator",
    "initializer_list",
    "binary_function",
    "unary_function",
    "char_traits",
    "placeholders",
    "placeholder",
    "bind",
    "ios_base",
    "cin",
    "ends",
]


#: What an allocated block of a type holds before anything is constructed in it: the value C++
#: leaves - zeros for numbers, empty text for a string.
EMPTY: dict[str, Any] = {
    "bool": False,
    "char": "",
    "double": 0.0,
    "float": 0.0,
    "int": 0,
    "long": 0,
    "short": 0,
    "string": "",
    "unsigned": 0,
}


def _empty(name: Any) -> Any:
    """The value an element of ``name`` starts as."""
    spelled = str(name).split("::")[-1].strip("<> ")
    return EMPTY.get(spelled, 0 if spelled.isdigit() else None)


class allocator:
    """``std::allocator<T>``: the block a container asks for, and the one it gives back.

    A block is a list of ``n`` empty values here - memory Python can index, which is what a
    translated ``p[i]`` reads - and ``deallocate`` is the nothing Python needs to free it.
    """

    #: The type of the elements, which the template instance's class is given.
    element: Any = None

    def __repr__(self) -> str:
        return f"allocator({self.element!r})"

    def allocate(self, count: Any, hint: Any = None) -> list[Any]:
        """``allocate(n)``: ``n`` elements, unconstructed - empty values here."""
        return [_empty(self.element) for _ in range(int(count))]

    def deallocate(self, block: Any, count: Any = None) -> None:
        """``deallocate(p, n)``: nothing to free, as Python owns the list."""
        return None

    def construct(self, slot: Any, *arguments: Any) -> Any:
        """``construct(p, args)``: the value built in the slot the allocator handed out."""
        value = arguments[0] if len(arguments) == 1 else (
            self.element(*arguments) if callable(self.element) else arguments)  # fmt: skip
        if isinstance(slot, list) and slot:
            slot[0] = value
        return value

    def destroy(self, slot: Any) -> None:
        """``destroy(p)``: nothing to destroy, as Python releases the value itself."""
        return None

    def address(self, value: Any) -> Any:
        """``address(x)``: what ``&x`` is here, which is the value itself."""
        return value

    def max_size(self) -> int:
        """``max_size()``: the largest block this allocator would answer."""
        return 2**63 - 1


class initializer_list(list[Any]):
    """``std::initializer_list<T>``: a braced list, read as the list it is."""

    #: The type of the elements, which the template instance's class is given.
    element: Any = None

    def size(self) -> int:
        return len(self)

    def begin(self) -> Any:
        from .containers import _VectorIterator

        return _VectorIterator(self, 0)

    def end(self) -> Any:
        from .containers import _VectorIterator

        return _VectorIterator(self, len(self))


class binary_function:
    """``std::binary_function<A, B, R>``: the deprecated tag a functor derives from."""


class unary_function:
    """``std::unary_function<A, R>``: the deprecated tag a functor derives from."""


class char_traits:
    """``std::char_traits<char>``: what a string type asks of its characters.

    The members are ``str``'s own: a length, a comparison, a search, and the copies a string
    makes of its characters.
    """

    char_type = str
    int_type = int

    @staticmethod
    def length(text: Any) -> int:
        return len(str(text))

    @staticmethod
    def compare(one: Any, other: Any, count: Any = None) -> int:
        """``compare(s1, s2, n)``: C's ``strncmp`` of the two, the first ``n`` characters."""
        if count is None:
            from .strings import strcmp

            return strcmp(one, other)
        from .strings import strncmp

        return strncmp(one, other, count)

    @staticmethod
    def find(text: Any, count: Any, char: Any) -> Any:
        """``find(s, n, c)``: a pointer at the first ``c`` in the first ``n`` characters."""
        head = str(text)[: int(count)]
        at = head.find(chr(char) if isinstance(char, int) else str(char))
        return None if at < 0 else str(text)[at:]

    @staticmethod
    def eq(one: Any, other: Any) -> bool:
        return bool(one == other)

    @staticmethod
    def lt(one: Any, other: Any) -> bool:
        return bool(one < other)

    @staticmethod
    def copy(destination: Any, source: Any, count: Any) -> Any:
        """``copy(dst, src, n)``: ``n`` characters of ``src`` written where ``dst`` is."""
        for at, letter in enumerate(str(source)[: int(count)]):
            destination[at] = letter
        return destination

    @staticmethod
    def assign(destination: Any, count: Any, char: Any) -> Any:
        letter = chr(char) if isinstance(char, int) else str(char)
        for at in range(int(count)):
            destination[at] = letter
        return destination

    @staticmethod
    def to_char_type(value: Any) -> str:
        return chr(int(value))

    @staticmethod
    def to_int_type(value: Any) -> int:
        return ord(value) if isinstance(value, str) else int(value)

    @staticmethod
    def eof() -> int:
        return -1

    @staticmethod
    def not_eof(value: Any) -> Any:
        return 0 if int(value) == -1 else value


class placeholder:
    """``std::placeholders::_1``: where the call's first argument goes, in ``bind``."""

    __slots__ = ("index",)

    def __init__(self, index: int) -> None:
        self.index = index

    def __repr__(self) -> str:
        return f"_{self.index}"


class _Placeholders:
    """``std::placeholders``: ``_1`` to ``_9``, as the standard's namespace holds them."""

    _1 = placeholder(1)
    _2 = placeholder(2)
    _3 = placeholder(3)
    _4 = placeholder(4)
    _5 = placeholder(5)
    _6 = placeholder(6)
    _7 = placeholder(7)
    _8 = placeholder(8)
    _9 = placeholder(9)


placeholders = _Placeholders()


def bind(function: Any, *fixed: Any) -> Any:
    """``std::bind(f, args...)``: ``f`` called with the fixed arguments and the call's own.

    A ``std::placeholders::_N`` among the fixed arguments takes the call's ``N``-th one; every
    other argument is passed as it was bound, as C++ passes a bound argument.
    """

    def called(*arguments: Any) -> Any:
        given = [arguments[one.index - 1] if isinstance(one, placeholder) else one for one in fixed]
        return function(*given)

    return called


class ios_base:
    """``std::ios_base``: the seek and open directions, and the state bits a stream keeps.

    The constants are the standard's values, so a program comparing against ``std::ios::beg``
    or ``std::ios_base::out`` compares the same numbers.
    """

    #: ``seekdir``.
    beg, cur, end = 0, 1, 2
    #: ``openmode``.
    app, ate, binary, in_, out, trunc = 1, 2, 4, 8, 16, 32
    #: ``iostate``.
    goodbit, badbit, eofbit, failbit = 0, 1, 2, 4


def _standard_input() -> Any:
    """``std::cin``: the standard input, which a batch run reads as empty.

    A translated program runs with no terminal to type into, so the stream is over no text and
    every extraction fails at once - which is what a batch ROOT run sees too.
    """
    from .istreams import istream

    return istream("")


#: ``std::cin``: the standard input.
cin: Any = _standard_input()
#: ``std::ends``: the null a stream writes at the end of a C string.
ends = "\0"
