"""C++ operators as Python, with C's semantics written out where Python's differ.

The operators Python shares with C are written as they are, bracketed by
Python's precedence rather than C's. The ones that differ get the runtime's
help, chosen by the types :mod:`xrdroot.pycxx.infer` found: ``/`` of two
integers is ``idiv``, ``%`` is ``imod``, ``&&`` is ``and`` - wrapped in
``bool`` where its value, not its truth, is used - a pointer compared with
``0`` is compared with ``None``, ``p++`` inside an expression is a walrus.

Arithmetic C does in ``float`` - ``+``, ``-``, ``*`` and ``/`` of floats, or
of a float and an integer - is rounded to single precision after every
operation, as compiled C++ rounds it: ``pz = px*px + py*py`` of three
``float`` is ``f32(f32(px * px) + f32(py * py))``, not the sum in double
rounded once, which differs in the last bit a fifth of the time - and sums
of such values squared by more.
Python's double arithmetic on two single-precision values rounds exactly as
single precision would, so rounding each result is all it takes.
"""

from __future__ import annotations

import keyword
from collections.abc import Callable
from typing import Any, ClassVar

from .base import Out, P
from .ctype import STRINGS, CType
from .dialect import active
from .emit_names import NameEmitter
from .errors import Refusal
from .freeops import UNARY as FREE_UNARY
from .infer import arithmetic_result, is_elementwise
from .nodes import (
    Assign,
    Binary,
    Call,
    Cast,
    Comma,
    Delete,
    Expr,
    Index,
    InitList,
    Lambda,
    Literal,
    Member,
    Name,
    New,
    SizeOf,
    Ternary,
    This,
    Throw,
    TypeId,
    Unary,
)
from .operators import DUNDERS, python_operator
from .program import by_reference
from .sizes import layout
from .typeids import polymorphic, qualified_names, spelled

__all__ = [
    "ExprEmitter",
    "COMPARISONS",
    "CONTAINERS",
    "SEQUENCE_CONTAINERS",
    "is_container",
    "zero",
]

#: The containers whose braced list holds one element per brace, each of them the element
#: type's own construction. A ``map``'s brace is a ``pair``, which the runtime makes itself.
SEQUENCE_CONTAINERS = frozenset({"vector", "deque", "list", "forward_list", "array"})

#: The containers whose braces are their ``pair``s - ``{key, value}`` - rather than elements.
PAIR_CONTAINERS = frozenset({"map", "multimap"})

#: The standard containers, which are built from a Python list of what a braced list holds - the
#: associative ones of the hashed and multi- families included, since C++ picks the
#: ``initializer_list`` constructor for a braced list whatever the container's ordering is.
CONTAINERS = (
    "vector",
    "list",
    "deque",
    "set",
    "array",
    "map",
    "unordered_map",
    "multiset",
    "multimap",
    "unordered_set",
    "unordered_multiset",
    "unordered_multimap",
    "forward_list",
)

#: C's comparison operators, which are Python's.
COMPARISONS = frozenset({"==", "!=", "<", ">", "<=", ">="})

#: The runtime helper for ``/`` and ``%`` by what the operands are known to be.
DIVISIONS = {
    ("/", "integral"): "idiv",
    ("/", "unknown"): "div",
    ("%", "integral"): "imod",
    ("%", "floating"): "fmod",
    ("%", "unknown"): "mod",
}

#: The operators whose result in ``float`` is rounded to a float.
SINGLE = frozenset({"+", "-", "*", "/"})

#: The width C++ arithmetic wraps at, by the type the usual conversions give it. An
#: ``int`` is 32 bits: ``2000000000 + 2000000000`` is ``-294967296``, not four thousand
#: million, and an ``unsigned`` that goes below zero comes back round to its top.
ARITHMETIC_WRAPS = {
    "int": "i32",
    "unsigned int": "u32",
    "long": "i64",
    "unsigned long": "u64",
    "long long": "i64",
    "unsigned long long": "u64",
    "short": "i16",
    "unsigned short": "u16",
    "char": "i8",
    "signed char": "i8",
    "unsigned char": "u8",
}

#: The width each wrapping runtime helper keeps.
WRAP_BITS = {"i8": 8, "u8": 8, "i16": 16, "u16": 16, "i32": 32, "u32": 32, "i64": 64, "u64": 64}


def wrap_value(value: int, helper: str) -> int:
    """``value`` as the helper of that name holds it: at its width, two's complement."""
    width = WRAP_BITS[helper]
    value &= (1 << width) - 1
    if helper.startswith("i") and value >> (width - 1):
        value -= 1 << width
    return value


#: The operators of a pair of constants that are folded here: exactly the four an integer
#: can overflow on, so ``1 | 2`` keeps Python's ``|`` (which is C's) rather than a fold.
FOLDED_OPERATIONS: dict[str, Callable[[int, int], int]] = {
    "+": lambda a, b: a + b,
    "-": lambda a, b: a - b,
    "*": lambda a, b: a * b,
    "<<": lambda a, b: a << b,
}

#: The operators a fixed-width integer can overflow on; ``&``, ``|`` and ``^`` cannot,
#: and Python's ``>>`` is already C's arithmetic shift of a signed value.
OVERFLOWING = frozenset({"+", "-", "*", "<<"})

#: The operators whose Python is C's own, and their Python precedence.
PLAIN = {
    "+": P.ADD,
    "-": P.ADD,
    "*": P.MUL,
    "&": P.BITAND,
    "|": P.BITOR,
    "^": P.XOR,
    "<<": P.SHIFT,
    ">>": P.SHIFT,
}


def is_container(ctype: CType) -> bool:
    """Is ``ctype`` a container, which a braced list fills element by element - C++ picks its
    ``initializer_list`` constructor over any other for ``T{a, b}``?"""
    last = ctype.name.split("::")[-1]
    return last in CONTAINERS or last in active().containers


#: The integers a pointer fits in, which a program casts one to: ``Long_t``, ``size_t``.
POINTER_WIDE = frozenset({"long", "unsigned long", "long long", "unsigned long long"})


def _addressing(ctype: CType | None) -> bool:
    """Is a value of this type a pointer, or an array that decays to one?"""
    return ctype is not None and (ctype.is_pointer or ctype.is_array)


def _c_string(ctype: CType) -> bool:
    """Is ``ctype`` a pointer to characters - a C string, which is a Python ``str`` here?"""
    chars = ctype.name in ("char", "signed char", "unsigned char")
    return chars and ctype.pointer == 1 and not ctype.dims


def _characters(ctype: CType) -> bool:
    """Does indexing an object of ``ctype`` give a ``char``: a string, or a string class of
    the dialect's - ``TString``?"""
    if ctype.dims:
        return False
    plain = not ctype.pointer and ctype.name in active().string_classes
    return ctype.is_string or plain


def _is_null(node: Expr) -> bool:
    return isinstance(node, Literal) and (
        node.kind == "null" or (node.kind == "int" and node.value == 0)
    )


def _nonzero_literal(node: Expr) -> bool:
    """Is this a literal the compiler writes as a number other than zero?

    ``x / 2`` is Python's own division; ``x / 0.0`` is C's infinity, which Python raises
    ``ZeroDivisionError`` for, so the flat one is only taken where the divisor is not zero.
    """
    if not isinstance(node, Literal) or node.kind not in ("int", "char", "float"):
        return False
    return bool(node.value)


