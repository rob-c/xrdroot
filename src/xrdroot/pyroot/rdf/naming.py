"""ROOT's words for a column's name it refuses: no C++ name, taken, or not there.

xrdroot's frame refuses each of these in a sentence of its own. ROOT's tests - and any
program that catches ``std::runtime_error`` and prints what it says - read ROOT's, so the
methods of PyROOT's frame that take such a name are asked here first, in ROOT's order:
``CheckValidCppVarName``, ``CheckForRedefinition``, ``CheckForDefinition`` and
``GetValidatedColumnNames``. ``Range`` is asked here too, of its numbers and of ROOT's
threads, which ROOT asks as early. Every sentence is as ROOT 6.40.04 throws it.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from typing import Any

from ...cppstd.containers import string as StdString
from ...rdf.distributed import source_of
from ...rdf.frame import IsImplicitMTEnabled
from ...rdf.sources import Empty
from ...rdf.values import NoDefaultColumns, UnknownColumns

__all__ = ["CHECKS", "refused", "unknown"]

#: What ROOT takes for a C++ variable's name: letters, digits and underscores, no digit first.
CXX_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
#: The columns ROOT defines itself, which it therefore says have been ``Define``'d.
OWN = ("rdfentry_", "rdfslot_")

#: ROOT's ``std::runtime_error`` for a name that is no C++ variable's: the method, what ROOT
#: calls the thing named - a "column" to ``Define`` and a "variation" to every other method,
#: which is a slip of ROOT's kept here - and the name.
NOT_A_NAME = 'RDataFrame::{}: cannot define {} "{}". Not a valid C++ variable name.'
#: How ROOT's refusal of a name that is taken begins: the method, and the name.
TAKEN = 'RDataFrame::{}: cannot define column "{}". '
#: ... and how it ends, for a name that is an alias: the column the alias is of.
ALIAS_THERE = (
    'An alias with that name, pointing to column "{}", already exists in this branch of the '
    "computation graph."
)
#: ... for a name a ``Define`` made.
DEFINED_THERE = (
    "A column with that name has already been Define'd. Use Redefine to force redefinition."
)
#: ... and for a name the data has a column of.
DATA_THERE = (
    "A column with that name is already present in the input data source. Use Redefine to "
    "force redefinition."
)
#: ROOT's ``std::runtime_error`` for columns left unnamed that the default columns are too
#: few for: how many are wanted, "column name is" or "column names are", and how many
#: default columns the frame has.
NO_DEFAULTS = (
    "{} column name{} {} required but none were provided and the default list has size {}"
)
#: ROOT's ``std::runtime_error`` for a column that is not there to replace or to vary.
NOT_THERE = (
    'RDataFrame::{}: cannot redefine or vary column "{}". No column with that name was '
    "found in the dataset. Use Define to create a new column."
)
#: ROOT's ``std::runtime_error`` for a name to replace or to vary that is an alias.
ALIASED = (
    'RDataFrame::{}: cannot redefine or vary column "{}". An alias with that name, pointing '
    'to column "{}", already exists. Aliases cannot be Redefined or Varied.'
)
#: ROOT's ``std::runtime_error`` for a default value of a column that is not there, which
#: it throws only of entries with no data: data may yet have the column in a later file.
NO_DEFAULT = (
    'RDataFrame::DefaultValueFor: cannot provide default values for column "{}". No column '
    "with that name was found in the dataset. Use Define to create a new column."
)
#: ROOT's ``std::runtime_error`` for a ``Range`` that is no span of entries.
NOT_A_SPAN = "Range: stride must be strictly greater than 0 and end must be greater than begin."
#: ... and for any ``Range`` asked while ROOT's threads are on - of any frame, since ROOT
#: asks whether they are and not how many slots the frame has.
THREADED = "Range was called with ImplicitMT enabled, but multi-thread is not supported."


def unknown(names: Sequence[str]) -> str:
    """ROOT's ``Unknown column: "x"`` - or ``Unknown columns: "x", "y"``, sorted."""
    listed = ", ".join(f'"{name}"' for name in sorted(names))
    return f"Unknown column{'s' if len(names) > 1 else ''}: {listed}"


def refused(why: Exception) -> None:
    """Say in ROOT's words what the frame refused in its own, where ROOT has words for it:
    names given for columns that it has no column called, and no names given where the
    frame has too few default columns."""
    if isinstance(why, UnknownColumns):
        raise RuntimeError(unknown(why.names)) from why
    if isinstance(why, NoDefaultColumns):
        one = why.wanted == 1
        raise RuntimeError(
            NO_DEFAULTS.format(why.wanted, "" if one else "s", "is" if one else "are", why.have)
        ) from why


