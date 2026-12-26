"""``ROOT::RCmdLineOpts``: the option parser ROOT's tools and tests share.

ROOT's command-line tools read their flags with a small parser of their own: short
flags that group (``-abc``), long ones that take ``=``, aliases, repeated flags,
and prefix arguments (``-I/path``).  A macro that builds one of those tools, or a
test of the parser itself, reaches it through the ``ROOT`` namespace under the
class name :class:`RCmdLineOpts`; this module gives that name ROOT's behaviour.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from enum import IntEnum
from typing import Any, ClassVar

from ...cppstd.containers import std
from ...cppstd.stdlib import optional

__all__ = ["RCmdLineOpts"]

#: A C++ integer literal: a sign and decimal digits, with nothing around them.
_INTEGER = re.compile(r"[+-]?[0-9]+\Z")

#: A C++ floating-point literal, close enough to ``std::stof``'s own grammar.
_REAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")

#: The inclusive bounds of every integer type a flag may be read as.
_INTEGRAL_RANGES: dict[str, tuple[int, int]] = {
    "char": (-(2**7), 2**7 - 1),
    "signed char": (-(2**7), 2**7 - 1),
    "unsigned char": (0, 2**8 - 1),
    "short": (-(2**15), 2**15 - 1),
    "unsigned short": (0, 2**16 - 1),
    "int": (-(2**31), 2**31 - 1),
    "unsigned int": (0, 2**32 - 1),
    "long": (-(2**63), 2**63 - 1),
    "unsigned long": (0, 2**64 - 1),
    "long long": (-(2**63), 2**63 - 1),
    "unsigned long long": (0, 2**64 - 1),
    "std::int8_t": (-(2**7), 2**7 - 1),
    "std::uint8_t": (0, 2**8 - 1),
    "std::int16_t": (-(2**15), 2**15 - 1),
    "std::uint16_t": (0, 2**16 - 1),
    "std::int32_t": (-(2**31), 2**31 - 1),
    "std::uint32_t": (0, 2**32 - 1),
    "std::int64_t": (-(2**63), 2**63 - 1),
    "std::uint64_t": (0, 2**64 - 1),
}

#: The floating-point type names ``GetFlagValueAs`` reads.
_REAL_KINDS = frozenset({"float", "double", "long double"})


def _converted(kind: str, text: str) -> Any:
    """One flag value read as the C++ type ``kind`` names, or the exception that reading throws."""
    if kind in _INTEGRAL_RANGES:
        if not _INTEGER.fullmatch(text):
            raise ValueError(f"cannot read {text!r} as {kind}")
        value = int(text)
        low, high = _INTEGRAL_RANGES[kind]
        if not low <= value <= high:
            raise IndexError(f"value {text!r} does not fit in {kind}")
        return value
    if kind in _REAL_KINDS:
        if not _REAL.fullmatch(text):
            raise ValueError(f"cannot read {text!r} as {kind}")
        return float(text)
    raise ValueError(f"GetFlagValueAs does not know the type {kind!r}")


class _Flag:
    """One registered flag: its spellings, whether it takes a value, and what parsing found."""

    __slots__ = ("names", "with_argument", "default", "prefix", "multiple", "values", "count")

    def __init__(
        self, names: tuple[str, ...], with_argument: bool, default: str, options: int
    ) -> None:
        self.names = names
        self.with_argument = with_argument
        self.default = default
        self.prefix = bool(options & RCmdLineOpts.kFlagPrefixArg)
        self.multiple = bool(options & RCmdLineOpts.kFlagAllowMultiple)
        self.values: list[str] = []
        self.count = 0

    def reset(self) -> None:
        """Forget what one parse saw, keeping the flag's registration."""
        self.values.clear()
        self.count = 0


class _BoundTemplate:
    """``opts.GetFlagValueAs<T>``: the typed read, waiting for its template argument."""

    def __init__(self, parser: RCmdLineOpts, many: bool) -> None:
        self._parser = parser
        self._many = many

    def __getitem__(self, kind: str) -> Callable[[str], Any]:
        def read(name: str) -> Any:
            if self._many:
                return self._parser._values_as(name, kind)
            return self._parser._value_as(name, kind)

        return read


class _Template:
    """The descriptor behind ``GetFlagValueAs`` and ``GetFlagValuesAs``."""

    def __init__(self, many: bool) -> None:
        self._many = many

    def __get__(
        self, instance: RCmdLineOpts | None, owner: type[RCmdLineOpts] | None = None
    ) -> _BoundTemplate:
        if instance is None:
            raise AttributeError("the typed flag reads belong to an option parser instance")
        return _BoundTemplate(instance, self._many)