def _an_address(source: CType | None) -> bool:
    """Is this type one ``(char *)`` may step by bytes: an object's own pointer, or a ``void *``,
    which is the same address - ``TTree::GetBranchAddress``-style code hands one to a filler that
    steps it by a member's offset. A ``char *`` of its own is already read as a string."""
    if source is None or source.is_string:
        return False
    return source.is_object_pointer or (source.pointer > 0 and source.is_void)


class ExprEmitter(NameEmitter):
    """The emitter's layer for expressions."""

    def call(self, node: Call) -> Out:
        raise NotImplementedError

    def lambda_(self, node: Lambda) -> Out:
        raise NotImplementedError

    def constructor_arguments(self, ctype: CType, args: list[Expr]) -> str:
        raise NotImplementedError

    def expr(self, node: Any) -> Out:
        return self._EMIT[type(node)](self, node)

    # -- truth ---------------------------------------------------------------

    def cond(self, node: Expr) -> Out:
        """``node`` where C++ tests its truth: pointers against ``None``, ``&&`` as ``and``."""
        if isinstance(node, Binary) and node.op in ("&&", "||"):
            op, level = ("and", P.AND) if node.op == "&&" else ("or", P.OR)
            left = self._truth_at(node.left, level)
            right = self._truth_at(node.right, level + 1)
            return f"{left} {op} {right}", level
        if isinstance(node, Unary) and node.op == "!":
            return self._negation(node)
        if self._null_tested(node) and not isinstance(node, (Binary, Literal)):
            return f"{self.at(node, P.COMPARE + 1)} is not None", P.COMPARE
        return self.expr(node)

    def _null_tested(self, node: Expr) -> bool:
        """Is ``node``'s truth whether it is null: a pointer to an object - or to numbers, an
        array Python cannot take the truth of?"""
        if self.is_pointer(node):
            return True
        found = self.typeof(node)
        numbers = found is not None and found.pointer == 1 and found.arithmetic
        return numbers and found is not None and not found.dims and found.name != "char"

    def _truth_at(self, node: Expr, level: int) -> str:
        text, own = self.cond(node)
        return text if own >= level else f"({text})"

    def _negation(self, node: Unary) -> Out:
        """``!x``: the macro's own ``operator!`` where ``x`` is an object it takes, else C's."""
        if self._free_call(node) is not None:
            return self.expr(node)
        return self._negated(node.operand)

    def _negated(self, node: Expr) -> Out:
        if self._null_tested(node):
            return f"{self.at(node, P.COMPARE + 1)} is None", P.COMPARE
        return f"not {self._truth_at(node, P.NOT)}", P.NOT

    def condition(self, node: Expr) -> str:
        return self.cond(node)[0]

    # -- binary ----------------------------------------------------------------

    def _free_call(self, node: Binary | Unary) -> Out | None:
        """``a == b`` calling the macro's ``operator==`` defined outside a class, where the
        operands' types are ones it takes; ``None`` where the operator is C++'s own."""
        if "operator" + node.op not in self.free_ops:
            return None
        operands = [node.left, node.right] if isinstance(node, Binary) else [node.operand]
        chosen = self.free_operator(node.op, [self.typeof(operand) for operand in operands])
        if chosen is None:
            return None
        params = chosen.func.params
        written = tuple(index for index, param in enumerate(params) if by_reference(param.ctype))
        return f"{chosen.py}({self.argument_list(operands, written)})", P.POSTFIX

    def argument_list(self, args: list[Expr], at: tuple[int, ...]) -> str:
        raise NotImplementedError

    def _binary(self, node: Binary) -> Out:
        called = self._free_call(node)
        if called is not None:
            return called
        if node.op in SINGLE and self.single(node):
            return f"f32({self._operation(node)[0]})", P.POSTFIX
        return self._operation(node)

    def single(self, node: Expr) -> bool:
        """Is ``node`` an operation C does in ``float``, whose result the Python rounds?"""
        if not isinstance(node, Binary) or node.op not in SINGLE:
            return False
        found = self.typeof(node)
        return found is not None and found.floating and found.name == "float"

    def _operation(self, node: Binary) -> Out:
        op = node.op
        if op in ("&&", "||"):
            return self._logical(node)
        if op in COMPARISONS:
            return self._compare(node)
        if op in ("/", "%"):
            return self._divide(node)
        special = self._arithmetic_special(node)
        if special is not None:
            return special
        if op in PLAIN:
            return self._plain_operation(node, op)
        raise self.refuse(f"the operator {op}", node)

    def _plain_operation(self, node: Binary, op: str) -> Out:
        """``a + b`` and its kin: C's own operator, wrapped where C's width would wrap.

        C++ computes in the type the usual conversions give, so ``int`` arithmetic is
        32-bit arithmetic - which Python's unbounded integers are not - and the wrap is
        the runtime's ``i32``/``u32``/``i64``/``u64`` of the result.
        """
        level = PLAIN[op]
        wrap = self._wrap_of(node) if op in OVERFLOWING else None
        folded = self._folded(node, op, wrap)
        if folded is not None:
            return folded, P.ATOM
        left, right = self._numeric(node.left, level), self._numeric(node.right, level + 1)
        text = f"{left} {op} {right}"
        if wrap is None:
            return text, level
        return f"{wrap}({text})", P.POSTFIX

    def _folded(self, node: Binary, op: str, wrap: str | None) -> str | None:
        """A sum of constants is one number, in C++'s width - ``2000000000 + 2000000000``
        is ``-294967296`` - so it stays a constant rather than becoming a runtime call."""
        sides = (self._constant_int(node.left), self._constant_int(node.right))
        if sides[0] is None or sides[1] is None:
            return None
        left, right = int(sides[0]), int(sides[1])
        value = FOLDED_OPERATIONS[op](left, right) if op in FOLDED_OPERATIONS else None
        if value is None:
            return None
        return str(wrap_value(value, wrap) if wrap is not None else value)

    def _constant_int(self, node: Expr) -> int | None:
        """``node`` as the whole number it is: ``sizeof`` folds to one, and so does a type's
        limit - which is a constant the program writes as a number."""
        known = self.constant_value(node)
        if isinstance(known, int) and not isinstance(known, bool):
            return known
        text = self.value(node)
        digits = text[1:] if text.startswith("-") else text
        return int(text) if digits.isdigit() else None

    def _wrap_of(self, node: Binary) -> str | None:
        """The runtime conversion that keeps ``node``'s arithmetic in C++'s width, if any."""
        found = arithmetic_result(self.typeof(node.left), self.typeof(node.right))
        return None if found is None else ARITHMETIC_WRAPS.get(found.name)

    def _logical(self, node: Binary) -> Out:
        """``&&`` and ``||``: of each element, ``&`` and ``|``, for an element-wise vector; else
        Python's."""
        if not is_elementwise(self.typeof(node)):
            return f"bool({self.condition(node)})", P.POSTFIX
        level = P.BITAND if node.op == "&&" else P.BITOR
        bitwise = "&" if node.op == "&&" else "|"
        return f"{self.at(node.left, level)} {bitwise} {self.at(node.right, level + 1)}", level

    def _arithmetic_special(self, node: Binary) -> Out | None:
        """``+``, ``-``, ``<<`` whose Python is not Python's own: on pointers, strings, streams."""
        if node.op in ("+", "-"):
            moved = self._pointer_operation(node)
            if moved is not None:
                return moved
        if self._concatenation(node):
            right = f"cstr({self.value(node.right)})"
            return f"{self.at(node.left, P.ADD)} + {right}", P.ADD
        if self._decimal(node):
            return f"{self.at(node.left, P.ADD)} + str({self.value(node.right)})", P.ADD
        if node.op in ("<<", ">>") and self._streams(node):
            return self._shift(node)
        return None

    def _numeric(self, node: Expr, level: int) -> str:
        """``node`` as a number, reading a ``char`` PyROOT handed out as text as its number."""
        if self.text_char(node):
            return f"char_code({self.value(node)})"
        return self.at(node, level)

    def text_char(self, node: Expr) -> bool:
        """Is this ``char`` value a one-character string rather than its number?

        A ``std::string``'s element, a ``char`` variable and a literal are numbers here, and
        so are the members the string class gives back; only a ``vector<char>``'s element -
        which PyROOT hands out as text - is the character itself, and C's arithmetic on it
        is on its number.
        """
        found = self.typeof(node)
        if found is None or not found.is_char or isinstance(node, Literal):
            return False
        if not isinstance(node, Index):
            return False
        owner = self.typeof(node.obj)
        if owner is None or owner.is_string or not owner.args:
            return False
        element = owner.args[0]
        return isinstance(element, CType) and element.is_char

    def _compare(self, node: Binary) -> Out:
        left, right = node.left, node.right
        if node.op in ("==", "!=") and self._null_test(left, right):
            subject = right if _is_null(left) else left
            test = "is" if node.op == "==" else "is not"
            return f"{self.at(subject, P.COMPARE + 1)} {test} None", P.COMPARE
        level = P.COMPARE + 1
        return f"{self._numeric(left, level)} {node.op} {self._numeric(right, level)}", P.COMPARE

    def _null_test(self, left: Expr, right: Expr) -> bool:
        if isinstance(left, Literal) and left.kind == "null":
            return True
        if isinstance(right, Literal) and right.kind == "null":
            return True
        return (_is_null(right) and self.is_pointer(left)) or (
            _is_null(left) and self.is_pointer(right)
        )

    def _divide(self, node: Binary) -> Out:
        """``/`` and ``%``: C's integer ones where both sides are integers, Python's otherwise."""
        kind = self._division_kind(node)
        if node.op == "/" and kind == "floating" and _nonzero_literal(node.right):
            return f"{self.at(node.left, P.MUL)} / {self.at(node.right, P.MUL + 1)}", P.MUL
        if node.op == "/" and kind == "floating":  # by a value that may be zero: C's infinity
            return f"fdiv({self.value(node.left)}, {self.value(node.right)})", P.POSTFIX
        helper = DIVISIONS[node.op, kind]
        return f"{helper}({self.value(node.left)}, {self.value(node.right)})", P.POSTFIX

    def _division_kind(self, node: Binary) -> str:
        """``integral`` if both operands are, ``floating`` if either is, else ``unknown``."""
        left, right = self.typeof(node.left), self.typeof(node.right)
        if left is not None and right is not None and left.integral and right.integral:
            return "integral"
        if any(side is not None and side.floating for side in (left, right)):
            return "floating"
        return "unknown"

    def _pointer_operation(self, node: Binary) -> Out | None:
        """``q - p`` of two pointers, ``p + n`` and ``p - n`` of one: or ``None``."""
        if node.op == "-" and self._pointer_difference(node):
            return f"pointer_diff({self.value(node.left)}, {self.value(node.right)})", P.POSTFIX
        if self._pointer_arithmetic(node):
            return self._offset(node)
        return None

    def _pointer_difference(self, node: Binary) -> bool:
        """``q - p`` of two pointers into an array: how many elements apart they are. Of two
        pointers to objects it is refused; Python's ``-`` would do something else."""
        left, right = self.typeof(node.left), self.typeof(node.right)
        if not (_addressing(left) and _addressing(right)):
            return False
        assert left is not None
        if left.is_object_pointer and not left.is_string:
            raise self.refuse(f"the distance between two {_spelled(left)} pointers", node)
        return True

    def _pointer_arithmetic(self, node: Binary) -> bool:
        left = self.typeof(node.left)
        if left is None or not (left.is_pointer or left.is_array):
            return False
        if left.is_string:
            right = self.typeof(node.right)
            return right is not None and right.integral
        return not left.is_object_pointer or left.is_array

    def _concatenation(self, node: Binary) -> bool:
        """``"text" + s``: a C string joined to a string, which C++ does through ``s``'s class."""
        left, right = self.typeof(node.left), self.typeof(node.right)
        if node.op != "+" or left is None or not left.is_string or left.name == "std::string":
            return False
        return right is None or not right.is_string

    def _decimal(self, node: Binary) -> bool:
        """``std::string("a[") + n``: no ``std::string`` operator takes an ``int``, but a
        library's string class a ``std::string`` converts to may, writing ``n`` in decimal."""
        left, right = self.typeof(node.left), self.typeof(node.right)
        if node.op != "+" or left is None or left.name != "std::string" or left.pointer:
            return False
        return right is not None and right.integral and not right.is_char and not right.is_bool

    def _offset(self, node: Binary) -> Out:
        left = self.typeof(node.left)
        assert left is not None
        moved = self._object_bytes(node)
        if moved is not None:
            return moved, P.POSTFIX
        if left.is_string and node.op == "+" and not left.dims:
            # ``slash + 1``: the C string from there on, which is what reading it gives.
            return f"{self.at(node.left, P.POSTFIX)}[{self.value(node.right)}:]", P.POSTFIX
        if node.op == "-" or left.is_string or not left.element().scalar:
            raise self.refuse(f"pointer arithmetic on a {_spelled(left)}", node)
        return f"{self.at(node.left, P.POSTFIX)}[{self.value(node.right)}:]", P.POSTFIX

    def _object_bytes(self, node: Binary) -> str | None:
        """``(char*)obj - offset``: an object's address moved by bytes - to a base class's
        part, as ``GetBaseClassOffset`` gives it. Moved by none it is the object; by more,
        refused as it runs, as no other object is there (``byte_offset``)."""
        cast = node.left
        if not (isinstance(cast, Cast) and cast.ctype.is_string and cast.ctype.pointer):
            return None
        source = self.typeof(cast.operand)
        if not _an_address(source):
            return None
        sign = "-" if node.op == "-" else ""
        return f"byte_offset({self.value(cast.operand)}, {sign}({self.value(node.right)}))"

    def _streams(self, node: Binary) -> bool:
        root = node.left
        while isinstance(root, Binary) and root.op == node.op:
            root = root.left
        found = self.typeof(root)
        if isinstance(root, Name) and root.parts[0] == "std" and root.last in ("cout", "cerr"):
            return True
        return found is not None and "stream" in found.name

    def _shift(self, node: Binary) -> Out:
        if node.op == ">>":
            return self.extraction(node)
        right = self.at(node.right, P.SHIFT + 1)
        found = self.typeof(node.right)
        writer = self.stream_writers.get(_written_as(found))
        if writer is not None:
            return f"{writer}({self.value(node.left)}, {self.value(node.right)})", P.POSTFIX
        if found is not None and found.is_char:
            right = f"char_text({self.value(node.right)})"
        elif found is not None and found.is_string and found.dims:
            # A row of a ``char[N][M]`` is the buffer of a C string, not text itself.
            right = f"cstr({self.value(node.right)})"
        return f"{self.at(node.left, P.SHIFT)} << {right}", P.SHIFT

    # -- unary ---------------------------------------------------------------

    def _unary(self, node: Unary) -> Out:
        op = node.op
        called = self._free_call(node) if op in FREE_UNARY else None
        if called is not None:
            return called
        if op in ("++", "--"):
            return self.increment(node)
        if op == "!":
            return self._negation(node)
        if op == "*":
            return self.dereference(node.operand)
        if op == "&":
            return self.address(node.operand)
        return f"{op}{self.at(node.operand, P.UNARY)}", P.UNARY

    def dereference(self, operand: Expr) -> Out:
        """``*p``: the object itself for a pointer to one, element 0 for a pointer to numbers."""
        if isinstance(operand, This):
            return "self", P.ATOM
        extreme = self.extreme_element(operand)
        if extreme is not None:
            return extreme, P.POSTFIX
        found = self.typeof(operand)
        if found is None:
            return f"deref({self.value(operand)})", P.POSTFIX
        own = self.own_operator(operand, "operator*", 0)
        if own is not None:
            return own, P.POSTFIX
        held = self._read_through(operand, found)
        if held is not None:
            return held, P.POSTFIX
        return self._pointee(operand, found)

    def _pointee(self, operand: Expr, found: CType) -> Out:
        """``*p`` of a plain pointer: the object it points at, the first character of a C
        string - 0 at its end - or the first of the numbers it points at."""
        if "iterator" in found.name:
            # An iterator of the kit's is the element it is at, which ``deref`` reads through.
            return f"deref({self.value(operand)})", P.POSTFIX
        if found.is_object_pointer or (found.is_class and not found.pointer):
            return self.expr(operand)
        if _c_string(found):
            return f"char_at({self.value(operand)}, 0)", P.POSTFIX
        return f"{self.at(operand, P.POSTFIX)}[0]", P.POSTFIX

    def extreme_element(self, operand: Expr) -> str | None:
        """``*std::max_element(first, last)``: the largest element - the first of the largest,
        as Python's ``max`` gives it - or the least, of ``min_element``."""
        raise NotImplementedError

    def _read_through(self, operand: Expr, found: CType) -> str | None:
        """``*p`` of what holds a value rather than being it: a ``shared_ptr<int>`` - a number,
        or something holding one - a ``std::string*``, which may be the cell ``&s`` of a
        string is - or a library class that ``__deref__`` reads through."""
        if _holds_value(found) or (found.pointer == 1 and found.name in STRINGS):
            return f"deref({self.value(operand)})"
        if self.reader_element(found, "value") is not None:
            return f"{self.at(operand, P.POSTFIX)}.__deref__()"
        return None

    def address(self, operand: Expr) -> Out:
        """``&x``: the cell ``x`` lives in, a view of an array from an element, or the object."""
        if isinstance(operand, Name):
            return self._name_address(operand)
        if isinstance(operand, Index):
            return self._element_address(operand)
        if isinstance(operand, Member):
            return self._member_address(operand)
        borrowed = self._borrowed_address(operand)
        if borrowed is not None:
            return borrowed, P.POSTFIX
        if isinstance(operand, Unary) and operand.op == "*":
            return self.expr(operand.operand)
        return self.expr(operand)

    def _borrowed_address(self, operand: Expr) -> str | None:
        borrowed = self.borrowed_reference(operand) if isinstance(operand, Assign) else None
        if isinstance(operand, Unary) and operand.op in ("++", "--") and not operand.postfix:
            borrowed = self.borrowed_reference(operand)
        borrowed = borrowed if borrowed is not None else self.reader_reference(operand)
        borrowed = borrowed if borrowed is not None else self._element_call_address(operand)
        if borrowed is None and _is_unaddressable_update(operand):
            # An update whose destination has no reference at all has no address to take.
            raise Refusal(
                f"{operand.where}: taking the address of an assignment or increment only "
                "works when its destination is addressable; assign to a variable whose "
                "address is taken first"
            )
        return borrowed

    def _name_address(self, operand: Name) -> Out:
        symbol = self.symbol(operand)
        if symbol is None:
            return self.expr(operand)
        found = self.typeof(operand)
        if _number_pointer(found):
            return self._pointer_cell(symbol, operand), P.POSTFIX
        if _in_a_cell(symbol, found):
            return _cell_name(symbol), P.POSTFIX
        if symbol.kind == "field" and found is not None and found.scalar:
            return f"AttrRef(self, {symbol.py!r})", P.POSTFIX
        return self.expr(operand)

    def _pointer_cell(self, symbol: Any, operand: Name) -> str:
        """``&p`` of a pointer held in a cell: a cell *of* that pointer - a pointer already held
        in a cell is not its own address - so ``int **pp = &p; **pp`` reads through both."""
        held = symbol.py if symbol.cell and symbol.alias is None else self.value(operand)
        prefix = "self." if symbol.kind == "field" else ""
        return f"pointer_cell({prefix}{held})"

    def _member_address(self, operand: Member) -> Out:
        found = self.typeof(operand)
        if found is None or found.scalar or found.is_string:
            return f"AttrRef({self.value(operand.obj)}, {operand.name!r})", P.POSTFIX
        return self.expr(operand)

    def _element_address(self, operand: Index) -> Out:
        borrowed = self.reader_reference(operand)
        if borrowed is not None:
            return borrowed, P.POSTFIX
        found = self.typeof(operand.obj)
        array = self.at(operand.obj, P.POSTFIX)
        index = self.value(operand.index)
        if found is not None and (found.is_array or found.is_pointer) and found.element().scalar:
            return f"{array}[{index}:]", P.POSTFIX
        return f"ItemRef({self.value(operand.obj)}, {index})", P.POSTFIX

    def _element_call_address(self, operand: Expr) -> str | None:
        """``&v.front()``: element 0 of the vector, which is what ``&v[0]`` is.

        ``v.front()`` on its own is that element's value; the address of it is a
        pointer into the vector, and a call given it - ``TGraph(n, &x.front(), ...)``
        - must see every element rather than the one value.
        """
        if not isinstance(operand, Call) or not isinstance(operand.func, Member):
            return None
        func = operand.func
        if func.name == "front" and not operand.args:
            return f"ItemRef({self.value(func.obj)}, 0)"
        if func.name == "at" and len(operand.args) == 1:
            return f"ItemRef({self.value(func.obj)}, {self.value(operand.args[0])})"
        return None

    def reference(self, target: Expr) -> str:
        """What reads and writes ``target`` as ``.value``: a cell, an ItemRef or an AttrRef."""
        borrowed = self.reader_reference(target)
        if borrowed is not None:
            return borrowed
        if isinstance(target, Index):
            return f"ItemRef({self.value(target.obj)}, {self.value(target.index)})"
        if isinstance(target, Member):
            return f"AttrRef({self.value(target.obj)}, {target.name!r})"
        found = self._name_reference(target) if isinstance(target, Name) else None
        if found is not None:
            return found
        if isinstance(target, Unary) and target.op == "*":
            return f"ItemRef({self.value(target.operand)}, 0)"
        raise self.refuse("changing this in the middle of an expression", target)

    def reader_reference(self, target: Expr) -> str | None:
        if isinstance(target, Unary) and target.op == "*":
            inner = self.reader_element(self.typeof(target.operand), "value")
            if inner is not None and inner.scalar:
                return f"{self.at(target.operand, P.POSTFIX)}.Get()"
        if isinstance(target, Index):
            inner = self.reader_element(self.typeof(target.obj), "array")
            if inner is not None and inner.scalar:
                return f"{self.at(target.obj, P.POSTFIX)}._cint_ref({self.value(target.index)})"
        return self._reader_call_reference(target)

    def _reader_call_reference(self, target: Expr) -> str | None:
        if not isinstance(target, Call) or not isinstance(target.func, Member):
            return None
        func = target.func
        inner = self.reader_method(func, "array")
        if func.name != "At" or len(target.args) != 1 or inner is None or not inner.scalar:
            return None
        return f"{self.at(func.obj, P.POSTFIX)}._cint_ref({self.value(target.args[0])})"

    def borrowed_reference(self, source: Expr) -> str | None:
        # Bind once, including assignment/prefix lvalues; postfix remains a value.
        updated = self._borrowed_update(source)
        if updated is not None:
            return updated
        borrowed = self.reader_reference(source)
        if borrowed is not None:
            return borrowed
        if isinstance(source, Unary) and source.op == "*":
            found = self.typeof(source.operand)
            if found is not None and found.is_pointer and found.element().scalar:
                return self.reference(source)
        return None

    def _borrowed_update(self, source: Expr) -> str | None:
        if isinstance(source, Assign):
            reference = self._update_reference(source.target)
            if reference is not None:
                return self.assigned_reference(source, reference)
        if isinstance(source, Unary) and source.op in ("++", "--") and not source.postfix:
            reference = self._update_reference(source.operand)
            if reference is not None:
                delta = 1 if source.op == "++" else -1
                return f"increment_reference({reference}, {delta})"
        return None

    def _update_reference(self, target: Expr) -> str | None:
        reference = self.borrowed_reference(target)
        if reference is None and isinstance(target, Name):
            reference = self._name_reference(target)
        return reference

    def assigned_reference(self, node: Assign, reference: str) -> str:
        # Python arguments evaluate RHS first, then capture the destination only once.
        right = self.value(node.value)
        conversion = self._reference_conversion(node)
        compound = ", True" if node.op != "=" else ""
        return f"store_reference({right}, {reference}, {conversion}{compound})"

    def _reference_conversion(self, node: Assign) -> str:
        with self.scoped():
            left = self.declare("__reader_left", "local", self.typeof(node.target))
            right = self.declare("__reader_right", "local", self.typeof(node.value))
            lhs = Name(node.where, [left.name])
            rhs = Name(node.where, [right.name])
            value = rhs if node.op == "=" else Binary(node.where, node.op[:-1], lhs, rhs)
            converted = self.store(self.typeof(node.target), value)
        return f"lambda {left.py}, {right.py}: {converted}"

    def _name_reference(self, target: Name) -> str | None:
        symbol = self.symbol(target)
        if symbol is None:
            return None
        if symbol.cell:
            return ("self." if symbol.kind == "field" else "") + symbol.py
        if symbol.kind == "static" and symbol.ctype is not None and symbol.ctype.scalar:
            owner, _, name = symbol.py.rpartition(".")  # a class's static member, ``B.fg``
            return f"AttrRef({owner}, {name!r})" if owner else None
        return f"AttrRef(self, {symbol.py!r})" if symbol.kind == "field" else None

    def local_name(self, target: Expr) -> str | None:
        """The Python name a walrus can assign, when ``target`` is a plain local or global."""
        if not isinstance(target, Name):
            return None
        symbol = self.symbol(target)
        if symbol is None or symbol.cell or symbol.alias is not None:
            return None
        if symbol.kind not in ("local", "param", "global"):
            return None
        self.assigned(symbol)
        return symbol.py

    def assigned(self, symbol: Any) -> None:
        """Note that the function being written assigns ``symbol``: a global needs declaring."""

    def own_operator(self, operand: Expr, name: str, operands: int) -> str | None:
        """The method of the macro's class ``operand`` is, for its ``name`` operator, if it has one.

        ``operands`` is how many the method takes besides the object: ``it++``
        is ``operator++(int)``, ``++it`` and ``*it`` take none.
        """
        if not any(len(func.params) == operands for func in self._operators(operand, name)):
            return None
        binary, unary = DUNDERS[name]
        chosen = binary if operands else unary
        return f"{self.at(operand, P.POSTFIX)}.{chosen}({'0' if operands else ''})"

    def _operators(self, operand: Expr, name: str) -> list[Any]:
        """The ``name`` operators of the macro's class an object ``operand`` is of, if any."""
        found = self.typeof(operand)
        if found is None or found.pointer:
            return []
        info = self.program.classes.get(found.name)
        return info.methods.get(name, []) if info is not None else []

    def increment(self, node: Unary) -> Out:
        own = self.own_operator(node.operand, "operator" + node.op, int(node.postfix))
        if own is not None:
            return own, P.POSTFIX
        stepped = self._stepped(node)
        if stepped is not None:
            return stepped
        delta = "1" if node.op == "++" else "-1"
        moved = self._pointer_step(node)
        if moved is not None:
            return moved
        name = self.local_name(node.operand)
        if name is not None:
            step = f"({name} := {name} + {delta})"
            return (f"({step} - {delta})", P.ADD) if node.postfix else (step, P.ATOM)
        helper = "postinc" if node.postfix else "preinc"
        return f"{helper}({self.reference(node.operand)}, {delta})", P.POSTFIX

    def _stepped(self, node: Unary) -> Out | None:
        """``(++c)--``, and ``++(i++)`` of an iterator: an increment of what an increment gave.

        A prefix ``++c`` is the variable itself - an lvalue - so what is done with it next is
        done to ``c`` once more, and the value read is the one before that second step
        (postfix) or after it (prefix). A postfix ``i++`` is a copy, and the step taken on
        the copy is thrown away: only where ``i`` is a class, which is what has an iterator,
        does that stay valid C++ at all, and what is left is ``++i``.
        """
        inner = node.operand
        if not isinstance(inner, Unary) or inner.op not in ("++", "--"):
            return None
        if self.own_operator(inner.operand, "operator" + inner.op, int(inner.postfix)):
            return None  # the macro's class has an operator of its own, which is used
        if inner.postfix:
            return self._copy_step(node, inner)
        return self._variable_step(node, inner)

    def _copy_step(self, node: Unary, inner: Unary) -> Out | None:
        """``++(i++)`` of a class: the copy's step is thrown away, and ``i`` is stepped once."""
        if inner.op != node.op:
            return None  # ``++(i--)`` steps each way, and is not ``--i``
        return self.increment(Unary(node.where, node.op, inner.operand))

    def _variable_step(self, node: Unary, inner: Unary) -> Out:
        """``(++c)--``: ``c`` stepped twice, read before the second step or after it."""
        first = 1 if inner.op == "++" else -1
        second = 1 if node.op == "++" else -1
        chosen = int(not node.postfix)
        name = self.local_name(inner.operand)
        if name is not None:
            both = f"({name} := {name} + {first}), ({name} := {name} + {second})"
            return f"({both})[{chosen}]", P.POSTFIX
        reference = self.reference(inner.operand)
        again = "postinc" if node.postfix else "preinc"
        both = f"preinc({reference}, {first}), {again}({reference}, {second})"
        return f"({both})[{chosen}]", P.POSTFIX

    def _walks(self, operand: Expr) -> bool:
        """Is ``operand`` a C string, which ``++`` and ``+=`` walk along?"""
        found = self.typeof(operand)
        return found is not None and _c_string(found)

    def _pointer_step(self, node: Unary) -> Out | None:
        """``p++`` in an expression, of a pointer into an array: the view one element on - not
        Python's ``+``, which adds to every element - and ``p--``, refused, as no view goes
        back; ``None`` for anything else."""
        found = self.typeof(node.operand)
        if found is None or not found.is_pointer or found.is_object_pointer:
            return None
        if node.op == "--":
            raise self.refuse(f"moving a {_spelled(found)} back with --", node)
        name = self.local_name(node.operand)
        if name is None:
            raise self.refuse(f"{_spelled(found)}++ of a pointer that is not a variable", node)
        step = f"({name} := {name}[1:])"
        return (f"({name}, {step})[0]", P.POSTFIX) if node.postfix else (step, P.ATOM)

    # -- assignment inside an expression -------------------------------------

    def call_assignment(self, node: Assign, result: bool = True) -> str:
        raise NotImplementedError

    def extraction(self, node: Binary) -> Out:
        raise NotImplementedError

    def stored_through(self, node: Assign, result: bool = True) -> str | None:
        """``f(i) = v`` and ``*p = v`` of a pointer to an object or of unknown type, if it is one.

        What ``*p`` is cannot be rebound in Python, so the store goes through
        the runtime: into the cell ``p`` is (a smart pointer to a value that
        a library made, say), or into the object it points at.
        """
        target = node.target
        borrowed = self.reader_reference(target)
        if borrowed is not None:
            return self.assigned_reference(node, borrowed) + (".value" if result else "")
        numeric = self._numeric_vector_assignment(node)
        if numeric is not None:
            return numeric
        if isinstance(target, Call):
            return self.call_assignment(node, result)
        if node.op == "=" and isinstance(target, Name) and (
            _assigned_into(self.typeof(target))
            or _filled_with_number(self.typeof(target), self.typeof(node.value))
        ):
            return f"assign_into({self.value(target)}, {self.value(node.value)})"
        if not self._held_through(target):
            return None
        return self.store_expression(target, self.assigned_value(node))[0]

    def _numeric_vector_assignment(self, node: Assign) -> str | None:
        if node.op != "=":
            return None
        right = self.typeof(node.value)
        if not _vector_lvalue(node.value, right):
            return None
        destination, pointer = self._vector_destination(node.target)
        if destination is None:
            return None
        left = self.typeof(node.target)
        if left is None or not _numeric_vector_pair(left, right, self.program.classes):
            return None
        flag = _vector_copy_arguments(pointer, _copy_store(left, node.value, right))
        return f"assign_vector({self.value(destination)}, {self.value(node.value)}{flag})"

    def _vector_destination(self, target: Expr) -> tuple[Expr | None, bool]:
        if isinstance(target, Name):
            return target, False
        if isinstance(target, Unary) and self._held_through(target):
            return target.operand, True
        return None, False

    def _held_through(self, target: Expr) -> bool:
        """Is ``target`` ``*p`` of a pointer to an object, or to what this translator cannot say?"""
        if not (isinstance(target, Unary) and target.op == "*"):
            return False
        found = self.typeof(target.operand)
        inner = self.reader_element(found, "value")
        return found is None or found.is_object_pointer or (inner is not None and inner.scalar)

    def _assign(self, node: Assign) -> Out:
        stored = self.stored_through(node)
        if stored is not None:
            return stored, P.POSTFIX
        return self.store_expression(node.target, self.assigned_value(node))

    def store_expression(self, target: Expr, value: str) -> Out:
        """Python that stores ``value`` in ``target`` and is worth it, as C++'s ``=`` is."""
        name = self.local_name(target)
        if name is not None:
            return f"({name} := {value})", P.ATOM
        if isinstance(target, Index):
            obj, index = self.value(target.obj), self.value(target.index)
            return f"set_item({obj}, {index}, {value})", P.POSTFIX
        if isinstance(target, Member):
            return f"set_attr({self.value(target.obj)}, {target.name!r}, {value})", P.POSTFIX
        if self._held_through(target):
            assert isinstance(target, Unary)
            return f"store_through({self.value(target.operand)}, {value})", P.POSTFIX
        reference = self.reference(target)
        return f"set_attr({reference}, 'value', {value})", P.POSTFIX

    def assigned_value(self, node: Assign) -> str:
        """What an assignment stores, compound operators applied and C's conversion made."""
        value: Expr = node.value
        if node.op != "=":
            called = self._compound_operator(node)
            if called is not None:
                return called
            value = Binary(node.where, node.op[:-1], node.target, node.value)
        return self.store(self.typeof(node.target), value)

    def _compound_operator(self, node: Assign) -> str | None:
        """``v += 3`` of a class that defines ``operator+=``: C++ calls that member and answers
        the reference it returns. A class may define the compound operator and not the plain
        one, so ``v + 3`` is no answer to give."""
        found = self.typeof(node.target)
        info = self.program.classes.get(found.name) if found is not None else None
        method = DUNDERS.get("operator" + node.op, (None, None))[0]
        if info is None or method is None or not info.methods.get("operator" + node.op):
            return None
        return f"{self.at(node.target, P.POSTFIX)}.{method}({self.value(node.value)})"

    def store(self, ctype: CType | None, node: Expr) -> str:
        raise NotImplementedError

    def _ternary(self, node: Ternary) -> Out:
        yes = self.at(node.yes, P.TERNARY + 1)
        test = self._truth_at(node.cond, P.TERNARY + 1)
        return f"{yes} if {test} else {self.at(node.no, P.TERNARY)}", P.TERNARY

    # -- postfix ---------------------------------------------------------------

    def _member(self, node: Member) -> Out:
        obj = "self" if isinstance(node.obj, This) else self.at(node.obj, P.POSTFIX)
        if node.name.startswith("~"):
            return self._destructor(node, obj), P.POSTFIX
        return self.attribute(obj, node.name) + self.targs(node.targs), P.POSTFIX

    def _destructor(self, node: Member, obj: str) -> str:
        """``p->~A()`` of a class of the program's: its destructor's body run, or nothing
        where it has none. A library's class's destructor is the library's, and refused."""
        info = self._destroyed_class(node)
        if info is None or node.name[1:] != info.name.split("::")[-1]:
            raise self.refuse(f"calling the destructor {node.name} by hand", node)
        bodies = [func for func in info.methods.get(node.name, []) if func.body is not None]
        return f"{obj}._destruct" if bodies else "(lambda: None)"

    def _destroyed_class(self, node: Member) -> Any:
        """The program's class whose object ``node`` names a destructor of, if it is one."""
        found = None if isinstance(node.obj, This) else self.typeof(node.obj)
        return self.program.classes.get(found.name) if found is not None else None

    @staticmethod
    def attribute(obj: str, name: str) -> str:
        """``obj.name``, or ``getattr(obj, 'import')`` when the name is one of Python's keywords."""
        name = python_operator(name)
        if keyword.iskeyword(name):
            return f"getattr({obj}, {name!r})"
        return f"{obj}.{name}"

    def _index(self, node: Index) -> Out:
        found = self.typeof(node.obj)
        if found is not None and _characters(found):
            return f"char_at({self.value(node.obj)}, {self.value(node.index)})", P.POSTFIX
        return f"{self.at(node.obj, P.POSTFIX)}[{self.value(node.index)}]", P.POSTFIX

    def _cast(self, node: Cast) -> Out:
        target = node.ctype
        if node.kind == "dynamic" and target.is_class:
            kind = self.class_expr(target.element() if target.pointer else target)
            return f"dynamic_cast({kind}, {self.value(node.operand)})", P.POSTFIX
        addressed = self._address_cast(target, node.operand)
        if addressed is not None:
            return addressed, P.POSTFIX
        if target.scalar:
            return self.store(target, node.operand), P.POSTFIX
        return self._held_cast(target, node.operand)

    def _address_cast(self, target: CType, operand: Expr) -> str | None:
        """``(long)p`` of a pointer to an object, its address; ``(T*)n`` of an integer, the
        object at that address - or ``None`` if the cast is neither."""
        if _is_null(operand):
            return None
        source = self.typeof(operand)
        if source is None:
            # ``(Long_t)p`` of what the translator cannot type: a number, or a pointer's address
            wide = target.name in POINTER_WIDE and not target.pointer
            return f"integer_cast({self.value(operand)})" if wide else None
        if target.integral and not target.is_bool and source.is_object_pointer:
            return f"address_of({self.value(operand)})"
        return self._pointer_from_integer(target, source, operand)

    def _pointer_from_integer(self, target: CType, source: CType, operand: Expr) -> str | None:
        """``(T*)n``: the object at the address ``n`` - refused for a pointer to a number."""
        if not (target.is_pointer and source.integral):
            return None
        if target.is_object_pointer:
            return f"pointer_at({self.value(operand)})"
        raise self.refuse(f"a pointer to {target.name} made from an integer", operand)

    def _held_cast(self, target: CType, operand: Expr) -> Out:
        """A cast to a pointer or a string: ``None`` from ``0``, text from what is not text."""
        if target.pointer and _is_null(operand):
            return "None", P.ATOM
        if target.is_string and not target.is_array and self.typeof(operand) is None:
            # A `char *` of something whose type is unknown: text from a character, or the
            # object itself - ROOT's `(char *)f.IsA()->New()` names the object's first byte
            # and is cast back to the class it is.
            return f"char_pointer({self.value(operand)})", P.POSTFIX
        return self.expr(operand)

    def _sizeof(self, node: SizeOf) -> Out:
        ctype = node.ctype if node.ctype is not None else self.typeof(node.operand)
        found = layout(ctype.value(), self.program) if ctype is not None else None
        if found is None:
            what = "alignof" if node.alignment else "sizeof"
            raise self.refuse(f"{what} of a type whose size this translator does not know", node)
        return str(found[1] if node.alignment else found[0]), P.ATOM

    def _typeid(self, node: TypeId) -> Out:
        """``typeid(T)``, or ``typeid(e)``: of ``e``'s dynamic type where its class is
        polymorphic, which is the only ``e`` C++ evaluates; else of its static type."""
        static = node.ctype if node.ctype is not None else self.typeof(node.operand)
        if static is not None and static.name in self.template_names:
            if node.operand is None:
                raise self.refuse(f"typeid of the template parameter {static.name}", node)
            static = None
        text = self._typeid_spelling(static, node)
        if node.operand is not None and _dynamic(static, self.program.classes):
            given = f", {text!r}" if text is not None else ""
            return f"typeid_dynamic({self.value(node.operand)}{given})", P.POSTFIX
        return f"typeid_of({text!r})", P.POSTFIX

    def _typeid_spelling(self, ctype: CType | None, node: TypeId) -> str | None:
        if ctype is None:
            return None
        if self._qualified is None:
            self._qualified = qualified_names(self.program.unit.decls)
            self._qualified.update(self.program.templates.spellings)
        text = spelled(ctype, self._qualified)
        if text is None:
            raise self.refuse("typeid of an array whose size is not a number written out", node)
        return text

    #: Template parameter names in scope, whose types ``typeid`` cannot name.
    template_names: set[str]
    #: The macro's classes as their namespaces qualify them, once ``typeid`` needs them.
    _qualified: dict[str, str] | None = None

    def _new(self, node: New) -> Out:
        ctype = node.ctype
        if node.place is not None:
            return self._placed(node), P.POSTFIX
        if node.count is not None:
            return self.new_array(ctype, node.count), P.POSTFIX
        args = self.constructor_arguments(ctype, node.args or [])
        if ctype.scalar or ctype.pointer:
            first = node.args[0] if node.args else None
            initial = self.store(ctype, first) if first is not None else zero(ctype)
            return f"Cell({initial}, {ctype.name!r})", P.POSTFIX
        return f"{self.class_expr(ctype)}({args})", P.POSTFIX

    def _placed(self, node: New) -> str:
        """``new (clones[i]) T(args)``: a ``T`` built and put in slot ``i`` of the array."""
        place = node.place
        if not isinstance(place, Index) or not node.ctype.is_class or node.ctype.pointer:
            why = "placement new of anything but an object into an element of an array"
            raise self.refuse(why, node)
        args = self.constructor_arguments(node.ctype, node.args or [])
        built = f"{self.class_expr(node.ctype)}({args})"
        return f"construct_at({self.value(place.obj)}, {self.value(place.index)}, {built})"

    def new_array(self, ctype: CType, count: Expr) -> str:
        """``new T[n]``: an array of ``n`` zeros, or of ``None`` for pointers and objects;
        ``new T[n][m]``, ``n`` rows of ``m`` numbers."""
        if ctype.dims:
            if not ctype.element().scalar or ctype.pointer:
                raise self.refuse(f"new of an array of arrays of {ctype.name}", count)
            dims = ", ".join(self.value(dim) for dim in [count, *ctype.dims])
            return f"array({ctype.name!r}, ({dims}))"
        if ctype.scalar:
            return f"array({ctype.name!r}, {self.value(count)})"
        if ctype.pointer:
            return f"[None] * {self.at(count, P.MUL)}"
        return f"array({self.spelled(ctype)!r}, {self.value(count)}, make={self.class_expr(ctype)})"

    def _delete(self, node: Delete) -> Out:
        raise self.refuse("delete inside an expression", node)

    def _init_list(self, node: InitList) -> Out:
        items = ", ".join(self.value(item) for item in node.items)
        if node.ctype is not None:
            if node.ctype.scalar:
                return self.store(node.ctype, node.items[0]) if node.items else "0", P.POSTFIX
            if is_container(node.ctype):
                held = ", ".join(self._braced_element(item, node.ctype) for item in node.items)
                return f"{self.class_expr(node.ctype)}([{held}])", P.POSTFIX
            return f"{self.class_expr(node.ctype)}({items})", P.POSTFIX
        return f"[{items}]", P.ATOM

    def _braced_element(self, item: Expr, container: CType) -> str:
        """One element of a braced list filling ``container``, as C++ builds it.

        ``std::vector<Point> v{{1, 2}}`` list-initialises each ``Point`` from its brace, which
        is a ``Point`` built from the two values - and a vector of pairs or of strings builds
        those the same way - so the brace is the element type's construction, not a Python
        list, which a translated loop could not read a member off. A ``map``'s brace is its
        ``pair``, which the runtime makes from the two values, so it is left as a list.
        """
        if container.name.split("::")[-1] not in SEQUENCE_CONTAINERS or not container.args:
            return self.value(item)
        kind = container.args[0]
        if not isinstance(item, InitList) or not isinstance(kind, CType) or kind.scalar:
            return self.value(item)
        if is_container(kind):
            # An element that is itself a container takes the brace as its list of elements -
            # ``std::vector<std::vector<int>> v{{1, 2}}`` - not as arguments, and a map's
            # element braces are its pairs, which the runtime builds from two values.
            return f"{self.class_expr(kind)}([{self._nested_items(kind, item)}])"
        held = ", ".join(self.value(one) for one in item.items)
        return f"{self.class_expr(kind)}({held})"

    def _nested_items(self, kind: CType, item: InitList) -> str:
        """The elements of a container written inside another one - a list of its values.

        A container of maps is built by ``emit_vars._map_of``: the brace of pairs is that one
        map's, and by the time a container is made here the values are plain ones.
        """
        return ", ".join(self.value(one) for one in item.items)

    def _comma(self, node: Comma) -> Out:
        return f"comma({', '.join(self.value(item) for item in node.items)})", P.POSTFIX

    def _this(self, node: This) -> Out:
        return "self", P.ATOM

    def _throw(self, node: Throw) -> Out:
        value = self.value(node.operand) if node.operand is not None else ""
        return f"throw({value})", P.POSTFIX

    def _literal(self, node: Literal) -> Out:
        return self.literal(node)

    def _name(self, node: Name) -> Out:
        return self.name(node)

    def _call(self, node: Call) -> Out:
        return self.call(node)

    def _lambda(self, node: Lambda) -> Out:
        return self.lambda_(node)

    def class_expr(self, ctype: CType) -> str:
        """The Python that builds a ``ctype``: the program's class, ``str``, or the library's."""
        name = "::".join(self._unqualified(ctype.name.split("::")))
        name = self.nested(name) or name
        if name in self.program.classes:
            symbol = self.class_symbols.get(name) or self.lookup(name)
            return symbol.py if symbol is not None else name
        if ctype.is_string:
            return "str"
        parts = name.split("::")
        return self.library(Name(self.scope_where, parts, ctype.args or None))[0]

    #: Where the emitter is, for the nodes it makes up for itself.
    scope_where: Any

    _EMIT: ClassVar[dict[type, Callable[[ExprEmitter, Any], Out]]] = {
        Literal: _literal,
        Name: _name,
        Unary: _unary,
        Binary: _binary,
        Assign: _assign,
        Ternary: _ternary,
        Call: _call,
        Member: _member,
        Index: _index,
        Cast: _cast,
        SizeOf: _sizeof,
        TypeId: _typeid,
        New: _new,
        Delete: _delete,
        Lambda: _lambda,
        InitList: _init_list,
        Comma: _comma,
        This: _this,
        Throw: _throw,
    }


