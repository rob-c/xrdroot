"""``std::regex``, ``std::smatch`` and the three searches, over Python's ``re``.

C++'s regular expressions are ECMAScript-flavoured by default, which is the dialect Python's
``re`` reads too, so a pattern means the same thing here: what this module keeps is the shape
of the C++ interface - a compiled :class:`regex`, a :class:`match_results` the search fills,
and ``$1``-style replacements - not a second regex engine.

Only the string forms are here, which is what a macro writes: ``regex_search(s, m, re)``,
``regex_match(s, re)`` and ``regex_replace(s, re, "$1")``. A search over iterators is refused
by name rather than quietly read as something else.
"""

from __future__ import annotations

import re as _re
from typing import Any

__all__ = ["regex", "smatch", "sub_match", "regex_search", "regex_match", "regex_replace",
           "regex_constants"]  # fmt: skip


class regex_constants:
    """``std::regex_constants``: the flag values libc++ gives, and the ones a pattern takes."""

    #: ``syntax_option_type``.
    icase = 1
    nosubs = 2
    optimize = 4
    collate = 8
    ECMAScript = 16
    basic = 32
    extended = 64
    awk = 128
    grep = 256
    egrep = 512
    multiline = 1024

    #: ``match_flag_type``: the ones ``regex_search`` takes after its pattern.
    match_default = 0
    match_not_bol = 1
    match_not_eol = 2
    match_not_bow = 4
    match_not_eow = 8
    match_any = 16
    match_not_null = 32
    match_continuous = 64
    match_prev_avail = 128
    format_default = 0
    format_sed = 256
    format_no_copy = 512
    format_first_only = 1024


class regex:
    """``std::regex``: a pattern compiled once, and the flags it was compiled with."""

    #: ``std::regex::icase`` and its kin, which a pattern names through its own class.
    icase = regex_constants.icase
    nosubs = regex_constants.nosubs
    optimize = regex_constants.optimize
    collate = regex_constants.collate
    ECMAScript = regex_constants.ECMAScript
    basic = regex_constants.basic
    extended = regex_constants.extended
    awk = regex_constants.awk
    grep = regex_constants.grep
    egrep = regex_constants.egrep
    multiline = regex_constants.multiline

    __slots__ = ("pattern", "flags", "compiled")

    def __init__(self, pattern: Any = "", flags: int = 0) -> None:
        self.pattern = text_of(pattern)
        self.flags = int(flags)
        self.compiled = _compile(self.pattern, self.flags)

    def __repr__(self) -> str:
        return f"regex({self.pattern!r})"

    def mark_count(self) -> int:
        """``mark_count()``: how many capturing groups the pattern has."""
        return int(self.compiled.groups)

    def flags_value(self) -> int:
        return self.flags


def text_of(value: Any) -> str:
    """A ``std::string``, a ``TString`` or a C string, as the text a search reads."""
    if isinstance(value, str):
        return value
    for name in ("c_str", "Data", "__str__"):
        found = getattr(value, name, None)
        if callable(found) and name != "__str__":
            return str(found())
    return str(value)


def _compile(pattern: str, flags: int) -> Any:
    """Python's compilation of a C++ pattern: ``icase`` folds case, ``multiline`` adds ``^``/``$``
    between lines - the two flags that change what a pattern matches."""
    given = 0
    if flags & regex_constants.icase:
        given |= _re.IGNORECASE
    if flags & regex_constants.multiline:
        given |= _re.MULTILINE
    return _re.compile(pattern, given)


class sub_match:
    """One captured group: the text it matched, and where in the subject it began."""

    __slots__ = ("_text", "_position")

    def __init__(self, text: str | None = None, position: int = -1) -> None:
        self._text = text
        self._position = position

    def __repr__(self) -> str:
        return f"sub_match({self._text!r})"

    def __bool__(self) -> bool:
        return self._text is not None

    def str(self) -> str:
        return self._text or ""

    def length(self) -> int:
        return len(self.str())

    def position(self) -> int:
        return self._position

    def __eq__(self, other: object) -> bool:
        return self.str() == (other.str() if isinstance(other, sub_match) else other)

    def __hash__(self) -> int:
        return hash(self.str())