def _name(arguments: tuple[Any, ...], at: int) -> str | None:
    """The name given at ``at``, or ``None`` for what is no name - which the frame refuses."""
    given = arguments[at] if at < len(arguments) else None
    return str(given) if isinstance(given, (str, StdString)) else None


def _taken(inner: Any, name: str) -> str:
    target = inner.alias_of(name)
    if target:
        return ALIAS_THERE.format(target)
    return DEFINED_THERE if name in (*OWN, *inner.GetDefinedColumnNames()) else DATA_THERE


def _new(inner: Any, where: str, arguments: tuple[Any, ...]) -> None:
    """A name for a new column: a C++ variable's, and no column's yet."""
    name = _name(arguments, 0)
    if name is None:
        return
    if not CXX_NAME.fullmatch(name):
        what = "column" if where == "Define" else "variation"
        raise RuntimeError(NOT_A_NAME.format(where, what, name))
    if inner.HasColumn(name):
        raise RuntimeError(TAKEN.format(where, name) + _taken(inner, name))


def _known(inner: Any, arguments: tuple[Any, ...], at: int) -> None:
    name = _name(arguments, at)
    if name is not None and not inner.HasColumn(name):
        raise RuntimeError(unknown([name]))


def _alias(inner: Any, where: str, arguments: tuple[Any, ...]) -> None:
    """``Alias``: a new name, for a column that is there."""
    _new(inner, where, arguments)
    _known(inner, arguments, 1)


def _replaced(inner: Any, where: str, arguments: tuple[Any, ...]) -> None:
    """``Redefine`` and its like: the name of a column that is there, and no alias. ROOT's
    own columns are left to the frame, which does not replace them."""
    name = _name(arguments, 0)
    if name is None or name in OWN:
        return
    if not inner.HasColumn(name):
        raise RuntimeError(NOT_THERE.format(where, name))
    if inner.alias_of(name):
        raise RuntimeError(ALIASED.format(where, name, inner.alias_of(name)))


def _of_no_data(inner: Any) -> bool:
    """Is the frame one of entries and no data - ROOT's ``EmptyDS`` - where no column can
    be without a value?"""
    return isinstance(source_of(inner), Empty)


def _present(inner: Any, where: str, arguments: tuple[Any, ...]) -> None:
    """``FilterAvailable`` and ``FilterMissing`` are of data, whose entries may lack a
    value: of none, ROOT knows no column by any name - nor one that a ``Define`` made."""
    name = _name(arguments, 0)
    if name is not None and _of_no_data(inner):
        raise RuntimeError(unknown([name]))


def _defaulted(inner: Any, where: str, arguments: tuple[Any, ...]) -> None:
    """``DefaultValueFor`` of a column that entries with no data have not been given."""
    name = _name(arguments, 0)
    if name is not None and _of_no_data(inner) and not inner.HasColumn(name):
        raise RuntimeError(NO_DEFAULT.format(name))


def _span(inner: Any, where: str, arguments: tuple[Any, ...]) -> None:
    """``Range(end)`` or ``Range(begin, end, stride)``: ROOT refuses a stride of nothing
    and an end before the beginning - an end of 0 is no end - and then every range while
    its threads are on, since they would not count the entries in the order they come."""
    if not arguments:
        return
    given = [int(each) for each in arguments]
    begin, end = (0, given[0]) if len(given) == 1 else given[:2]
    stride = given[2] if len(given) > 2 else 1
    if stride == 0 or 0 < end < begin:
        raise RuntimeError(NOT_A_SPAN)
    if IsImplicitMTEnabled():
        raise RuntimeError(THREADED)


#: The methods ROOT refuses a name to, and what asks: the frame, the method, its arguments.
CHECKS: dict[str, Callable[[Any, str, tuple[Any, ...]], None]] = {
    "Define": _new,
    "DefinePerSample": _new,
    "DefineSlot": _new,
    "DefineSlotEntry": _new,
    "Alias": _alias,
    "Redefine": _replaced,
    "RedefineSlot": _replaced,
    "RedefineSlotEntry": _replaced,
    "Range": _span,
    "FilterAvailable": _present,
    "FilterMissing": _present,
    "DefaultValueFor": _defaulted,
}