def zero(ctype: CType) -> str:
    """What a C++ variable of ``ctype`` starts as when the macro gives it nothing."""
    if ctype.pointer or ctype.is_smart:
        return "None"
    if ctype.is_bool:
        return "False"
    if ctype.floating:
        return "0.0"
    return "0"


def _written_as(ctype: CType | None) -> str:
    """The type a free ``operator<<`` would be for, to write a value of ``ctype``."""
    if ctype is None or ctype.pointer:
        return ""
    return ctype.enum or ctype.name


def _dynamic(ctype: CType | None, classes: Any) -> bool:
    """Is ``typeid(e)`` of an ``e`` of ``ctype`` its dynamic type - an object of a polymorphic
    class, or of a type the translator does not know - which C++ evaluates ``e`` for?"""
    if ctype is None:
        return True
    if ctype.pointer or ctype.dims or not ctype.is_class or ctype.is_smart:
        return False
    return polymorphic(ctype.name, classes)


def _holds_value(ctype: CType) -> bool:
    """Whether ``operator*`` reads a dialect's held result or a smart pointer's number or string.

    ``std::make_shared<int>(5)`` is the number itself here, but a library's
    ``shared_ptr<int>`` may be a value holder, so reading through one is
    :func:`~.runtime.objects.deref`, which takes either.
    """
    if ctype.name in active().held_results and not ctype.pointer and not ctype.dims:
        return True
    held = ctype.args[0] if ctype.is_smart and ctype.args else None
    return isinstance(held, CType) and (held.scalar or held.is_string)