class match_results:
    """``std::smatch``: what a search found - group 0 is the whole match."""

    __slots__ = ("_groups", "_prefix", "_suffix", "_ready")

    def __init__(self, found: Any = None) -> None:
        self._ready = found is not None
        self._groups = _groups_of(found)
        self._prefix = sub_match(found.string[:found.start()], 0) if found else sub_match()
        self._suffix = sub_match(found.string[found.end():], found.end()) if found else sub_match()

    def __repr__(self) -> str:
        return f"match_results({[each.str() for each in self._groups]!r})"

    def ready(self) -> bool:
        return self._ready

    def empty(self) -> bool:
        """``empty()``: whether the whole match is no text at all."""
        return not self._groups or not self._groups[0]

    def size(self) -> int:
        return len(self._groups)

    def __getitem__(self, index: int) -> sub_match:
        return self._groups[index]

    def str(self, index: int = 0) -> str:
        return self._groups[index].str()

    def length(self, index: int = 0) -> int:
        return self._groups[index].length()

    def position(self, index: int = 0) -> int:
        return self._groups[index].position()

    def prefix(self) -> sub_match:
        return self._prefix

    def suffix(self) -> sub_match:
        return self._suffix

    def begin(self) -> list[sub_match]:
        return list(self._groups)

    def end(self) -> list[sub_match]:
        return []


def _groups_of(found: Any) -> list[sub_match]:
    """A ``re.Match`` as C++'s groups: the whole match first, then each capturing group."""
    if found is None:
        return []
    groups = [sub_match(found.group(0), found.start(0))]
    for index in range(1, (found.re.groups or 0) + 1):
        started = found.start(index)
        groups.append(sub_match(None if started < 0 else found.group(index), started))
    return groups


def regex_search(*given: Any) -> bool:
    """``regex_search(s, m, re)`` or ``regex_search(s, re)``: does the pattern match anywhere?"""
    subject, matches, pattern = _searched(given, "regex_search")
    found = pattern.compiled.search(subject)
    if matches:
        matches[0].__init__(found)  # the caller's match_results filled, as C++ fills it
    return found is not None


def regex_match(*given: Any) -> bool:
    """``regex_match(s, re)``: does the pattern match the *whole* subject?"""
    subject, matches, pattern = _searched(given, "regex_match")
    found = pattern.compiled.fullmatch(subject)
    if matches:
        matches[0].__init__(found)
    return found is not None


def _searched(given: tuple[Any, ...], name: str) -> tuple[str, list[Any], regex]:
    """The subject, the match results to fill (none when the caller gave none) and the pattern."""
    if given and isinstance(given[-1], regex) and len(given) in (2, 3):
        subject = text_of(given[0])
        rest = list(given[1:-1])
        matches = rest if rest and isinstance(rest[0], match_results) else []
        return subject, matches, given[-1]
    raise TypeError(f"{name} here reads a string, a pattern, and optionally a match to fill")


def regex_replace(subject: Any, pattern: Any, fmt: Any, *flags: Any) -> str:
    """``regex_replace(s, re, "$1")``: every match replaced, as C++'s format string says."""
    if not isinstance(pattern, regex):
        raise TypeError("regex_replace here reads a string, a pattern and a format")
    text = text_of(subject)
    replacement = _format_string(text_of(fmt))
    counted = 1 if any(
        int(flag) & regex_constants.format_first_only for flag in flags
    ) else 0  # fmt: skip
    return str(pattern.compiled.sub(replacement, text, count=counted))


def _format_string(fmt: str) -> str:
    """C++'s replacement format - ``$1``, ``$&``, ``$$`` - as the form Python's ``re`` reads."""
    out: list[str] = []
    index = 0
    while index < len(fmt):
        char = fmt[index]
        if char != "$" or index + 1 >= len(fmt):
            out.append("\\" if char == "\\" else char)
            index += 1
            continue
        written, index = _after_dollar(fmt, index)
        out.append(written)
    return "".join(out)


def _after_dollar(fmt: str, index: int) -> tuple[str, int]:
    """What a ``$`` in a replacement format stands for, and where the format carries on.

    ``$$`` is a dollar, ``$&`` the whole match, and ``$1``/``$12`` a group - whose number may be
    several digits, as C++ reads it.
    """
    after = fmt[index + 1]
    if after == "$":
        return "$", index + 2
    if after == "&":
        return "\\g<0>", index + 2
    if not after.isdigit():
        return after, index + 2
    end = index + 1
    while end + 1 < len(fmt) and fmt[end + 1].isdigit():
        end += 1
    return f"\\g<{fmt[index + 1 : end + 1]}>", end + 1


#: ``std::smatch`` is the match results of a ``char`` pattern.
smatch = match_results
