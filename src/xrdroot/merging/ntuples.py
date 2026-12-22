"""RNTuples merged and copied: every input's entries, read and written again.

An RNTuple is merged the slow way only - its fields read a batch of entries
at a time and written through :class:`~xrdroot.WritableRNTuple` - since its
pages, unlike a tree's baskets, are listed in a page list that the writer
builds from what it wrote itself. What a source may say that the first did
not is ROOT's own merging mode's to decide: ``Filter`` keeps the model it
has and passes a source's other fields over, ``Strict`` refuses any source
whose fields are not the first's, and ``Union`` widens the model to every
source's fields - a late model extension, whose entries before that source
read as the type's default - and gives them up where the writer cannot
write that default. The fields the writer does not write at all - records,
nested collections - are refused by the writer, by name.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

import numpy as np

from ..errors import UnsupportedFeatureError
from ..rntuple.writer import FUNDAMENTALS, spec_of

if TYPE_CHECKING:  # pragma: no cover - for the type checker, not for running
    from ..rntuple import RNTuple, WritableRNTuple
    from ..writer import WritableDirectory

__all__ = ["FILTER", "STRICT", "UNION", "NtupleMerge", "NtupleMergeRefusal"]

#: How many entries an RNTuple is read at a time.
STEP = 100_000

#: ROOT's three merging modes, as ``ROOT::Experimental::Internal::ENTupleMergingMode``
#: numbers them.
FILTER, STRICT, UNION = 0, 1, 2

#: The C++ type a string field holds, as a field's type name spells it.
STRING = "std::string"


class NtupleMergeRefusal(ValueError):
    """A source a merge will not take in, in the words ROOT's own merger refuses it in."""


def _listed(head: str, fields: Mapping[str, str]) -> str:
    """ROOT's report of the fields it names: the sentence, then each field's name and type."""
    return head + "".join(f"\n  {name} : {kind}" for name, kind in fields.items())


def _fields_only_in(one: Mapping[str, str], other: Mapping[str, str]) -> dict[str, str]:
    """The fields of one schema the other has not, by name and C++ type."""
    return {name: kind for name, kind in one.items() if name not in other}


def _incompatible(one: Mapping[str, str], other: Mapping[str, str]) -> str | None:
    """Why a field both schemas have is not the same field, in ROOT's words, or ``None``."""
    for name, kind in one.items():
        theirs = other.get(name)
        if theirs is not None and theirs != kind:
            return (f"Field `{name}` has a type incompatible with a previously-seen field "
                    f"with the same name: (old: {kind}, new: {theirs})")  # fmt: skip
    return None


def _refusal(one: Mapping[str, str], other: Mapping[str, str], mode: int) -> str | None:
    """Why a source is not the model's, as ROOT's merger reports it, or ``None``.

    A shared field of another C++ type is refused whatever the mode, its pages not being
    the model's to read; a field of the model the source does not have is refused in
    ``Filter`` and ``Strict`` alike, and ``Strict`` refuses a source field the model does
    not have as well. ``Union`` has nothing to refuse: it widens the model instead.
    """
    why = _incompatible(one, other)
    if why is not None:
        return why
    if mode == UNION:
        return None
    missing = _fields_only_in(one, other)
    if missing:
        return _listed("Source RNTuple is missing the following fields:", missing)
    extra = _fields_only_in(other, one)
    if mode != STRICT or not extra:
        return None
    return _listed("Source RNTuple has extra fields that the destination RNTuple doesn't "
                   "have:", extra)  # fmt: skip


def _declaration(kind: str) -> Any:
    """How a field of this C++ type is declared to the writer.

    A number is declared by its own name, a ``std::string`` by Python's ``str``, and
    anything else - a vector, a set, a map - by the spelling the file records, which the
    writer reads as it reads the declarations of a file being created.
    """
    return str if kind == STRING else kind


def _default_values(name: str, kind: str, count: int) -> Any:
    """``count`` values of a field's type, for a source that has none of that field.

    ROOT's union merge gives the entries of a source that has no field of the model's the
    type's default value, which is zero for a number and empty for a string. A default of
    any other type is a guess about a layout, and a guess is refused rather than written.
    """
    dtype = FUNDAMENTALS.get(kind)
    if dtype is not None:
        return np.zeros(count, dtype)
    if kind == STRING:
        return [""] * count
    raise UnsupportedFeatureError(
        f"a union merge gives the entries of a source that has no {name!r} field the "
        f"default value of a {kind}, and this merge writes the default of a number and of "
        f"a string only; merge that source in Filter mode, where its extra fields are "
        f"passed over"
    )


class NtupleMerge:
    """One RNTuple being written from one or more read, each after the one before."""

    def __init__(
        self,
        directory: WritableDirectory,
        name: str,
        first: RNTuple,
        mode: int = FILTER,
    ) -> None:
        self.directory = directory
        self.name = name
        self.types = first.cxx_types()
        self.description = first.description
        #: How a source whose fields are not these is taken in, as ROOT's mode says.
        self.mode = int(mode)
        self.written: WritableRNTuple | None = None

    def _declared(self, batch: Mapping[str, Any]) -> WritableRNTuple:
        if self.written is None:
            fields = {name: spec_of(name, values) for name, values in batch.items()}
            self.written = self.directory.rntuple(
                self.name, fields, description=self.description
            )
        return self.written

    def _widened(self, theirs: Mapping[str, str]) -> None:
        """The model grown by the fields only this source has, as ROOT's union merge does.

        A field added partway through is the writer's own late model extension: the
        entries written before it existed read as its type's default value, and the footer
        records what the header did not.
        """
        extra = _fields_only_in(theirs, self.types)
        if self.written is not None and extra:
            self.written.add_fields({name: _declaration(kind) for name, kind in extra.items()})
        self.types = {**self.types, **extra}

    def _under_every_field(self, batch: Mapping[str, Any]) -> dict[str, Any]:
        """One source's values under every field the model holds.

        A union merge has fields this source has none of, and every entry the writer is
        given holds a value for each of them: the type's default, which is what those
        entries read as.
        """
        if len(batch) == len(self.types):
            return dict(batch)
        count = len(next(iter(batch.values()))) if batch else 0
        filled = dict(batch)
        for name, kind in self.types.items():
            if name not in filled:
                filled[name] = _default_values(name, kind, count)
        return filled

    def add(self, ntuple: RNTuple, where: str) -> None:
        """Take in one more RNTuple's entries, after those taken in before."""
        theirs = ntuple.cxx_types()
        if theirs != self.types:
            refused = _refusal(self.types, theirs, self.mode)
            if refused is not None:
                raise NtupleMergeRefusal(refused)
            self._widened(theirs)
        names = [name for name in self.types if name in theirs]
        for batch in ntuple.iterate(names, step=STEP):
            filled = self._under_every_field(batch)
            self._declared(filled).extend(filled)
        if self.written is None:
            self._declared(ntuple.arrays(names, 0, 0))
