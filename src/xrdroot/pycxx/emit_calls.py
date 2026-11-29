"""Calls, and the stores C converts: where a program meets its library and itself.

A call to one of the program's functions is a Python call, with a variable
handed to a ``double&`` parameter handed as its cell. A call to a library
method is ``obj.Method(args)`` - the library's names are kept exactly - with
the variables the dialect says it writes through handed as cells. The
standard library's calls that have no Python counterpart are rewritten:
``std::string``'s members become Python's, ``std::make_unique<T>(a)`` is
``T(a)``, ``std::sort(v.begin(), v.end())`` sorts ``v`` in place.

:meth:`CallEmitter.store` is C's conversion on assignment, written out: an
``int`` stored from a ``double`` is truncated, a ``float`` rounded, an
``unsigned`` wrapped, an object copied.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, ClassVar

from .base import Out, P
from .ctype import SMART, STD_TYPEDEFS, CType
from .cursor import looks_like_type
from .dialect import active
from .emit_expr import ExprEmitter, _copy_store, _is_null, _lvalue, wrap_value, zero
from .infer import CONTAINER_NAMES
from .limits import FUNCTIONS as LIMIT_FUNCTIONS
from .limits import is_limit
from .literals import suffixes
from .nodes import (
    Assign,
    Binary,
    Call,
    Expr,
    Function,
    Index,
    InitList,
    Literal,
    Member,
    Name,
    Unary,
)
from .operators import conversion
from .program import by_reference
from .symbols import Symbol

__all__ = ["CallEmitter", "WRAPS"]

#: The integer types a store must wrap to their width, and the runtime helper that does.
WRAPS = {
    "unsigned int": "u32",
    "unsigned long": "u64",
    "unsigned long long": "u64",
    "unsigned short": "u16",
    "unsigned char": "u8",
    "short": "i16",
    "char": "i8",
    "signed char": "i8",
}

#: Which argument of a container's member is the element a brace names: ``insert`` takes the
#: place first, the others the element alone.
BRACED_ELEMENT_ARGUMENTS = {"push_back": 0, "emplace_back": 0, "insert": 1}

#: ``std::max_element`` and ``std::min_element``, and the Python of what the one found holds.
EXTREMES = {"max_element": "max", "min_element": "min"}

#: C's functions that write text into character arrays, and the index their first such
#: argument has: a scan writes into each of its targets, ``fgets`` into the buffer it fills.
TEXT_TARGETS = {"fgets": 0, "scanf": 1, "fscanf": 2, "sscanf": 2}

#: A container's iterator functions, and the index each stands for in a slice.
ITERATOR_ENDS = {"begin": "0", "cbegin": "0", "end": "None", "cend": "None"}

def _tuple(items: list[str]) -> str:
    """Python's spelling of a tuple of ``items``: ``()``, ``(a,)``, ``(a, b)``."""
    return f"({items[0]},)" if len(items) == 1 else f"({', '.join(items)})"


def _not_by_value(ctype: CType) -> bool:
    """Is ``ctype`` anything but a class held by value - a pointer, a reference, a callable?"""
    held = ctype.pointer or ctype.is_smart or ctype.reference or ctype.callable
    return bool(held or not ctype.is_class or ctype.dims or ctype.is_auto)


def _plain(node: Expr) -> bool:
    """An argument evaluated twice to the same effect: a name, a literal, arithmetic on them."""
    if isinstance(node, Binary):
        return _plain(node.left) and _plain(node.right)
    return isinstance(node, (Name, Literal))