def _assigned_into(ctype: CType | None) -> bool:
    """Is ``ctype`` one of the dialect's classes set by ``=`` - a view of part of an object, or
    one whose ``operator=`` takes a number - which ``target = value`` writes into in place
    rather than rebinding the name?"""
    if ctype is None or ctype.pointer:
        return False
    return bool(active().assigned_pattern.match(ctype.name.split("::")[-1]))


def _filled_with_number(ctype: CType | None, value: CType | None) -> bool:
    """Is ``target = number`` the store that fills a matrix of the dialect's - every element
    set, as ``TMatrixT::operator=(const TElement &)`` sets them - rather than a rebinding?"""
    if ctype is None or ctype.pointer or value is None or value.pointer:
        return False
    if not (value.scalar and not value.is_string):
        return False
    return ctype.name.split("::")[-1] in active().number_filled


def _is_unaddressable_update(operand: Expr) -> bool:
    """An assignment or prefix increment, in an address context, with no reference."""
    if isinstance(operand, Assign):
        return True
    return isinstance(operand, Unary) and operand.op in ("++", "--") and not operand.postfix


def _in_a_cell(symbol: Any, found: CType | None) -> bool:
    """Is this name's own address the cell it lives in - a number or an array the translator
    gave one, and not an object, whose address is the object itself?"""
    return symbol.cell and symbol.alias is None and not _object_value(found)