class RCmdLineOpts:
    """ROOT's command-line parser: flags added with :meth:`AddFlag`, then :meth:`Parse`.

    Choices made here follow ROOT's ``optparse.hxx``: an error stops the parse at
    the word that caused it, positional words are kept in order, and a single
    dash groups one-letter flags only while no flag uses a longer single-dash name
    or a prefix argument.
    """

    class EFlagType(IntEnum):
        """Whether a flag is a switch or takes a value."""

        kSwitch = 0
        kWithArg = 1

    #: A value-taking flag may be given more than once; every value is kept.
    kFlagAllowMultiple = 1
    #: The value may follow the flag directly, as in ``-I/path``.
    kFlagPrefixArg = 2

    GetFlagValueAs: ClassVar[_Template] = _Template(False)
    GetFlagValuesAs: ClassVar[_Template] = _Template(True)

    def __init__(self) -> None:
        self._flags: list[_Flag] = []
        self._spelling: dict[str, _Flag] = {}
        self._by_name: dict[str, _Flag] = {}
        self._errors: list[str] = []
        self._args: list[str] = []

    # -- registration ---------------------------------------------------------

    def AddFlag(
        self, names: Any, flagType: Any = 0, defaultValue: str = "", options: int = 0
    ) -> None:
        """Register one flag under every spelling in ``names``."""
        spellings = self._spellings(names)
        with_argument, prefix = self._flag_options(spellings, flagType, options)
        self._check_unseen(spellings)
        self._check_prefix(spellings, prefix)
        flag = _Flag(spellings, with_argument, defaultValue, options)
        self._register(flag, spellings)

    def _spellings(self, names: Any) -> tuple[str, ...]:
        """The flag's aliases, refusing an empty list or a spelling given twice."""
        spellings = tuple(names)
        if not spellings:
            raise ValueError("AddFlag must receive at least 1 name for the flag!")
        duplicate = next((name for name in spellings if spellings.count(name) > 1), None)
        if duplicate is not None:
            raise ValueError(f"The same flag `{duplicate}` was passed multiple times to AddFlag().")
        return spellings

    def _flag_options(
        self, spellings: tuple[str, ...], flagType: Any, options: int
    ) -> tuple[bool, bool]:
        """The flag's kind and prefix option, refusing a prefix that is a switch."""
        with_argument = int(flagType) == int(self.EFlagType.kWithArg)
        prefix = bool(options & self.kFlagPrefixArg)
        if prefix and not with_argument:
            raise ValueError(
                f"Flag `{spellings[0]}` has option kFlagPrefixArg but it's a Switch, "
                "so the option makes no sense."
            )
        return with_argument, prefix

    def _check_unseen(self, spellings: tuple[str, ...]) -> None:
        """Refuse a flag whose bare name another registration already uses."""
        for spelling in spellings:
            bare = spelling.lstrip("-")
            if bare in self._by_name:
                raise ValueError(
                    f"Flag `{bare}` was added multiple times. Note that adding flags "
                    "with the same name but different number of `-` can only be done "
                    "as aliases of the same call to AddFlag()."
                )

    def _register(self, flag: _Flag, spellings: tuple[str, ...]) -> None:
        """Put a new flag under every spelling and bare name it answers to."""
        self._flags.append(flag)
        for spelling in spellings:
            self._spelling[spelling] = flag
            self._by_name[spelling.lstrip("-")] = flag

    def _check_prefix(self, spellings: tuple[str, ...], prefix: bool) -> None:
        """Refuse a prefix flag that another spelling could be mistaken for."""
        for flag in self._flags:
            for old in flag.names:
                for new in spellings:
                    shadowed = flag.prefix and new.startswith(old)
                    shadows = prefix and old.startswith(new)
                    if shadowed or shadows:
                        raise ValueError(f"Flag `{new}` is ambiguous with the prefix flag `{old}`")

    # -- parsing --------------------------------------------------------------

    def Parse(self, args: Any, count: int) -> None:
        """Read ``count`` words from ``args``; the first mistake goes into ``GetErrors``."""
        self._reset()
        words = [] if args is None else [str(args[index]) for index in range(int(count))]
        grouped = self._grouping()
        positional = False
        at = 0
        while at < len(words) and not self._errors:
            word = words[at]
            at += 1
            if word == "--" and not positional:
                positional = True
            elif positional or not word.startswith("-"):
                self._args.append(word)
            elif word.startswith("--"):
                at = self._long(word, words, at)
            else:
                at = self._short(word, words, at, grouped)

    def _reset(self) -> None:
        self._errors.clear()
        self._args.clear()
        for flag in self._flags:
            flag.reset()

    def _grouping(self) -> bool:
        """May one-letter short flags be grouped in one word?"""
        return not any(
            flag.prefix
            or any(
                name.startswith("-") and not name.startswith("--") and len(name) > 2
                for name in flag.names
            )
            for flag in self._flags
        )

    def _long(self, word: str, words: list[str], at: int) -> int:
        """One ``--`` word; where the next unread word is."""
        attached = self._attached_prefix(word)
        if attached is not None:
            prefix_flag, spelling = attached
            self._record_value(prefix_flag, spelling, word[len(spelling) :])
            return at
        stem, equals, value = word.partition("=")
        found = self._spelling.get(stem)
        if found is None:
            self._fail(f"Unknown flag: {word}")
            return at
        if not found.with_argument:
            if equals:
                self._fail(f"Flag {stem} does not expect an argument")
            else:
                self._record_switch(found, stem)
            return at
        if equals:
            if value:
                self._record_value(found, stem, value)
            else:
                self._fail(f"Missing argument for flag {stem}")
            return at
        return self._take_next(found, stem, words, at)

    def _short(self, word: str, words: list[str], at: int, grouped: bool) -> int:
        """One single-dash word; where the next unread word is."""
        attached = self._attached_prefix(word)
        if attached is not None:
            prefix_flag, spelling = attached
            self._record_value(prefix_flag, spelling, word[len(spelling) :])
            return at
        if grouped and len(word) > 1:
            return self._grouped(word, words, at)
        found = self._spelling.get(word)
        if found is None:
            self._fail(f"Unknown flag: {word}")
            return at
        if found.with_argument:
            return self._take_next(found, word, words, at)
        self._record_switch(found, word)
        return at

    def _attached_prefix(self, word: str) -> tuple[_Flag, str] | None:
        """The prefix flag whose spelling starts ``word`` with a value still attached."""
        for spelling, flag in self._spelling.items():
            if flag.prefix and len(word) > len(spelling) and word.startswith(spelling):
                return flag, spelling
        return None

    def _grouped(self, word: str, words: list[str], at: int) -> int:
        """A group of one-letter short flags, as in ``-abc``."""
        chars = word[1:]
        for index, char in enumerate(chars):
            spelling = f"-{char}"
            flag = self._spelling.get(spelling)
            if flag is None:
                self._fail(f"Unknown flag: {spelling}")
                return at
            if not flag.with_argument:
                self._record_switch(flag, spelling)
                if self._errors:
                    return at
                continue
            if index != len(chars) - 1:
                self._fail(f"Missing argument for flag {spelling}")
                return at
            return self._take_next(flag, spelling, words, at)
        return at

    def _take_next(self, flag: _Flag, spelling: str, words: list[str], at: int) -> int:
        """Read the next word as ``flag``'s value, refusing a missing or flag-shaped one."""
        if at >= len(words) or words[at].startswith("-"):
            self._fail(f"Missing argument for flag {spelling}")
            return at
        self._record_value(flag, spelling, words[at])
        return at + 1

    def _record_switch(self, flag: _Flag, spelling: str) -> None:
        if flag.count and not flag.multiple:
            self._fail(f"Flag {spelling} appeared more than once")
            return
        flag.count += 1

    def _record_value(self, flag: _Flag, spelling: str, value: str) -> None:
        if flag.values and not flag.multiple:
            self._fail(f"Flag {spelling} appeared more than once with the value: {flag.values[-1]}")
            return
        flag.values.append(value)

    def _fail(self, message: str) -> None:
        self._errors.append(message)

    # -- results --------------------------------------------------------------

    def _find(self, name: str) -> _Flag:
        if name.startswith("-"):
            raise ValueError(f"flag names are given without dashes, not {name!r}")
        flag = self._by_name.get(name)
        if flag is None:
            raise ValueError(f"Unknown flag: {name}")
        return flag

    def _flag_value(self, name: str) -> str:
        flag = self._find(name)
        if not flag.with_argument:
            raise ValueError(f"flag {name!r} is a switch, not a flag with a value")
        return flag.values[-1] if flag.values else flag.default

    def _flag_values(self, name: str) -> list[str]:
        flag = self._find(name)
        if not flag.with_argument:
            raise ValueError(f"flag {name!r} is a switch, not a flag with a value")
        return list(flag.values)

    def GetErrors(self) -> Any:
        """The mistakes the last parse made, as C++ strings."""
        return std.vector["std::string"](self._errors)

    def GetArgs(self) -> Any:
        """The positional words of the last parse, in order."""
        return std.vector["std::string"](self._args)

    def GetSwitch(self, name: str) -> int:
        """How many times a switch was given; zero when it was not."""
        flag = self._find(name)
        if flag.with_argument:
            raise ValueError(f"flag {name!r} takes a value, not a switch")
        return flag.count

    def GetFlagValue(self, name: str) -> str:
        """The last value given to a value-taking flag, or its registered default."""
        return self._flag_value(name)

    def GetFlagValues(self, name: str) -> Any:
        """Every value given to a repeatable flag, in order."""
        return std.vector["std::string_view"](self._flag_values(name))

    def _value_as(self, name: str, kind: str) -> Any:
        value = self._flag_value(name)
        if not value:
            return optional()
        return optional(_converted(kind, value))

    def _values_as(self, name: str, kind: str) -> Any:
        values = self._flag_values(name)
        converted = [_converted(kind, value) for value in values]
        return std.vector[kind](converted)