class CallEmitter(ExprEmitter):
    """The emitter's layer for calls and converting stores."""

    # -- arguments -------------------------------------------------------------

    def arguments(self, node: Call) -> str:
        """A call's arguments, with those passed by reference passed as something writable."""
        return self.argument_list(node.args, self.program.reference_positions(node))

    def constructor_arguments(self, ctype: CType, args: list[Expr]) -> str:
        """Arguments to a constructor of the macro's own, references passed as writable."""
        positions = self.program.constructor_positions(ctype.name, len(args))
        return self.argument_list(args, positions)

    def argument_list(self, args: list[Expr], at: tuple[int, ...],
                      replaced: dict[int, str] | None = None) -> str:
        """``args``, with those at ``at`` passed as something writable and those ``replaced``
        - by index - passed as what the caller worked out instead."""
        positions = set(at)
        items = []
        for index, arg in enumerate(args):
            if replaced is not None and index in replaced:
                items.append(replaced[index])
            elif index in positions and _lvalue(arg) and not self._object(arg):
                items.append(self.reference(arg))
            else:
                items.append(self.value(arg))
        return ", ".join(items)

    def _object(self, arg: Expr) -> bool:
        """An object, or an array: what a callee writes into is already what is handed over."""
        found = self.typeof(arg)
        if found is not None and found.dims:
            return True
        return found is not None and found.is_class and not found.pointer

    # -- the calls -------------------------------------------------------------

    def call(self, node: Call) -> Out:
        func = node.func
        if isinstance(func, Name):
            return self.named_call(func, node)
        if isinstance(func, Member):
            return self.method_call(func, node)
        return f"{self.at(func, P.POSTFIX)}({self.arguments(node)})", P.POSTFIX

    def named_call(self, func: Name, node: Call) -> Out:
        symbol = self.symbol(func)
        instance = self._instance_call(func, node, symbol)
        if instance is not None:
            return instance, P.POSTFIX
        if symbol is not None:
            self._arity(func, node, symbol)
            # A member function named through its class is called on the object C++ gives it
            # implicitly, ``Base::Init()`` in a method being ``Base.Init(self)``: the plain
            # function is not bound to anything, so the call has to hand ``self`` over.
            own = ["self"] if symbol.kind == "member" else []
            given = [*own, self.arguments(node), self._template_values(func, symbol)]
            return f"{self.use(symbol)[0]}({', '.join(filter(None, given))})", P.POSTFIX
        if is_limit(func.parts, func.targs) and func.last in LIMIT_FUNCTIONS:
            return self.limit(func, node, "()"), P.ATOM
        if self._smart_alias(func):
            return self._pointer_held(node)
        special = self._special(func)
        if special is not None:
            found = special(self, func, node)
            if found is not None:
                return found
        return self.library_call(func, node)

    def _arity(self, func: Name, node: Call, symbol: Symbol) -> None:
        """Refuse a call no overload of a function of the program's can take, as clang refuses it.

        Python would raise a ``TypeError`` from the call itself - ``other() takes 0 positional
        arguments but 1 was given`` - where cling rejects the call while translating it: ``no
        matching function for call to 'other'``. A template's or a variadic function's arity is
        not known here, and neither is a method's of a class a library declares.
        """
        if symbol.kind not in ("function", "method", "static", "member") or symbol.kind == "member":
            return
        overloads = self.function_named(symbol)
        if not overloads or any(_takes(funcs, len(node.args)) for funcs in overloads):
            return
        raise self.illegal(f"no matching function for call to '{symbol.name}'", node)

    def library_call(self, func: Name, node: Call) -> Out:
        """A function the program did not declare: an inherited member's, a C text writer's
        that has to give its character array its text back, or the library's own call."""
        cast = self._typedef_cast(func, node)
        if cast is not None:
            return cast, P.POSTFIX
        alias = self._alias_call(func, node)
        if alias is not None:
            return alias, P.POSTFIX
        inherited = self.inherited_call(func)
        if inherited is not None:
            return f"{inherited}({self.arguments(node)})", P.POSTFIX
        written = self.text_written(func, node)
        if written is not None:
            return written, P.POSTFIX
        known = self.program.known_call(func.last) if len(func.parts) == 1 else None
        if known is not None:
            # ``sq(3)`` of a macro ``.L`` loaded: the session knows ``double sq(double)``, so the
            # argument is converted as C++ converts it and a reference one is passed as its cell.
            arguments, given_back = self._known_arguments(node, known)
            call = f"{self.library(func)[0]}({arguments})"
            if given_back:
                return f"written_after({call}, {given_back})", P.POSTFIX
            return call, P.POSTFIX
        return f"{self.library(func)[0]}({self.arguments(node)})", P.POSTFIX

    def _known_arguments(self, node: Call, known: Any) -> tuple[str, str]:
        """A call's arguments, each stored into the parameter type the session knows of it.

        A parameter the function writes through is handed a cell holding the caller's value,
        and the caller's variable is given the cell's value back once the call has run - the
        same shape a call of the program's own function takes.
        """
        items: list[str] = []
        given_back: list[str] = []
        for index, arg in enumerate(node.args[: len(known.params)]):
            if known.written[index]:
                items.append(self._written_through(known, index, arg, given_back))
            else:
                items.append(self.store(known.params[index], arg))
        return ", ".join(items), ", ".join(given_back)

    def _alias_call(self, func: Name, node: Call) -> str | None:
        """``cv_milli_t(end - start)``: a name ``typedef`` or ``using`` gave a type *is* that type.

        C++ makes one of it there, so the call is that type's own construction - and a template
        instance's name is the runtime's call of the template with the arguments a declaration
        writes (``std::chrono::duration<double, std::milli>`` is ``duration['double',
        'std::milli']``). A smart pointer's alias is the pointer it holds and is
        :meth:`_smart_alias`'s, so it is left alone here. A function's own ``using`` is
        :meth:`~xrdroot.pycxx.program.Program.alias_in`'s, asked for the function whose body
        this call is written in, since two functions may give one name two types.

        This reads the arguments, so it belongs where a *value* is emitted: a type question about
        the same call must not write into the macro being built.
        """
        if len(func.parts) != 1:
            return None
        alias = self.program.alias_in(self.scope.function, func.last) or self.program.aliases.get(
            func.last
        )
        if alias is None or alias.name in SMART or alias.is_pointer:
            return None
        return f"{self.class_expr(alias)}({self.arguments(node)})"

    def _typedef_cast(self, func: Name, node: Call) -> str | None:
        """``std::size_t(1)`` or ``uint8_t(x)``: written as a call, a standard typedef's name
        is the scalar cast it is in C++ - ``int(1)`` here - and not a name of the runtime."""
        name = "::".join(func.parts)
        if func.targs or len(node.args) != 1 or name not in STD_TYPEDEFS:
            return None
        return self.store(CType(STD_TYPEDEFS[name]), node.args[0])

    def text_written(self, func: Name, node: Call) -> str | None:
        """``sscanf(line, "%s %d", name, &n)`` where ``name`` is a ``char[]`` the translation
        holds as a ``str``: C writes the field into that array's memory, which Python cannot
        write into, so a cell takes its place in the call and the variable is given the text
        once the call has run - by :func:`~xrdroot.cppstd.cstdio.written_after`, whose value
        is the call's own: the fields stored, or the buffer ``fgets`` filled."""
        start = self._text_start(func)
        if start is None:
            return None
        targets = [(index, arg) for index, arg in enumerate(node.args)
                   if index >= start and self._text_target(arg)]
        if not targets:
            return None
        cells = {index: self.fresh("text") for index, _ in targets}
        replaced = {index: f"{cells[index]} := Cell({self.value(arg)})" for index, arg in targets}
        positions = self.program.reference_positions(node)
        given = self.argument_list(node.args, positions, replaced)
        assigned = [f"{self.value(arg)} := {cells[index]}.value" for index, arg in targets]
        return f"written_after({self.library(func)[0]}({given}), {', '.join(assigned)})"

    def _text_start(self, func: Name) -> int | None:
        """Where the character arrays a C function writes into start among its arguments, if
        the call is C's own function: a library's ``scanf`` is not this one."""
        return TEXT_TARGETS.get(func.last) if len(func.parts) == 1 else None

    def _text_target(self, arg: Expr) -> bool:
        """Is ``arg`` a ``char[]`` variable the translation holds as a ``str`` - one a callee
        writing text into it has to give the text back to through the variable? An array
        handed to a library to write into is memory, which is written in place, and a
        parameter's array belongs to the caller, who is the one to give it its text."""
        if not isinstance(arg, Name):
            return False
        symbol = self.symbol(arg)
        if symbol is None or symbol.kind != "local" or len(arg.parts) != 1:
            return False
        found = self.typeof(arg)
        if found is None or found.name != "char" or len(found.dims) != 1:
            return False
        return arg.last not in self.program.buffers

    def _instance_call(self, func: Name, node: Call, symbol: Symbol | None) -> str | None:
        """A call of a function template's instance, a member template's handed ``self``."""
        instance, written = self.function_instance(func, node, symbol) or (None, None)
        if instance is None:
            return None
        own = "self" if symbol is not None and symbol.kind in ("method", "member") else ""
        assert written is not None
        arguments, given_back = self.instance_arguments(node, written)
        call = f"{instance}({', '.join(filter(None, (own, arguments)))})"
        return f"written_after({call}, {given_back})" if given_back else call

    def instance_arguments(self, node: Call, written: Function) -> tuple[str, str]:
        """The call's arguments, a parameter of the instance's that is a reference passed as
        something writable - which for a variable the caller keeps by value means a cell of its
        own, given back to that variable once the call has run: those assignments, and the
        arguments."""
        positions = tuple(
            index for index, param in enumerate(written.params) if by_reference(param.ctype))
        replaced: dict[int, str] = {}
        given_back: list[str] = []
        for index in positions:
            arg = node.args[index] if index < len(node.args) else None
            variable = self.local_name(arg) if arg is not None else None
            if variable is None:
                continue
            held = self.fresh("ref")
            replaced[index] = f"{held} := Cell({self.value(arg)})"
            given_back.append(f"{variable} := {held}.value")
        return self.argument_list(node.args, positions, replaced), ", ".join(given_back)

    def method_instance(self, owner: CType | None, func: Member, node: Call) -> str | None:
        """The instance of a member template a call of a method calls, if it is one."""
        raise NotImplementedError

    def function_instance(
        self, func: Name, node: Call, symbol: Symbol | None
    ) -> tuple[str, Function | None] | None:
        """The instance of a function template a call calls, if it is one - and the instance's
        declaration, whose parameters say which of the arguments it writes through."""
        raise NotImplementedError

    def _special(self, func: Name) -> Callable[[CallEmitter, Name, Call], Out | None] | None:
        """How a library function is written when it is not a plain call: the standard's,
        a user-defined literal's, or one the dialect writes - each by its unqualified name, or
        qualified by ``std`` or one of the dialect's classes."""
        dialect = active()
        if len(func.parts) > 1 and func.parts[0] != "std":
            if func.parts[0] not in dialect.call_classes:
                return None
        name = func.last
        found = self._LIBRARY.get(name) or dialect.calls.get(name)
        if found is None and name.startswith('operator""') and name[10:] in suffixes():
            return CallEmitter._suffixed
        return found

    def _template_values(self, func: Name, symbol: Symbol) -> str:
        """``f<3>(a)``: the value template arguments, as the keywords the function takes."""
        chosen = self._valued(symbol) if func.targs else None
        if chosen is None:
            return ""
        values = {str(param.name) for param in chosen.values}
        pairs = zip(chosen.template or [], func.targs or [], strict=False)
        return ", ".join(self._keyword(name, arg) for name, arg in pairs if name in values)

    def _keyword(self, name: str, arg: Any) -> str:
        """``N=3`` for a value argument; a type, written where a value is, passes nothing."""
        return "" if isinstance(arg, CType) else f"{name}={self.value(arg)}"

    def _valued(self, symbol: Symbol) -> Function | None:
        """The function template with value parameters that ``symbol`` names, if it is one."""
        if symbol.kind not in ("function", "static", "method", "member"):
            return None
        return next((f for f in self.function_named(symbol) if f.values), None)

    def _make(self, func: Name, node: Call) -> Out | None:
        """``std::make_shared<T>(args)``: a ``T`` built - a number in a cell, which ``*p``
        reads and writes through, as it does the number a smart pointer holds."""
        kind = func.targs[0] if func.targs else None
        if not isinstance(kind, CType):
            return None
        if kind.scalar:
            first = self.store(kind, node.args[0]) if node.args else zero(kind)
            return f"Cell({first}, {kind.name!r})", P.POSTFIX
        if kind.dims:
            # ``std::make_unique<A[]>(n)``: n default-built objects, which the pointer owns and
            # destroys as its scope ends - the array ``A a[n]`` is, built the same way.
            count = self.value(node.args[0]) if node.args else "1"
            element = kind.element()
            if element.scalar:
                return f"array({element.name!r}, {count})", P.POSTFIX
            made = self.class_expr(element)
            return f"array({self.spelled(element)!r}, {count}, make={made})", P.POSTFIX
        built = f"{self.class_expr(kind)}({self.arguments(node)})"
        if func.last == "make_shared":  # a shared pointer keeps the count the object is owned by
            return f"shared({built})", P.POSTFIX
        return built, P.POSTFIX

    def _smart_alias(self, func: Name) -> bool:
        """Is ``func`` a name ``using`` or ``typedef`` gave a smart pointer - ``Upvd_t(p)``?"""
        alias = self.program.aliases.get(func.last) if len(func.parts) == 1 else None
        return alias is not None and (alias.name in SMART or alias.is_pointer)

    def _smart(self, func: Name, node: Call) -> Out | None:
        """``std::unique_ptr<T>(p)``: the pointer it holds, which is all a Python name is."""
        return self._pointer_held(node)

    def _pointer_held(self, node: Call) -> Out:
        if not node.args:
            return "None", P.ATOM
        return self.expr(node.args[0])

    def _exit(self, func: Name, node: Call) -> Out | None:
        return f"c_exit({self.arguments(node)})", P.POSTFIX

    def _suffixed(self, func: Name, node: Call) -> Out | None:
        """``0.1_normal``, ``100us``: the value the library's ``operator""`` makes of a number."""
        suffix = func.last[len('operator""') :]
        return f"user_literal({suffix!r}, {self.value(node.args[0])})", P.POSTFIX

    def _getline_value(self, func: Name, node: Call) -> Out | None:
        """``while (std::getline(in, line))``: the line stored, and the stream, to be tested."""
        if len(node.args) < 2:
            raise self.refuse("std::getline without a string to read into", node)
        stream = self._stream(node.args[0])
        delimiter = "".join(self.value(arg) for arg in node.args[2:3])
        stored = self.store_expression(node.args[1], f"{stream}.getline({delimiter})")[0]
        return f"stream_after({stream}, {stored})", P.POSTFIX

    def extraction(self, node: Binary) -> Out:
        """``while (in >> a >> b)``: each value read and stored in turn, then the stream."""
        targets: list[Expr] = []
        root: Expr = node
        while isinstance(root, Binary) and root.op == ">>":
            targets.insert(0, root.right)
            root = root.left
        stream = self._stream(root)
        stores = []
        for target in targets:
            stores.append(self.store_expression(target, self.read_expression(stream, target))[0])
        return f"stream_after({stream}, {', '.join(stores)})", P.POSTFIX

    def read_expression(self, stream: str, target: Expr) -> str:
        """``extracted(stream, target, 'kind')``: the next value, or the one ``target`` holds
        where the stream has failed - C++ stores nothing through a failed extraction - of the
        class the target is, when that is one of the dialect's string classes, since an
        extraction alone gives the plain ``str`` a ``TString`` is not.
        """
        kind = self.typeof(target)
        name = kind.name if kind is not None else "double"
        read = f"extracted({stream}, {self.value(target)}, {name!r})"
        if kind is not None and not kind.pointer and name in active().string_classes:
            return f"{self.class_expr(kind.value())}({read})"
        return read

    def _stream(self, node: Expr) -> str:
        """The stream a read in an expression reads from, which the Python names twice."""
        if not isinstance(node, Name):
            why = "reading inside an expression from a stream that is not a variable"
            raise self.refuse(why, node)
        return self.value(node)

    def _find(self, func: Name, node: Call) -> Out | None:
        """``std::find(first, last, value)``: an iterator at the first match, or the end."""
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        return f"find_range({container}, {start}, {stop}, {self.value(node.args[2])})", P.POSTFIX

    def _unique(self, func: Name, node: Call) -> Out | None:
        """``std::unique(first, last)``: the runs cut to one each, an iterator at the new end."""
        if len(node.args) != 2:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        return f"unique_range({container}, {start}, {stop})", P.POSTFIX

    def _remove(self, func: Name, node: Call) -> Out | None:
        """``std::remove(first, last, value)``: what is kept moved down, an iterator at its end."""
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        return f"remove_range({container}, {start}, {stop}, {self.value(node.args[2])})", P.POSTFIX

    def _every(self, func: Name, node: Call) -> Out | None:
        """``std::all_of``, ``std::any_of`` and ``std::none_of`` over a container's range."""
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        return (f"every_range({container}, {start}, {stop}, {self.value(node.args[2])}, "
                f"{func.last!r})", P.POSTFIX)

    def _sorted_range(self, func: Name, node: Call) -> Out | None:
        """``std::lower_bound`` and ``std::binary_search`` over a range in order."""
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        helper = "binary_search_range" if func.last == "binary_search" else "lower_bound_range"
        return f"{helper}({container}, {start}, {stop}, {self.value(node.args[2])})", P.POSTFIX

    def _clamp(self, func: Name, node: Call) -> Out | None:
        """``std::clamp(value, low, high)``: the value kept between the two bounds."""
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        return f"clamp({self.arguments(node)})", P.POSTFIX

    def _fill(self, func: Name, node: Call) -> Out | None:
        """``std::fill(first, last, value)``: every slot of the range given the value."""
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        return f"fill_range({container}, {start}, {stop}, {self.value(node.args[2])})", P.POSTFIX

    def _find_if(self, func: Name, node: Call) -> Out | None:
        """``std::find_if(first, last, pred)`` over library iterators: what it finds, or None."""
        if len(node.args) != 3 or self._container_end(node.args[0]) is not None:
            why = "std::find_if over a container, whose iterator Python has none of"
            raise self.refuse(why, node)
        args = ", ".join(self.value(arg) for arg in node.args)
        return f"find_if({args})", P.POSTFIX

    def _sprintf_value(self, func: Name, node: Call) -> Out | None:
        """``sprintf(buf, ...)`` and ``snprintf(buf, n, ...)``: the buffer keeps the text.

        C writes the text into ``buf`` and answers how many characters the *format* makes,
        which ``snprintf`` keeps answering even when the buffer was too small to hold it - so
        the buffer is given the truncated text and the value is the whole one's length. A
        buffer that is not a plain variable of the program's (a caller's memory, or a cell) is
        refused rather than half-written.
        """
        wide = func.last == "snprintf"
        first = 2 if wide else 1
        if len(node.args) <= first:
            raise self.refuse(f"{func.last}() with fewer than {first + 1} arguments", node)
        symbol = self._text_buffer(node.args[0], func, node)
        whole = self.fresh("text")
        text = f"cformat({', '.join(self.value(one) for one in node.args[first:])})"
        self.assigned(symbol)
        written = (
            f"snprintf_text({whole}, {self.value(node.args[1])})" if wide else whole
        )  # fmt: skip
        return (
            f"(({whole} := {text}), ({symbol.py} := {written}), len({whole}))[-1]", P.POSTFIX
        )  # fmt: skip

    def _text_buffer(self, buffer: Expr, func: Name, node: Expr) -> Symbol:
        """The variable a C function writes text into - refused when it is not one."""
        symbol = self._writable(buffer)
        if symbol is None or symbol.cell:
            raise self.refuse(f"{func.last}() where its result is used and its buffer is not "
                              "a variable of this function's", node)
        return symbol

    def _text_into(self, func: Name, node: Call) -> Out | None:
        """C's writers into a character array: ``strcpy``, ``strncpy`` and ``strcat``.

        A ``char[]`` is Python text here, which no write reaches in place, so the variable is
        given the text the call leaves - the source's, its first ``n`` characters, or the two
        joined - and the call's value is that text, as ``strcpy`` answers its buffer.
        """
        counts = {"strcpy": 2, "strcat": 2, "strncpy": 3}
        if len(node.args) != counts[func.last]:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        symbol = self._text_buffer(node.args[0], func, node)
        source = f"cstr({self.value(node.args[1])})"
        self.assigned(symbol)
        if func.last == "strcat":
            source = f"cstr({symbol.py}) + {source}"
        extra = f", {self.value(node.args[2])}" if func.last == "strncpy" else ""
        return f"({symbol.py} := text_stored({symbol.py}, {source}{extra}))", P.POSTFIX

    def _memory(self, func: Name, node: Call) -> Out | None:
        """C's byte operations: ``memset``, ``memcpy`` and ``memmove`` over text or a container."""
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        target = node.args[0]
        typed = self.typeof(target)
        symbol = self._writable(target)
        if symbol is None:
            return self._memory_elsewhere(func, node, typed)
        if typed is not None and typed.scalar:
            raise self.refuse(f"{func.last}() into a number, which has no bytes to write", node)
        self.assigned(symbol)
        return self._memory_into(func, node, symbol, typed)

    def _writable(self, target: Expr) -> Symbol | None:
        """The variable ``target`` names, when it is one a C write may give its value back to."""
        symbol = self.symbol(target) if isinstance(target, Name) else None
        return None if symbol is None or symbol.kind == "param" else symbol

    def _memory_elsewhere(self, func: Name, node: Call, typed: Any) -> Out:
        """A ``memset`` over a container this translation holds - ``v.data()`` too, or a refusal."""
        owner = self._data_owner(node.args[0])
        if func.last == "memset" and owner is not None:
            return self._memory_call("memory_set", node, owner[0], owner[1]), P.POSTFIX
        if func.last != "memset" or not self._container_like(typed):
            raise self.refuse(f"{func.last}() into memory this translator does not own", node)
        target = self.value(node.args[0])
        return self._memory_call("memory_set", node, target, typed), P.POSTFIX

    def _written_through(
        self, known: Any, index: int, arg: Expr, given_back: list[str]
    ) -> str:
        """The argument for a parameter the known function writes through: a cell of the
        caller's variable, given back to it after the call.

        C++ binds a non-const reference to an lvalue only, so an expression that is no variable
        is refused with clang's sentence rather than silently written back nowhere.
        """
        variable = self.local_name(arg) if _lvalue(arg) else None
        if variable is None:
            raise self.refuse(
                f"binding a non-const reference of std::{known and ''}nothing to an rvalue", arg
            )
        held = self.fresh("ref")
        given_back.append(f"{variable} := {held}.value")
        return f"{held} := Cell({self.value(arg)})"

    def _data_owner(self, target: Expr) -> tuple[str, Any] | None:
        """``v.data()`` as ``(v, v's element type)``: the buffer a container hands out."""
        if not isinstance(target, Call) or target.args or not isinstance(target.func, Member):
            return None
        if target.func.name != "data":
            return None
        held = self.typeof(target.func.obj)
        return None if held is None or not held.args else (self.value(target.func.obj), held)

    def _memory_into(self, func: Name, node: Call, symbol: Symbol, typed: Any) -> Out:
        """A write into a variable of the program's, which the write's own value is given back to.

        A ``char[N]`` is text here when the program writes a string into it and an array of
        characters when it is read one at a time, so which of the two the runtime is handed is
        the runtime's question - and either answer is a new value the variable keeps.
        """
        helper = "memory_set" if func.last == "memset" else "memory_copied"
        written = self._memory_call(helper, node, symbol.py, typed)
        return f"({symbol.py} := {written})", P.POSTFIX

    def _memory_call(self, helper: str, node: Call, target: str, typed: Any) -> str:
        """``helper(target, ...)``: the call, its byte count turned into elements of ``typed``."""
        rest = ", ".join(self.value(arg) for arg in node.args[1:])
        return f"{helper}({target}, {rest}, {_element_size(typed)})"

    def _container_like(self, typed: Any) -> bool:
        """Is a type one whose elements a byte-wide write can reach: a container or an array?"""
        return typed is not None and (
            bool(typed.dims) or typed.name.split("::")[-1] in CONTAINER_NAMES)

    def _memory_compare(self, func: Name, node: Call) -> Out | None:
        """``memcmp(a, b, n)``: the byte difference of the first place the two differ."""
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        return f"memory_compare({self.arguments(node)})", P.POSTFIX

    def _unsupported(self, func: Name, node: Call) -> Out | None:
        raise self.refuse(f"{func.text}() where its result is used", node)

    def extreme_element(self, operand: Expr) -> str | None:
        func = operand.func if isinstance(operand, Call) else None
        if not isinstance(func, Name) or func.last not in EXTREMES or self.symbol(func):
            return None
        assert isinstance(operand, Call)
        if len(operand.args) != 2:
            raise self.refuse(f"std::{func.last} with a comparison of its own", operand)
        container, start, stop = self.iterator_range(operand.args[0], operand.args[1], operand)
        return f"{EXTREMES[func.last]}({container}[{start}:{'' if stop == 'None' else stop}])"

    def _sort(self, func: Name, node: Call) -> Out | None:
        helper = "sort_range" if func.last in ("sort", "stable_sort") else "reverse_range"
        if len(node.args) < 2:
            raise self.refuse(f"std::{func.last} without a range", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        extra = "".join(f", {self.value(arg)}" for arg in node.args[2:3])
        return f"{helper}({container}, {start}, {stop}{extra})", P.POSTFIX

    def _replace(self, func: Name, node: Call) -> Out | None:
        """``std::replace(first, last, old, new)``: every ``old`` in the range made ``new``.

        A container's range is written where it lies. A ``std::string`` is Python's
        ``str``, which no write reaches in place, so the variable keeps the text the call
        leaves - as it does for a ``strcpy`` into a ``char`` array - and the range has to
        be the whole of it.
        """
        if len(node.args) != 4:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        old, new = self._as_char(node.args[2]), self._as_char(node.args[3])
        owner = self._whole_string(node.args[0], node.args[1], node)
        if owner is not None:
            return f"({owner} := {owner}.replace({old}, {new}))", P.POSTFIX
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        return f"replace_range({container}, {start}, {stop}, {old}, {new})", P.POSTFIX

    def _as_char(self, expr: Expr) -> str:
        """A value of ``char`` type as the one-character string a ``str`` takes."""
        found = self.typeof(expr)
        if found is not None and found.is_char:
            return f"chr({self.value(expr)})"
        return self.value(expr)

    def _whole_string(self, first: Expr, last: Expr, node: Expr) -> str | None:
        """``s.begin(), s.end()`` of one string variable: its name, which keeps the text.

        Only the whole of a string can be replaced this way - the text the call leaves goes
        back into the variable - so any other range of one is refused rather than left to
        fail as a write into a ``str``.
        """
        own = self._string_owner(first)
        if own is None:
            return None
        text = self.value(own)
        if self._container_end(first) != (text, "0") or self._container_end(last) != (text, "None"):
            raise self.refuse("a range of a std::string that is not the whole of it", node)
        return text

    def _string_owner(self, first: Expr) -> Expr | None:
        """The ``std::string`` variable a ``.begin()`` is called on, when that is what it is.

        ``s.begin() + 1`` is still a place in ``s``, so the arithmetic is looked through.
        """
        while isinstance(first, Binary) and first.op in ("+", "-"):
            first = first.left
        if not isinstance(first, Call) or not isinstance(first.func, Member):
            return None
        own = first.func.obj
        return own if isinstance(own, Name) and self._own_string(own) else None

    def _own_string(self, expr: Expr) -> bool:
        """Does ``expr`` hold a ``std::string``, which Python's ``str`` stands for?"""
        kind = self.typeof(expr)
        return kind is not None and kind.is_string and not kind.pointer and not kind.dims

    def _sorted(self, func: Name, node: Call) -> Out | None:
        """``std::is_sorted(begin, end[, less])``: whether the range is in order, as C++ asks it
        - no element less than the one before it - which a range of this kit answers in one pass."""
        if len(node.args) not in (2, 3):
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        extra = "".join(f", {self.value(arg)}" for arg in node.args[2:3])
        return f"sorted_range({container}, {start}, {stop}{extra})", P.POSTFIX

    def _accumulate(self, func: Name, node: Call) -> Out | None:
        """``std::accumulate(first, last, init[, op])``: the sum, or the fold ``op`` makes."""
        if len(node.args) not in (3, 4):
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        stop_text = "" if stop == "None" else stop
        items = f"{container}[{start}:{stop_text}]"
        first = self.value(node.args[2])
        if len(node.args) == 4:
            return f"accumulate_op({items}, {first}, {self.value(node.args[3])})", P.POSTFIX
        return f"sum({items}, {first})", P.POSTFIX

    def _generate(self, func: Name, node: Call) -> Out | None:
        """``std::generate(first, last, gen)``: each slot given ``gen()``'s next value."""
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        return (f"generate_range({container}, {start}, {stop}, {self.value(node.args[2])})",
                P.POSTFIX)

    def _iota(self, func: Name, node: Call) -> Out | None:
        """``std::iota(first, last, value)``: the range filled with counting numbers."""
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        return (f"iota_range({container}, {start}, {stop}, {self.value(node.args[2])})",
                P.POSTFIX)

    def _count(self, func: Name, node: Call) -> Out | None:
        """``std::count`` and ``std::count_if``: how many of the range the value or the
        predicate takes."""
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        helper = "count_range" if func.last == "count" else "count_if_range"
        return f"{helper}({container}, {start}, {stop}, {self.value(node.args[2])})", P.POSTFIX

    def _transform_or_two(self, func: Name, node: Call) -> Out | None:
        """``std::transform(first, last, out, op)``, or its two-range form with five arguments."""
        if len(node.args) == 5:
            return self._transform_two(func, node)
        return self._transform_into(func, node)

    def _transform_into(self, func: Name, node: Call) -> Out | None:
        """``std::transform(first, last, out, op)`` where its value is asked for - an input the
        prompt catches - which is ``out``, written."""
        if len(node.args) != 4:
            raise self.refuse(f"std::{func.last} of two ranges into a third", node)
        return self._written_into(node, self.value(node.args[3])), P.POSTFIX

    def _copy_into(self, func: Name, node: Call) -> Out | None:
        """``std::copy(first, last, out)``, whose value is ``out`` as well."""
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} without a range and a place", node)
        return self._written_into(node, "None"), P.POSTFIX

    def _written_into(self, node: Call, op: str) -> str:
        """``transformed(...)``: the range written into ``out``, which is what it hands back."""
        source, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        target, at = self.destination(node.args[2], node)
        return f"transformed({source}, {start}, {stop}, {target}, {at}, {op})"

    def _for_each(self, func: Name, node: Call) -> Out | None:
        """``std::for_each(first, last, f)``: ``f`` of every element of the range."""
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        return (f"for_each_range({container}, {start}, {stop}, {self.value(node.args[2])})",
                P.POSTFIX)

    def _rotate(self, func: Name, node: Call) -> Out | None:
        return self._range_extra(func, node, "rotate_range")

    def _nth_element(self, func: Name, node: Call) -> Out | None:
        return self._range_extra(func, node, "nth_element_range")

    def _partial_sort(self, func: Name, node: Call) -> Out | None:
        return self._range_extra(func, node, "partial_sort_range")

    def _range_extra(self, func: Name, node: Call, helper: str) -> Out | None:
        """``std::rotate(first, middle, last)`` and its kin: the range, then the place named.

        The place is the container and an index - ``v.begin() + 2`` is ``v`` and ``2`` -
        and the helper moves the elements between the range's ends about it.
        """
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[2], node)
        other, at = self._iterator(node.args[1], node, "begin")
        if other != container:
            raise self.refuse(f"a {func.last} place that is not in the range it moves", node)
        return f"{helper}({container}, {start}, {stop}, {at})", P.POSTFIX

    def _extreme(self, func: Name, node: Call) -> Out | None:
        """``std::max_element`` / ``std::min_element``: an iterator at the first extreme."""
        if len(node.args) != 2:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        greater = "True" if func.last == "max_element" else "False"
        return f"extreme_range({container}, {start}, {stop}, {greater})", P.POSTFIX

    def _inner_product(self, func: Name, node: Call) -> Out | None:
        """``std::inner_product(a, b, c, init)``: the init plus each pair's product."""
        if len(node.args) != 4:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        other, _ = self._iterator(node.args[2], node, "begin")
        return (f"inner_product_range({container}, {start}, {stop}, {other}, "
                f"{self.value(node.args[3])})", P.POSTFIX)

    def iterator_range(self, first: Expr, last: Expr, node: Expr) -> tuple[str, str, str]:
        """``v.begin(), v.end()`` or ``a, a + n``: the container, start and stop they mean."""
        container, start = self._iterator(first, node, "begin")
        other, stop = self._iterator(last, node, "end")
        if other != container:
            raise self.refuse("a range whose two ends are in different containers", node)
        return container, start, stop

    def _iterator(self, it: Expr, node: Expr, end: str) -> tuple[str, str]:
        ends = self._container_end(it)
        if ends is not None:
            return ends
        if isinstance(it, Binary) and it.op == "+":
            base, start = self._iterator(it.left, node, end)
            moved = self.value(it.right)
            return base, moved if start == "0" else f"{start} + {moved}"
        addressed = self._element_pointer(it)
        if addressed is not None:
            return addressed
        found = self.typeof(it)
        if found is not None and (found.is_array or found.is_pointer) and _addressable(it):
            return self.value(it), "0"
        raise self.refuse("an iterator this translator cannot follow back to its container", node)

    def _element_pointer(self, it: Expr) -> tuple[str, str] | None:
        """``&v[i]`` and ``&v.front()`` as the range end they are: the vector, and the offset.

        C++ hands an algorithm the pointer into the vector's own buffer, and the
        algorithm writes back through it, so the range names the vector and an
        index rather than a copy of the elements from there on.
        """
        if not isinstance(it, Unary) or it.op != "&":
            return None
        target = it.operand
        if isinstance(target, Index):
            return self.value(target.obj), self.value(target.index)
        if isinstance(target, Call) and isinstance(target.func, Member):
            return self._element_call_end(target)
        return None

    def _element_call_end(self, call: Call) -> tuple[str, str] | None:
        """``&v.front()`` as ``(v, 0)`` and ``&v.at(i)`` as ``(v, i)``."""
        assert isinstance(call.func, Member)
        first = self.value(call.func.obj)
        if call.func.name == "front" and not call.args:
            return first, "0"
        if call.func.name == "at" and len(call.args) == 1:
            return first, self.value(call.args[0])
        return None

    def _named_symbol_call(self, func: Name, node: Call, symbol: Symbol) -> str:
        """A call of a name the program declared: a member function named through its class is
        called on the object C++ gives it implicitly, ``Base::Init()`` in a method being
        ``Base.Init(self)``, because the plain function is bound to nothing."""
        own = ["self"] if symbol.kind == "member" else []
        given = [*own, self.arguments(node), self._template_values(func, symbol)]
        return f"{self.use(symbol)[0]}({', '.join(filter(None, given))})"

    def _own_member_call(self, func: Name, node: Call) -> str | None:
        """``size()`` in a method of a class derived from a standard container: the object's own
        member, which C++ finds in the class before the namespace."""
        if not self.is_sequence_member(func):
            return None
        return f"getattr(self, {func.last!r})({self.arguments(node)})"

    def _rest_of_a_stream(self, ctype: CType, node: Expr) -> str | None:
        """``s = std::string(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>())``:
        the rest of the stream, which is what the two iterators mean."""
        if ctype.pointer or not ctype.is_string or not isinstance(node, Call) or not node.args:
            return None
        from .emit_vars import _streambuf

        stream = _streambuf(node.args[0])
        return None if stream is None else f"stream_rest({self.value(stream)})"

    def destination(self, out: Expr, expr: Call) -> tuple[str, str]:
        """Where ``std::copy`` and ``std::transform`` write: a container or array, or an iterator
        into one, and the index it starts at."""
        if isinstance(out, Binary) and out.op == "+":
            target, at = self.destination(out.left, expr)
            offset = self.value(out.right)
            return target, offset if at == "0" else f"{at} + {offset}"
        if self._container_end(out) is None and self.typeof(out) is None:
            # A library's ``data()`` and the like: an array, written from its start.
            return self.value(out), "0"
        return self._iterator(out, expr, "begin")

    def _container_end(self, it: Expr) -> tuple[str, str] | None:
        """``v.begin()`` as ``(v, 0)`` and ``v.end()`` as ``(v, None)``: where a range starts."""
        if not isinstance(it, Call) or it.args or not isinstance(it.func, Member):
            return None
        position = ITERATOR_ENDS.get(it.func.name)
        return (self.value(it.func.obj), position) if position is not None else None


    def _two_ranges(self, node: Call) -> tuple[str, str, str, str, str, str]:
        """``(a, a_start, a_stop, b, b_start, b_stop)``: the two iterator pairs of a call."""
        first = self.iterator_range(node.args[0], node.args[1], node)
        second = self.iterator_range(node.args[2], node.args[3], node)
        return (*first, *second)

    def _merge_into(self, func: Name, node: Call) -> Out | None:
        """``std::merge(a1, a2, b1, b2, out[, less])``: the two ranges merged through ``out``."""
        if len(node.args) not in (5, 6):
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        left = self.iterator_range(node.args[0], node.args[1], node)
        right = self.iterator_range(node.args[2], node.args[3], node)
        target, at = self.destination(node.args[4], node)
        extra = "".join(f", {self.value(arg)}" for arg in node.args[5:6])
        return (f"merged_range({', '.join((*left, *right, target, at))}{extra})", P.POSTFIX)

    def _set_into(self, func: Name, node: Call) -> Out | None:
        """``std::set_union`` and its kin: two sorted ranges combined through ``out``.

        Which of them is the one the others are read into as an operation: the standard's five
        take the same arguments and differ in the answer, which ``which`` names.
        """
        if len(node.args) not in (5, 6):
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        left = self.iterator_range(node.args[0], node.args[1], node)
        right = self.iterator_range(node.args[2], node.args[3], node)
        target, at = self.destination(node.args[4], node)
        which = func.last.removeprefix("set_")
        extra = "".join(f", {self.value(arg)}" for arg in node.args[5:6])
        return (f"set_range({', '.join((*left, *right, target, at))}, {which!r}{extra})",
                P.POSTFIX)

    def _includes(self, func: Name, node: Call) -> Out | None:
        """``std::includes(a1, a2, b1, b2[, less])``: does the first range hold the second?"""
        if len(node.args) not in (4, 5):
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        extra = "".join(f", {self.value(arg)}" for arg in node.args[4:5])
        return f"includes_range({', '.join(self._two_ranges(node))}{extra})", P.POSTFIX

    def _partition(self, func: Name, node: Call) -> Out | None:
        """``std::partition`` and ``std::stable_partition``: an iterator at the split."""
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        return (f"partition_range({container}, {start}, {stop}, {self.value(node.args[2])})",
                P.POSTFIX)

    def _partition_query(self, func: Name, node: Call) -> Out | None:
        """``std::is_partitioned`` and ``std::partition_point``: the question, and the place."""
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        helper = "partition_point_range" if func.last == "partition_point" else \
            "is_partitioned_range"  # fmt: skip
        return (f"{helper}({container}, {start}, {stop}, {self.value(node.args[2])})", P.POSTFIX)

    def _heap(self, func: Name, node: Call) -> Out | None:
        """``std::make_heap`` and the rest of the heap operations: the range, then a comparator."""
        if len(node.args) not in (2, 3):
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        extra = "".join(f", {self.value(arg)}" for arg in node.args[2:3])
        helper = "is_heap_until_range" if func.last == "is_heap_until" else f"{func.last}_range"
        return f"{helper}({container}, {start}, {stop}{extra})", P.POSTFIX

    def _minmax_element(self, func: Name, node: Call) -> Out | None:
        """``std::minmax_element(begin, end)``: the two iterators, as a pair."""
        if len(node.args) not in (2, 3):
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        extra = "".join(f", {self.value(arg)}" for arg in node.args[2:3])
        return f"minmax_element_range({container}, {start}, {stop}{extra})", P.POSTFIX

    def _minmax(self, func: Name, node: Call) -> Out | None:
        """``std::minmax(a, b)`` of two values, or ``std::minmax({...})`` of a braced range."""
        if len(node.args) == 2:
            return f"minmax_value({self.arguments(node)})", P.POSTFIX
        if len(node.args) == 1:
            return f"minmax_range({self.value(node.args[0])}, 0, None)", P.POSTFIX
        raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)

    def _lexicographical(self, func: Name, node: Call) -> Out | None:
        """``std::lexicographical_compare(a1, a2, b1, b2[, less])``: is the first before?"""
        if len(node.args) not in (4, 5):
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        extra = "".join(f", {self.value(arg)}" for arg in node.args[4:5])
        return f"lexicographical_range({', '.join(self._two_ranges(node))}{extra})", P.POSTFIX

    def _equal(self, func: Name, node: Call) -> Out | None:
        """``std::equal(a1, a2, b1[, b2][, pred])``: the two ranges equal, as C++ asks it."""
        if len(node.args) < 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        left = self.iterator_range(node.args[0], node.args[1], node)
        three = len(node.args) == 3
        if three or (len(node.args) == 4 and self._container_end(node.args[3]) is None):
            other, at = self._iterator(node.args[2], node, "begin")
            width = f"len({left[0]}[{left[1]}:{'None' if left[2] == 'None' else left[2]}])"
            right = (other, at, f"{at} + {width}")
            predicate = "".join(f", {self.value(arg)}" for arg in node.args[3:4])
        else:
            right = self.iterator_range(node.args[2], node.args[3], node)
            predicate = "".join(f", {self.value(arg)}" for arg in node.args[4:5])
        return (f"equal_values({', '.join((*left, *right))}{predicate})", P.POSTFIX)

    def _mismatch(self, func: Name, node: Call) -> Out | None:
        """``std::mismatch(a1, a2, b1[, b2][, pred])``: where the two ranges first differ."""
        if len(node.args) < 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        left = self.iterator_range(node.args[0], node.args[1], node)
        if len(node.args) == 3:
            other, at = self._iterator(node.args[2], node, "begin")
            right, predicate = (other, at, "None"), ""
        else:
            right = self.iterator_range(node.args[2], node.args[3], node)
            predicate = "".join(f", {self.value(arg)}" for arg in node.args[4:5])
        return (f"mismatch_range({', '.join((*left, *right))}{predicate})", P.POSTFIX)

    def _two_range_find(self, func: Name, node: Call) -> Out | None:
        """``std::find_first_of``, ``std::search`` and ``std::find_end``: where the second is."""
        if len(node.args) not in (4, 5):
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        helper = func.last.replace("_of", "_of_range").replace("search", "search_range")
        helper = "find_end_range" if func.last == "find_end" else helper
        helper = "find_first_of_range" if func.last == "find_first_of" else helper
        extra = "".join(f", {self.value(arg)}" for arg in node.args[4:5])
        return f"{helper}({', '.join(self._two_ranges(node))}{extra})", P.POSTFIX

    def _adjacent_find(self, func: Name, node: Call) -> Out | None:
        """``std::adjacent_find(begin, end[, pred])``: the first element matching the next."""
        if len(node.args) not in (2, 3):
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        extra = "".join(f", {self.value(arg)}" for arg in node.args[2:3])
        return f"adjacent_find_range({container}, {start}, {stop}{extra})", P.POSTFIX

    def _into_out(self, func: Name, node: Call) -> Out | None:
        """``std::unique_copy``, ``std::copy_if``, ``std::move``, ``std::remove_copy_if``: the
        source range, the place written, and the predicate or comparator of the ones that take
        one."""
        wanted = {"unique_copy": (3, 4), "copy_if": (4, 4), "move": (3, 3)}  # fmt: skip
        low, high = wanted[func.last]
        if func.last == "move" and len(node.args) == 1:
            return None  # ``std::move(x)`` is the cast: the object itself, which hands it on
        if not low <= len(node.args) <= high:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        target, at = self.destination(node.args[2], node)
        helper = {"unique_copy": "unique_copy_range", "copy_if": "copy_if_range",
                  "move": "move_range"}[func.last]  # fmt: skip
        predicate = "".join(f", {self.value(arg)}" for arg in node.args[3:4])
        return f"{helper}({container}, {start}, {stop}, {target}, {at}{predicate})", P.POSTFIX

    def _replace_if(self, func: Name, node: Call) -> Out | None:
        """``std::replace_if(begin, end, pred, value)``: every element the predicate takes."""
        if len(node.args) != 4:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        return (f"replace_if_range({container}, {start}, {stop}, {self.value(node.args[2])}, "
                f"{self.value(node.args[3])})", P.POSTFIX)  # fmt: skip

    def _swap_ranges(self, func: Name, node: Call) -> Out | None:
        """``std::swap_ranges(a1, a2, b1)``: each element of the first swapped with the second's."""
        if len(node.args) != 3:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        other, at = self._iterator(node.args[2], node, "begin")
        return f"swap_ranges_range({container}, {start}, {stop}, {other}, {at})", P.POSTFIX

    def _transform_two(self, func: Name, node: Call) -> Out | None:
        """``std::transform(a1, a2, b1, out, op)``: one value from a pair of the two ranges."""
        left = self.iterator_range(node.args[0], node.args[1], node)
        other, at = self._iterator(node.args[2], node, "begin")
        target, written = self.destination(node.args[3], node)
        return (f"transform_binary_range({', '.join((*left, other, at, target, written))}, "
                f"{self.value(node.args[4])})", P.POSTFIX)  # fmt: skip

    def _scan(self, func: Name, node: Call) -> Out | None:
        """``std::partial_sum`` and its kin: the range read into ``out`` as a running total."""
        if len(node.args) not in (3, 4, 5):
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        target, at = self.destination(node.args[2], node)
        rest = ", ".join(self.value(arg) for arg in node.args[3:])
        helper = f"{func.last}_range"
        extra = f", {rest}" if rest else ""
        return f"{helper}({container}, {start}, {stop}, {target}, {at}{extra})", P.POSTFIX

    def _number_theory(self, func: Name, node: Call) -> Out | None:
        """``std::gcd``, ``std::lcm`` and ``std::midpoint``: two numbers, one answer."""
        if len(node.args) != 2:
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        helper = {"gcd": "greatest_common_divisor", "lcm": "least_common_multiple"}.get(
            func.last, func.last)  # fmt: skip
        return f"{helper}({self.arguments(node)})", P.POSTFIX

    def _bound(self, func: Name, node: Call) -> Out | None:
        """``std::lower_bound``, ``upper_bound`` and ``equal_range``, with a comparator."""
        if len(node.args) not in (3, 4):
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        container, start, stop = self.iterator_range(node.args[0], node.args[1], node)
        extra = "".join(f", {self.value(arg)}" for arg in node.args[3:4])
        helper = {"lower_bound": "lower_bound_place", "upper_bound": "upper_bound_place"}.get(
            func.last, "equal_bounds")  # fmt: skip
        return (f"{helper}({container}, {start}, {stop}, {self.value(node.args[2])}{extra})",
                P.POSTFIX)

    def _iterator_step(self, func: Name, node: Call) -> Out | None:
        """``std::next``, ``std::prev``, ``std::distance`` and ``std::advance``.

        An iterator here is the container and the place in it, so moving one is adding to it:
        ``std::next(it)`` is ``it + 1``, ``std::distance(a, b)`` is ``b - a``, and
        ``std::advance(it, n)`` writes ``it += n`` back into the variable it was given.
        """
        if not node.args:
            return None  # a function of the program's named ``next``: the library's own call
        if func.last == "advance":
            if len(node.args) != 2:
                raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
            moved = f"{self.value(node.args[0])} + {self.value(node.args[1])}"
            return self.store_expression(node.args[0], moved)[0], P.POSTFIX
        if func.last == "distance":
            if len(node.args) != 2:
                raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
            return f"({self.value(node.args[1])} - {self.value(node.args[0])})", P.POSTFIX
        if len(node.args) not in (1, 2):
            raise self.refuse(f"std::{func.last} with {len(node.args)} arguments", node)
        step = self.value(node.args[1]) if len(node.args) == 2 else "1"
        sign = "-" if func.last == "prev" else "+"
        return f"({self.value(node.args[0])} {sign} {step})", P.POSTFIX

    _LIBRARY: ClassVar[dict[str, Callable[[CallEmitter, Name, Call], Out | None]]] = {
        "unique_ptr": _smart,
        "shared_ptr": _smart,
        "make_unique": _make,
        "make_shared": _make,
        "exit": _exit,
        "abort": _exit,
        "sort": _sort,
        "stable_sort": _sort,
        "reverse": _sort,
        "reverse_copy": _sort,
        "count": _count,
        "count_if": _count,
        "for_each": _for_each,
        "transform": _transform_or_two,
        "copy": _copy_into,
        "find": _find,
        "unique": _unique,
        "fill": _fill,
        "clamp": _clamp,
        "lower_bound": _bound,
        "binary_search": _sorted_range,
        "remove": _remove,
        "all_of": _every,
        "any_of": _every,
        "none_of": _every,
        "rotate": _rotate,
        "nth_element": _nth_element,
        "partial_sort": _partial_sort,
        "min_element": _extreme,
        "max_element": _extreme,
        "inner_product": _inner_product,
        "replace": _replace,
        "accumulate": _accumulate,
        "generate": _generate,
        "iota": _iota,
        "is_sorted": _sorted,
        "sprintf": _sprintf_value,
        "snprintf": _sprintf_value,
        "strcpy": _text_into,
        "strncpy": _text_into,
        "strcat": _text_into,
        "memset": _memory,
        "memcpy": _memory,
        "memmove": _memory,
        "memcmp": _memory_compare,
        "swap": _unsupported,
        "find_if": _find_if,
        "getline": _getline_value,
        "upper_bound": _bound,
        "equal_range": _bound,
        "merge": _merge_into,
        "set_union": _set_into,
        "set_intersection": _set_into,
        "set_difference": _set_into,
        "set_symmetric_difference": _set_into,
        "includes": _includes,
        "partition": _partition,
        "stable_partition": _partition,
        "is_partitioned": _partition_query,
        "partition_point": _partition_query,
        "make_heap": _heap,
        "push_heap": _heap,
        "pop_heap": _heap,
        "sort_heap": _heap,
        "is_heap": _heap,
        "is_heap_until": _heap,
        "minmax_element": _minmax_element,
        "minmax": _minmax,
        "lexicographical_compare": _lexicographical,
        "equal": _equal,
        "mismatch": _mismatch,
        "find_first_of": _two_range_find,
        "search": _two_range_find,
        "find_end": _two_range_find,
        "adjacent_find": _adjacent_find,
        "unique_copy": _into_out,
        "copy_if": _into_out,
        "move": _into_out,
        "remove_copy_if": _unsupported,
        "replace_if": _replace_if,
        "swap_ranges": _swap_ranges,
        "partial_sum": _scan,
        "adjacent_difference": _scan,
        "exclusive_scan": _scan,
        "inclusive_scan": _scan,
        "gcd": _number_theory,
        "lcm": _number_theory,
        "midpoint": _number_theory,
        "next": _iterator_step,
        "prev": _iterator_step,
        "advance": _iterator_step,
        "distance": _iterator_step,
    }

    # -- methods -----------------------------------------------------------------

    def method_call(self, func: Member, node: Call) -> Out:
        if node is self.vector_draw:  # the draw a fill loop takes all at once (see counted)
            given = ", ".join(filter(None, (self.arguments(node), f"n={self.vector_count}")))
            return f"{self.value(func)}({given})", P.POSTFIX
        owner = self.typeof(func.obj)
        braced = self._braced_element_call(owner, func, node)
        if braced is not None:
            return braced, P.POSTFIX
        instance = self.method_instance(owner, func, node)
        if instance is not None:
            return f"{instance}({self.value(func.obj)}, {self.arguments(node)})", P.POSTFIX
        special = (
            self._typed_method(owner, func, node)
            if owner is not None
            else self._untyped_method(func, node)
        )
        if special is not None:
            return special
        return f"{self.value(func)}({self.arguments(node)})", P.POSTFIX

    def _braced_element_call(self, owner: CType | None, func: Member, node: Call) -> str | None:
        """``v.push_back({1, 2})``: the brace built as the container's element type builds it.

        The element a brace adds is the class the container holds - a program's ``Point``, a
        ``pair`` - constructed from the brace's values, which a bare Python list would not be.
        """
        if owner is None or owner.pointer or owner.dims or not owner.args:
            return None
        at = BRACED_ELEMENT_ARGUMENTS.get(func.name)
        if at is None or len(node.args) <= at or not isinstance(node.args[at], InitList):
            return None
        given = [
            self._braced_element(arg, owner) if index == at else self.value(arg)
            for index, arg in enumerate(node.args)
        ]
        return f"{self.value(func)}({', '.join(given)})"

    def _untyped_method(self, func: Member, node: Call) -> Out | None:
        """A method of an object whose type is not known, that only one kind of object has."""
        if node.args or func.arrow:
            return None
        if func.name == "c_str":
            # Only a std::string has c_str(), and a std::string is a str here, whoever made it.
            return f"cstr({self.value(func.obj)})", P.POSTFIX
        if func.name in ("release", "get"):
            # A unique_ptr's: what it holds, unless the object has a method of its own by name.
            return f"pointee({self.value(func.obj)}, {func.name!r})", P.POSTFIX
        if func.name in ("empty", "size", "length"):
            # A std::string or container a library handed back is a str or a list here.
            return f"std_member({self.value(func.obj)}, {func.name!r})", P.POSTFIX
        return None

    def _typed_method(self, owner: CType, func: Member, node: Call) -> Out | None:
        """A member of a string, a smart pointer or an exception, rewritten as Python's."""
        if owner.is_string and not owner.dims:
            return self._string_method(func, node)
        if owner.is_smart and not func.arrow:
            return self._smart_method(func, node)
        if func.name == "what" and "exception" in owner.name:
            return f"str({self.value(func.obj)})", P.POSTFIX
        return None

    def _string_method(self, func: Member, node: Call) -> Out:
        obj = self.value(func.obj)
        args = [self.value(arg) for arg in node.args]
        changed = _changed_string(
            func.name, obj, args, lambda why: self.refuse(f"std::string::{func.name}() {why}", node)
        )
        if changed is not None:
            return changed, P.POSTFIX
        rewrite = STRING_METHODS.get(func.name) or active().string_methods.get(func.name)
        if rewrite is None:
            raise self.refuse(f"std::string::{func.name}()", node)
        return rewrite(obj, args), P.POSTFIX

    def _smart_method(self, func: Member, node: Call) -> Out:
        """``p.reset()``, ``p.use_count()`` and the rest, through the runtime's helpers."""
        if func.name in ("get", "release", "operator->"):
            return self.expr(func.obj)
        if func.name == "use_count" and not node.args:
            return f"use_count({self.value(func.obj)})", P.POSTFIX
        # ``p.reset()`` answers nothing, so it is a statement's business, not a value's.
        raise self.refuse(f"the smart pointer's {func.name}() where its result is used", node)

    # -- assigning through a returned reference ------------------------------------

    def call_assignment(self, node: Assign, result: bool = True) -> str:
        """``f(i) = v``: what the call returns a reference to, written through the runtime."""
        target = node.target
        assert isinstance(target, Call)
        if node.op != "=" and not all(_plain(arg) for arg in target.args):
            return self._compound_call(node, target, result)
        value = self.assigned_value(node)
        func = target.func
        args = _tuple([self.value(arg) for arg in target.args])
        if isinstance(func, Member):
            return self._method_assignment(func, target, args, value)
        self._own_reference(func, "its operator()", node)
        if isinstance(func, Name) and self._names_class(func):
            # ``Column(a, 0) = 1.0``: a temporary built, and assigned into.
            return f"assign_into({self.value(target)}, {value})"
        return f"assign_call({self.at(func, P.POSTFIX)}, {args}, {value})"

    def _compound_call(self, node: Assign, target: Call, result: bool) -> str:
        """``v(v.GetUpb()) += 1``: the call's arguments evaluated once, not once to read and
        again to write - through a reference to what it returns, which the runtime reads and
        writes back. The right side goes first, as C++17 sequences ``E1 op= E2``."""
        reference = self._call_reference(target, node)
        return self.assigned_reference(node, reference) + (".value" if result else "")

    def _call_reference(self, target: Call, node: Assign) -> str:
        """What reads and writes, as ``.value``, the reference ``target`` returns."""
        func = target.func
        args = _tuple([self.value(arg) for arg in target.args])
        if isinstance(func, Member):
            self._own_reference(func.obj, f"its method {func.name}", target)
            obj = self.value(func.obj)
            if self._element_method(func, target):
                return f"ItemRef({obj}, {self.value(target.args[0])})"
            return f"CallRef({obj}, {args}, {func.name!r})"
        self._own_reference(func, "its operator()", node)
        if isinstance(func, Name) and self._names_class(func):
            return f"HeldRef({self.value(target)})"
        return f"CallRef({self.at(func, P.POSTFIX)}, {args})"

    def _method_assignment(self, func: Member, target: Call, args: str, value: str) -> str:
        """``obj.m(args) = v``: an element for ``at``, else through the runtime's ``Set``/copy."""
        self._own_reference(func.obj, f"its method {func.name}", target)
        obj = self.value(func.obj)
        if self._element_method(func, target):
            return f"set_item({obj}, {self.value(target.args[0])}, {value})"
        return f"assign_method({obj}, {func.name!r}, {args}, {value})"

    def _element_method(self, func: Member, target: Call) -> bool:
        """``v.at(i)`` or a reader's ``At(i)``: an element of the object, stored as one."""
        reader = self.reader_method(func, "array")
        at_reader = func.name == "At" and reader is not None and reader.scalar
        return (func.name == "at" or at_reader) and len(target.args) == 1

    def _names_class(self, func: Name) -> bool:
        symbol = self.symbol(func)
        if symbol is not None:
            return symbol.kind == "class"
        return looks_like_type(func.parts, set(self.program.classes))

    def _own_reference(self, obj: Expr, what: str, node: Expr) -> None:
        """Refuse a reference one of the macro's own classes returns: Python returns a value."""
        found = self.typeof(obj)
        if found is not None and found.name in self.program.classes:
            why = f"assigning to what the macro's class {found.name} returns from {what}"
            raise self.refuse(why, node)

    # -- converting stores ---------------------------------------------------------

    def store(self, ctype: CType | None, node: Expr) -> str:
        """``node`` as stored into a ``ctype``: converted as C converts on assignment."""
        if ctype is None or ctype.is_array:
            return self.value(node)
        if isinstance(node, InitList) and node.ctype is None and ctype.scalar:
            return self.store(ctype, node.items[0]) if node.items else zero(ctype)
        if ctype.scalar:
            return self._arithmetic_store(ctype, node)
        return self._object_store(ctype, node)

    def _object_store(self, ctype: CType, node: Expr) -> str:
        """``node`` stored into an object: a string class made of a C string, built to be
        converted, copied - which Python would otherwise share - or shared as it is; a pointer
        to an object set to ``0`` is null, which ``if (p)`` then finds it to be."""
        built = self._built_from(ctype, node)
        if built is not None:
            return built
        if self._shared_copy(ctype, node):
            return f"alias({self.value(node)})"
        if self._copied(ctype, node):
            # ``C b = a`` calls C's copy constructor where the class declares one, and is a
            # member-wise copy - what ``value_copy`` does - where it does not.
            return self._copy_of(ctype, node)
        if ctype.is_object_pointer and isinstance(node, Name) and self.symbol(node) is None:
            # ``TDirectory *d = gDirectory;``: the pointer as it is now, not a library global
            # that follows what is current.
            return f"pointer_now({self.value(node)})"
        return self.value(node)

    def _shared_copy(self, ctype: CType, node: Expr) -> bool:
        """Is ``q = p`` of two ``shared_ptr``s one more owner of the *same* object?

        A copy of a shared pointer shares what it points at - that is what the
        ``shared`` in its name means - so the count grows rather than a second
        object being made, which ``value_copy`` would do.
        """
        if not ctype.is_smart or ctype.name.split("::")[-1] != "shared_ptr":
            return False
        if not isinstance(node, (Name, Index, Member)):
            return False  # a call builds the pointer - ``make_shared`` - it does not copy one
        source = self.typeof(node)
        return source is not None and source.is_smart and not source.pointer

    def _built_from(self, ctype: CType, node: Expr) -> str | None:
        """``node`` as the object ``ctype`` builds of it, or ``None`` when it builds none."""
        if ctype.pointer and _is_null(node):
            # ``char *p = 0`` is the null pointer as much as ``TObject *o = 0`` is: ROOT's own
            # MainEvent.C leaves an unused argument null and asks ``if (arg)`` before using it.
            return "None"
        if self._made_string(ctype, node):
            return f"{self.host_name(ctype.name.split('::'))}({self.value(node)})"
        if self._converted_from_pointer(ctype, node) or self._converted_from_class(ctype, node):
            return f"{self.class_expr(ctype)}({self.value(node)})"
        return None

    def _made_string(self, ctype: CType, node: Expr) -> bool:
        """Is a C string stored into one of the dialect's string classes - ``TString s;
        s = "a"`` - which builds one of the class rather than make the variable a ``str``?"""
        if ctype.pointer or ctype.name not in active().string_classes:
            return False
        found = self.typeof(node)
        return found is not None and found.is_string

    def _converted_from_pointer(self, ctype: CType, node: Expr) -> bool:
        """Is ``T x = p`` - or ``x = p`` - an object built from a pointer by ``T``'s converting
        constructor or assignment? A pointer can be nothing else to an object held by value."""
        if _not_by_value(ctype):
            return False
        found = self.typeof(node)
        return found is not None and found.is_object_pointer and not found.is_smart

    def _converted_from_class(self, ctype: CType, node: Expr) -> bool:
        """Is ``T x = v`` a ``T`` built out of a class that is neither ``T`` nor one of its bases?

        C++ copy-initialisation of a ``T`` from another class type is ``T``'s converting
        constructor - ``TMatrixD m = THaarMatrixD(order)``, which forces the lazy matrix into
        the one built here - or no C++ at all, so building the ``T`` is what the macro meant;
        sharing the object, which Python would do, is neither.
        """
        if _not_by_value(ctype):
            return False
        found = self.typeof(node)
        if found is None or found.pointer or not found.is_class:
            return False
        return not self._same_class(ctype, found)

    def _same_class(self, ctype: CType, found: CType) -> bool:
        """Is ``found`` the class ``ctype`` names, or one the program derives from it?

        The walk goes up ``found``'s first bases, which ends because C++ has no cycle of them.
        """
        tail = ctype.name.split("::")[-1]
        name: str | None = found.name
        while name is not None:
            if name.split("::")[-1] == tail:
                return True
            name = self._first_base(name)
        return False

    def _first_base(self, name: str) -> str | None:
        """The class ``name``'s first base, or ``None`` when the program declares none."""
        info = self.program.classes.get(name.split("::")[-1])
        bases = [base.ctype.name for base in info.decl.bases] if info is not None else []
        return bases[0] if bases else None

    def _copy_of(self, ctype: CType, node: Expr) -> str:
        """``node`` copied into a new ``ctype``: by its copy constructor if it declares one."""
        info = self.program.classes.get(ctype.name)
        found = info.methods.get(info.name, []) if info is not None else []
        if any(_copies(func, ctype.name) for func in found):
            return f"{self.class_expr(ctype)}({self.value(node)})"
        return f"value_copy({self.value(node)})"

    def _copied(self, ctype: CType, node: Expr) -> bool:
        """Is ``T b = a`` a copy of an object - which Python would otherwise share, not copy?"""
        return _copy_store(ctype, node, self.typeof(node))

    def _arithmetic_store(self, ctype: CType, node: Expr) -> str:
        source = self.typeof(node)
        if ctype.is_bool:
            return self._bool_store(source, node)
        if ctype.integral:
            return self._integral_store(ctype, source, node)
        if ctype.name == "float":
            value = f"char_code({self.value(node)})" if self.text_char(node) else self.value(node)
            return value if self.single(node) else f"f32({value})"
        return self._double_store(source, node)

    def _bool_store(self, source: CType | None, node: Expr) -> str:
        if source is not None and source.is_bool:
            return self.value(node)
        return f"bool({self.condition(node)})"

    def _double_store(self, source: CType | None, node: Expr) -> str:
        if isinstance(node, Literal) and node.kind in ("int", "char"):
            return repr(float(node.value))
        if self.text_char(node):
            return f"float(char_code({self.value(node)}))"
        if source is not None and (source.integral or self._converts(source)):
            return f"float({self.value(node)})"
        return self.value(node)

    def _converts(self, source: CType) -> bool:
        """Is ``source`` a class of the program's that converts itself to a number?"""
        info = self.program.classes.get(source.name) if not source.pointer else None
        return info is not None and any(conversion(name) for name in info.methods)

    def _integral_store(self, ctype: CType, source: CType | None, node: Expr) -> str:
        text = self._integral_text(node, ctype)
        if source is not None and source.name == ctype.name and source.scalar:
            return text
        if isinstance(node, Literal) and node.kind in ("int", "char", "bool"):
            return str(_wrapped(int(node.value), ctype))
        wrap = WRAPS.get(ctype.name)
        if wrap is not None:
            return f"{wrap}({text})"
        return text if _plain_integer(source) else f"int({text})"

    def _integral_text(self, node: Expr, ctype: CType) -> str:
        """``node`` as an integer: a ``vector<char>``'s element - the character PyROOT hands
        out - read as its number, unless the target is itself a ``char``."""
        text = self.value(node)
        if self.text_char(node) and not ctype.is_char:
            return f"char_code({text})"
        return text