def _cell_name(symbol: Any) -> str:
    """The Python name of a cell: a field's through ``self``."""
    name: str = symbol.py
    return ("self." if symbol.kind == "field" else "") + name


def _number_pointer(ctype: CType | None) -> bool:
    """Is this a pointer to numbers - ``int *``, ``double **`` - whose own address is a cell of
    the pointer, and not the address of an object?"""
    return ctype is not None and bool(ctype.pointer) and bool(ctype.element().scalar)


def _object_value(ctype: CType | None) -> bool:
    """An object held by value - whose address is the object, even when a cell holds it."""
    return ctype is not None and ctype.is_class and not ctype.pointer and not ctype.is_smart


def _spelled(ctype: CType) -> str:
    stars = "*" * ctype.pointer or "[]"
    return f"{ctype.name}{stars}"


#: Whole-copy assignment is limited to the ordinary native integer and floating families.
_VECTOR_NUMBERS = frozenset({
    "char", "signed char", "unsigned char", "short", "unsigned short", "int", "unsigned int",
    "long", "unsigned long", "long long", "unsigned long long", "float", "double", "long double",
})


def _numeric_vector_type(ctype: CType | None) -> tuple[str, str] | None:
    if ctype is None or ctype.pointer or ctype.dims or ctype.callable:
        return None
    return _numeric_vector_name(ctype)


