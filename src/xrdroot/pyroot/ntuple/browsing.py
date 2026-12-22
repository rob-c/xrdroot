"""Browsing an RNTuple: ``ROOT::Internal::BrowseRNTuple``, and the ``RNTuple`` a file hands out.

ROOT's classic ``TBrowser`` shows what is browsable, and an RNTuple is browsable by being added
as itself and then one entry per top-level field - the names a ``TBrowserImp`` derived from
``TBrowserImp`` reads back in its ``Add``. That is all ``ROOT::Internal::BrowseRNTuple`` does,
and all ROOT's own ``tree/ntuplebrowse`` test asks of it. ``RNTuple`` is the class
``TFile::Get<ROOT::RNTuple>`` answers: the reader's RNTuple behind ROOT's five accessors,
``get()`` included, which is how a macro passes a ``unique_ptr``'s object along.
"""

from __future__ import annotations

from typing import Any

__all__ = ["BrowseRNTuple", "RNTuple"]


class RNTuple:
    """``ROOT::RNTuple``: an RNTuple read out of a file, as ``TFile::Get<RNTuple>`` hands it.

    ROOT 7's ``RNTuple`` is the type of the record a file keeps under a ``ROOT::RNTuple`` key -
    the schema and the pages a reader walks - so what a program does with one it got from a file
    is ask its name, its descriptor and how many entries it holds.
    """

    classname = "ROOT::RNTuple"

    @classmethod
    def Class(cls) -> Any:
        """``RNTuple::Class()``: the ``TClass`` describing ``ROOT::RNTuple``, whose
        streamer info a footer's streamer-info record files the class under."""
        from ..core.reflection import TClass

        return TClass.GetClass("ROOT::RNTuple")

    def __init__(self, ntuple: Any = None) -> None:
        self._ntuple = ntuple

    def __repr__(self) -> str:
        return (
            f"<RNTuple {self.GetName()!r} with {len(self._ntuple.fields)} fields "
            f"and {self.GetNEntries()} entries>"
        )

    def __getattr__(self, name: str) -> Any:
        """Whatever else a reader asks of it - its ``name``, its ``fields``, the pages it keeps -
        is the file's own RNTuple, which this class stands in front of rather than copies."""
        if name == "_ntuple":
            raise AttributeError(name)
        return getattr(self._ntuple, name)

    def __len__(self) -> int:
        return self.GetNEntries()

    def __getitem__(self, name: str) -> Any:
        """A field of it by name, as the file's own RNTuple is indexed - ``ntuple["x"]``."""
        return self._ntuple[name]

    def __contains__(self, name: Any) -> bool:
        """Whether a field of that name is here - ``ntuple["x"] in ntuple``, and a reader
        asking whether the file holds a field before it makes a view of it.

        Without this, Python looks a name up by indexing - ``self[0]``, ``self[1]`` - which
        a name-keyed RNTuple cannot answer, since index 0 is a field called ``"0"`` or
        nothing at all. A collection's items are fields of their own here, ``_0`` under the
        field that holds them, so a dotted name is looked for whole and then by its head.
        """
        return isinstance(name, str) and name in self._ntuple

    def get(self) -> RNTuple:
        """``get()``: the object itself, as the ``unique_ptr`` a macro holds points at it."""
        return self

    def GetName(self) -> str:
        """``GetName()``: the name the RNTuple was written under."""
        return str(self._ntuple.name)

    def GetDescription(self) -> str:
        """``GetDescription()``: the description its header holds, empty for none."""
        return str(getattr(self._ntuple, "description", ""))

    def GetNEntries(self) -> int:
        """``GetNEntries()``: how many entries the file says it holds."""
        return int(self._ntuple.num_entries)

    def GetDescriptor(self) -> Any:
        """``GetDescriptor()``: the schema and the clusters, as the footer describes them."""
        from .reading import RNTupleDescriptor

        return RNTupleDescriptor(self._ntuple)

    def GetModel(self) -> Any:
        """``GetModel()``: a model of the fields the file holds - its descriptor's own."""
        return self.GetDescriptor().CreateModel()

    def _anchor(self) -> Any:
        """The anchor the file lists this RNTuple under: the versions and the two links.

        An ``RNTuple`` is a key's payload, and what a program asks of it - where the header
        and the footer it points at start, how big they are - is that payload's own record,
        which the reader keeps as the store's anchor.
        """
        return self._ntuple._store.anchor

    def GetVersionEpoch(self) -> int:
        """``GetVersionEpoch()``: the format epoch the file was written in."""
        return int(self._anchor().version[0])

    def GetVersionMajor(self) -> int:
        """``GetVersionMajor()``: the major version the file was written in."""
        return int(self._anchor().version[1])

    def GetVersionMinor(self) -> int:
        """``GetVersionMinor()``: the minor version the file was written in."""
        return int(self._anchor().version[2])

    def GetVersionPatch(self) -> int:
        """``GetVersionPatch()``: the patch version the file was written in."""
        return int(self._anchor().version[3])

    def GetSeekHeader(self) -> int:
        """``GetSeekHeader()``: where the header starts, the ``TKey`` part excluded."""
        return int(self._anchor().header.offset)

    def GetNBytesHeader(self) -> int:
        """``GetNBytesHeader()``: how many bytes the header takes as it is stored - the
        compressed size, the length itself where it was not compressed."""
        return int(self._anchor().header.size)

    def GetLenHeader(self) -> int:
        """``GetLenHeader()``: how many bytes the header takes uncompressed."""
        return int(self._anchor().header.length)

    def GetSeekFooter(self) -> int:
        """``GetSeekFooter()``: where the footer starts, the ``TKey`` part excluded.

        A file a test patches is patched here: the bytes from this offset up to
        ``GetNBytesFooter()`` are the footer's own, with its checksum just past them.
        """
        return int(self._anchor().footer.offset)

    def GetNBytesFooter(self) -> int:
        """``GetNBytesFooter()``: how many bytes the footer takes as it is stored."""
        return int(self._anchor().footer.size)

    def GetLenFooter(self) -> int:
        """``GetLenFooter()``: how many bytes the footer takes uncompressed."""
        return int(self._anchor().footer.length)

    def GetMaxKeySize(self) -> int:
        """``GetMaxKeySize()``: the largest ``TKey`` payload the writer used, past which a
        blob is written as several keys."""
        return int(self._anchor().max_key)

    @staticmethod
    def version_written() -> tuple[int, int, int, int]:
        """The format version this library writes: epoch, major, minor and patch.

        A file's anchor keeps the four as they are, and a descriptor of them packs them
        into one number - which is what :meth:`GetCurrentVersion` answers.
        """
        from ...rntuple.writer import VERSION

        return tuple(int(part) for part in VERSION)  # type: ignore[return-value]

    @staticmethod
    def GetCurrentVersion() -> int:
        """``RNTuple::GetCurrentVersion()``: the version, epoch above major above the rest.

        ROOT packs the four 16-bit numbers of an anchor's version into one 64-bit word: the
        epoch in the top half, then the major version, the minor one and the patch.
        """
        epoch, major, minor, patch = RNTuple.version_written()
        return epoch << 48 | major << 32 | minor << 16 | patch


def BrowseRNTuple(ntuple: Any, browser: Any) -> None:
    """``ROOT::Internal::BrowseRNTuple(ntuple, browser)``: the RNTuple and each of its fields.

    ROOT adds the RNTuple under its own name and then a field of it for each top-level field,
    with no object behind the name - a field is not a ``TObject`` - which is why a browser's
    implementation is asked for the field's name alone. Browsing a field a second time, by
    ``TBrowser::ExecuteDefaultAction``, draws the column it holds.
    """
    held = ntuple.get() if hasattr(ntuple, "get") else ntuple
    browser.Add(held, held.GetName(), 0)
    for field in held.GetDescriptor().GetTopLevelFields():
        browser.Add(None, field.GetFieldName(), 0)