def _plain_integer(source: CType | None) -> bool:
    return source is not None and source.integral and not source.is_bool


def _wrapped(value: int, ctype: CType) -> int:
    wrap = WRAPS.get(ctype.name)
    return value if wrap is None else wrap_value(value, wrap)


def _runtime_method(name: str) -> Callable[[str, list[str]], str]:
    """A string member the runtime has a function of the same name for, the string first."""
    return lambda obj, args: f"{name}({', '.join([obj, *args])})"


#: ``std::string``'s members, as the Python over a ``str`` that does what each does.
def _addressable(node: Expr) -> bool:
    """Is the address of this expression the address of something that exists - a name, an
    element, a member, or what a pointer points at? ``&v.size()`` takes the address of a
    temporary, which C++ refuses, so it names no range."""
    if isinstance(node, Unary):
        return node.op == "*" or (node.op == "&" and _addressable(node.operand))
    return isinstance(node, (Name, Member, Index))


def _changed_string(
    name: str, obj: str, args: list[str], refuse: Callable[[str], Any]
) -> str | None:
    """A mutating ``std::string`` member asked for its value, as a walrus that hands the new
    text back - the reference to ``s`` C++ answers - or ``None`` for the shapes this does not
    write. The members that answer nothing are typed ``void``, so nothing is printed for them."""
    from .emit_stmt import _STRING_STATEMENTS

    writer = _STRING_STATEMENTS.get(name)
    if writer is None or not obj.isidentifier():
        return None
    made = writer(obj, args, refuse)
    return None if made is None else f"({obj} := {made})"