def _numeric_vector_name(ctype: CType) -> tuple[str, str] | None:
    """``std::vector<double>`` as ``("std", "double")``, and the dialect's vector of a number -
    or an alias of one, which is the same type - as ``("vector", "double")``."""
    dialect = active()
    family, _, name = ctype.name.rpartition("::")
    if family not in ("", "std") and family not in dialect.vector_namespaces:
        return None
    if name in dialect.vector_aliases and family != "std":
        return "vector", dialect.vector_aliases[name]
    if name not in ("vector", dialect.vector) or len(ctype.args) != 1:
        return None
    return _numeric_vector_element(name, ctype.args[0])


def _numeric_vector_element(name: str, element: Any) -> tuple[str, str] | None:
    if not isinstance(element, CType) or not element.scalar or element.name not in _VECTOR_NUMBERS:
        return None
    return ("std" if name == "vector" else "vector"), element.name


def _vector_lvalue(node: Expr, found: CType | None) -> bool:
    if isinstance(node, (Name, Member, Index)):
        return True
    if isinstance(node, Assign):
        return node.op == "="
    return (isinstance(node, Unary) and node.op == "*") or (
        isinstance(node, Call) and found is not None and found.reference)



def _numeric_vector_pair(left: CType | None, right: CType | None, classes: Any) -> bool:
    if left is None or right is None or left.const:
        return False
    if left.name in classes or right.name in classes:
        return False
    signature = _numeric_vector_type(left)
    return signature is not None and signature == _numeric_vector_type(right)



def _lvalue(node: Expr) -> bool:
    return isinstance(node, (Name, Member, Index)) or (isinstance(node, Unary) and node.op == "*")


def _copy_store(ctype: CType, node: Expr, found: CType | None) -> bool:
    if not ctype.is_class or ctype.pointer or ctype.reference or not _lvalue(node):
        return False
    return found is not None and found.is_class and not found.pointer


def _vector_copy_arguments(pointer: bool, copy: bool) -> str:
    if not copy:
        return f", {pointer}, False"
    return ", True" if pointer else ""
