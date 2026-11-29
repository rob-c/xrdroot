"""Reading the types of declarations: specifiers, declarators and template arguments.

``static const unsigned int n``, ``Point *p[3]``, ``std::vector<std::pair<int,
double>> &v``, ``double (*f)(double)``: a type is specifiers (the base type and
its qualifiers, in any order C++ allows), then a declarator (``*``, ``&``, the
name, ``[N]``), and this module reads both into a :class:`CType`.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from .ctype import BUILTIN_WORDS, CType, builtin_name, canonical
from .cursor import KEYWORDS, STD_NAMES, Cursor, NoParse
from .dialect import active
from .nodes import Literal
from .substitute import aliased

__all__ = ["TypeParser", "Specifiers"]

#: Words that qualify a declaration without being its type.
QUALIFIERS = frozenset(
    """const volatile static extern inline constexpr consteval constinit mutable virtual
    explicit friend register thread_local typename __extension__ struct class union enum
    __inline __restrict restrict""".split()
)

#: The words among those that say something the translation keeps.
KEPT = frozenset({"const", "constexpr", "consteval", "static", "thread_local",
                  "virtual", "friend", "explicit", "extern", "inline"})


@dataclass
class Specifiers:
    """What came before a declarator: the base type, and the qualifiers written with it."""

    ctype: CType
    words: set[str]

    @property
    def static(self) -> bool:
        return "static" in self.words


def _typedef(spelled: str, name: str) -> str:
    """The typedef a type was written as - ``Double32_t`` for ``double`` - or nothing."""
    return spelled if spelled != name else ""


class TypeParser(Cursor):
    """The part of the parser that reads types."""

    #: The aliases in scope, innermost last - a function's own ``using`` ends with its block.
    alias_scopes: list[dict[str, CType]]
    #: The alias templates, ``template <class T> using V = std::vector<T>``: each one's
    #: parameters, their defaults, and the type it names.
    alias_templates: dict[str, tuple[list[str], list[Any], CType]]

    # -- specifiers -----------------------------------------------------------

    def specifiers(self, strict: bool = False) -> Specifiers:
        """The specifiers at the cursor; ``strict`` wants a name known to be a type."""
        words: set[str] = set()
        builtin: list[str] = []
        base: list[CType] = []
        while self._specifier(words, builtin, base, strict):
            pass
        return Specifiers(self._base(base[0] if base else None, builtin, words), words & KEPT)

    def _specifier(
        self, words: set[str], builtin: list[str], base: list[CType], strict: bool
    ) -> bool:
        """Read one specifier into what has been read so far; ``False`` once there are no more."""
        token = self.peek()
        if token.kind != "id" and not token.is_("::"):
            return False
        if token.text in QUALIFIERS:
            self._qualifier(words, token.text)
            return True
        return not base and self._base_word(token.text, builtin, base, strict)

    def _base_word(self, text: str, builtin: list[str], base: list[CType], strict: bool) -> bool:
        """A word of the base type: a built-in's, ``decltype``, or a named type."""
        if text in BUILTIN_WORDS:
            builtin.append(self.take().text)
            return True
        if builtin or text in KEYWORDS - {"decltype"}:
            return False
        base.append(self._decltype() if text == "decltype" else self.named_type(strict))
        return True

    def _qualifier(self, words: set[str], text: str) -> None:
        self.take()
        words.add(text)
        if text == "enum":
            self.accept("class", "struct")

    def _base(self, base: CType | None, builtin: list[str], words: set[str]) -> CType:
        if base is None and not builtin:
            raise NoParse
        if base is None:
            base = CType(builtin_name(builtin))
        if "const" in words or "constexpr" in words:
            base = replace(base, const=True)
        if "volatile" in words:
            base = replace(base, volatile=True)
        return base

    def _decltype(self) -> CType:
        """``decltype(...)``: a type to be worked out - of the variable named, ``decltype(m)``,
        which is kept, or of an initialiser, as ``auto``'s is."""
        self.take()
        self.expect("(")
        depth, words = 1, []
        while depth:
            depth += self.at_("(") - self.at_(")")
            words.append(self.take())
        named = len(words) == 2 and words[0].kind == "id"
        return CType("decltype", [words[0].text]) if named else CType("auto")

    def named_type(self, strict: bool) -> CType:
        """A type by name, ``Point`` or ``std::map<int, std::string>``, typedefs looked through."""
        parts, args = self.qualified_type()
        if (strict and not self.is_type(parts)) or (len(parts) == 1 and self.is_variable(parts[0])):
            raise NoParse
        alias = self._alias(parts, args)
        if alias is not None:
            return alias
        spelled = self._standard_type(parts)
        enabled = _enabled(parts, args)
        if enabled is not None:
            return enabled
        name = canonical(spelled)
        if name in active().pointer_typedefs:
            return CType("void", pointer=1)
        found = CType(name, args, callable=name == "std::function", written=_typedef(spelled, name))
        found.scope_args = self.scope_args if len(parts) > 1 else []
        return found

    def _alias(self, parts: list[str], args: list[Any]) -> CType | None:
        """The type a ``typedef``, ``using`` or alias template ``parts<args>`` names, if any."""
        template = self.alias_templates.get(parts[-1])
        if template is not None:
            return aliased(template, args)
        alias = self.alias_of("::".join(parts)) or self.alias_of(parts[-1])
        return replace(alias) if alias is not None and not args else None

    def _standard_type(self, parts: list[str]) -> str:
        """``vector`` means ``std::vector`` when it is the standard's, not the macro's own."""
        text = "::".join(parts)
        if len(parts) == 1 and parts[0] in STD_NAMES and parts[0] not in self.types:
            return "std::" + text
        return text

    def qualified_type(self) -> tuple[list[str], list[Any]]:
        """``a::b<...>::c<...>``: the parts of a type's name, and the last template arguments."""
        parts: list[str] = []
        args: list[Any] = []
        self.accept("::")
        self.scope_args = []
        while True:
            token = self.peek()
            if token.kind != "id" or token.text in KEYWORDS - {"template"}:
                raise NoParse
            self.accept("template")
            parts.append(self.take().text)
            self.scope_args, args = args, self.template_args() if self.at_("<") else []
            if not (self.at_("::") and self.peek(1).kind == "id"):
                return self.unaliased(parts), args
            self.take()

    #: The template arguments of the part before the last of the type just read.
    scope_args: list[Any]

    # -- template arguments ---------------------------------------------------

    def template_args(self) -> list[Any]:
        """``<int, 3, std::string>``: each a :class:`CType` or an expression node."""
        self.expect("<")
        self.angle += 1
        try:
            self.split_shift()
            args = self.listed(self._template_arg, ">")
            self.split_shift()
            self.expect(">")
        finally:
            self.angle -= 1
        return args

    def _template_arg(self) -> Any:
        """One template argument: a type, or a value - and a name the program declared an
        integral constant *is* the number it stands for: ``SMatrix<double, N, N>`` with
        ``constexpr int N = 5`` as much as an enumerator, which C++ folds here."""
        if self.peek().kind == "id" and self.peek(1).is_(",", ">", ">>"):
            known = self.integer_constants.get(self.peek().text)
            if known is not None:
                return Literal(self.take().where, "int", known, "int")
        found = self.trial(self._typed_arg)
        if found is not None:
            return found
        return self.constant()

    def _typed_arg(self) -> CType:
        ctype = self.type_id()
        self.split_shift()
        if not self.at_(",", ">", "..."):
            raise NoParse
        self.accept("...")
        return ctype

    def constant(self) -> Any:
        """An expression where a template argument or an array size stands."""
        raise NotImplementedError

    # -- declarators ------------------------------------------------------------

    def type_id(self, strict: bool = False) -> CType:
        """A type with no name declared: ``const Point*``, ``double(double)``, ``int[3]``."""
        base = self.specifiers(strict).ctype
        ctype = self.pointers(base)
        if self.at_("(") and self.peek(1).is_("*", "&"):
            self._function_pointer(abstract=True)
            return CType("function", callable=True)
        if self.at_("("):
            self.skip_brackets()
            return CType("function", callable=True)
        return self.dimensions(ctype)

    def pointers(self, base: CType) -> CType:
        """The ``*``, ``&`` and ``&&`` after a base type, and the ``const`` between them."""
        ctype = base
        while True:
            if self.accept("*"):
                ctype = replace(ctype, pointer=ctype.pointer + 1)
                while self.accept("const", "volatile", "__restrict", "restrict"):
                    pass
            elif self.accept("&", "&&"):
                ctype = replace(ctype, reference=True)
            else:
                return ctype

    def dimensions(self, ctype: CType) -> CType:
        """The ``[N][M]`` after a declarator's name."""
        dims: list[Any] = []
        while self.accept("["):
            dim = None if self.at_("]") else self.constant()
            literal = getattr(dim, "kind", None) == "int"
            dims.append(dim.value if literal else dim)  # type: ignore[union-attr]
            self.expect("]")
        return replace(ctype, dims=dims) if dims else ctype

    def declarator(self, base: CType) -> tuple[str, CType]:
        """A declarator that must name something: its name, and the full type it gives it."""
        ctype = self.pointers(base)
        if self.at_("(") and self.peek(1).is_("&") and self.peek(3).is_(")"):
            if self.is_variable(self.peek(2).text):  # ``f(&a);`` of an ``a`` declared: a call
                raise NoParse
            # ``T (&name)[N]``: a reference to an array, which is the array itself here.
            self.take()
            self.take()
            name = self.identifier()
            self.expect(")")
            return name, replace(self.dimensions(ctype), reference=True)
        if self.at_("(") and self.peek(1).is_("*"):
            return self._function_pointer(abstract=False), CType("function", callable=True)
        name = self.identifier()
        return name, self.dimensions(ctype)

    def _function_pointer(self, abstract: bool) -> str:
        """``(*name)(params)`` or ``(Class::*name)(params)``: a pointer to something to call."""
        self.expect("(")
        name = ""
        while not self.at_(")"):
            token = self.take()
            if token.kind == "id":
                name = token.text
        self.expect(")")
        if not abstract and (not name or not self.at_("(", "[")):
            raise NoParse
        self.dimensions(CType("function"))
        if self.at_("("):
            self.skip_brackets()
        return name

    def skip_brackets(self) -> None:
        """Pass over a bracketed group, whatever is inside it."""
        opening = self.take().text
        closing = {"(": ")", "[": "]", "{": "}", "<": ">"}[opening]
        depth = 1
        while depth:
            token = self.take()
            depth += token.is_(opening) - token.is_(closing)


def _enabled(parts: list[str], args: list[Any]) -> CType | None:
    """``std::enable_if_t<cond, T>`` *is* ``T``, or ``None`` when the name is no ``enable_if``.

    The condition is the instantiating use's business in C++ - an overload that does not fit is
    simply not there - so a translation writes the type the condition enables. The
    ``enable_if<...>::type`` spelling hands no type argument here at all and answers ``auto``:
    the type the function's body gives it.
    """
    if "enable_if" not in parts and "enable_if_t" not in parts:
        return None
    kinds = [arg for arg in args if isinstance(arg, CType)]
    return kinds[-1] if kinds else CType("auto")