STRING_METHODS: dict[str, Callable[[str, list[str]], str]] = {
    "c_str": lambda obj, args: obj,
    "data": lambda obj, args: obj,
    "size": lambda obj, args: f"len({obj})",
    "length": lambda obj, args: f"len({obj})",
    "empty": lambda obj, args: f"(len({obj}) == 0)",
    "substr": lambda obj, args: f"substr({', '.join([obj, *args])})",
    "find": lambda obj, args: f"find({', '.join([obj, *args])})",
    "rfind": lambda obj, args: f"rfind({', '.join([obj, *args])})",
    **{
        name: _runtime_method(name)
        for name in ("find_first_of", "find_last_of", "find_first_not_of", "find_last_not_of")
    },
    "compare": lambda obj, args: f"compare({', '.join([obj, *args])})",
    "at": lambda obj, args: f"at_char({obj}, {args[0]})",
    "front": lambda obj, args: f"char_at({obj}, 0)",
    "back": lambda obj, args: f"char_at({obj}, len({obj}) - 1)",
}


def _takes(func: Any, count: int) -> bool:
    """Can ``func`` be called with ``count`` arguments: between its required and its all?"""
    if func.variadic or func.template:
        return True
    required = sum(1 for param in func.params if param.default is None)
    return required <= count <= len(func.params)


def _copies(func: Any, name: str) -> bool:
    """Is ``func`` the copy constructor of ``name``: one parameter, a reference to it?"""
    if len(func.params) != 1:
        return False
    kind = func.params[0].ctype
    return kind.reference and kind.name == name and not kind.pointer


def _element_size(typed: Any) -> int:
    """How many bytes one element of ``typed`` has, which a byte-wide C write counts in."""
    from .ctype import SIZES

    held = typed.element() if typed is not None and typed.dims else None
    if held is None and typed is not None and typed.args:
        held = typed.args[0]
    return SIZES.get(held.name, 1) if held is not None and isinstance(held.name, str) else 1
