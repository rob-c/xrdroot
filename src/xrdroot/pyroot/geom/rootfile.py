"""The geometry a ROOT file holds, made into a ``TGeoManager`` as ``Import`` makes one.

``TGeoManager::Export`` writes a geometry as a ROOT file - a ``TGeoManager``
key among the file's records - and ``Import`` opens that file and reads the
manager back; ROOT's own ``roottest/root/io/geo`` keeps eighteen geometries
so. The file is read by the reader every ROOT file is read with, which hands
back the manager's members as plain tables, and
:mod:`~xrdroot.pyroot.geom.managerread` makes the manager again from them.
"""

from __future__ import annotations

from typing import Any

from ...errors import UnsupportedFeatureError
from ...streamers import read_layouts
from ...writer import create, info_entry
from ..core.files import TFile
from .manager import TGeoManager
from .managerread import built
from .managerwrite import manager_record

__all__ = ["from_file", "to_file"]

def from_file(filename: str) -> TGeoManager:
    """The ``TGeoManager`` the ROOT file at ``filename`` holds, closed and current. One on the
    web is read through ``TFile``'s cache, which keeps a copy where ``SetCacheFileDir`` said."""
    cached = ("CACHEREAD",) if "http" in filename else ()
    reading = TFile.Open(filename, *cached)
    if reading is None:
        raise UnsupportedFeatureError(
            f"the file {filename!r} is neither a GDML document nor a ROOT file, so there is no "
            f"geometry in it for TGeoManager::Import to read; name a .gdml file, or a ROOT file "
            f"holding a TGeoManager"
        )
    key = _manager_key(reading, filename)
    read = reading.Get(key.GetName())
    if isinstance(read, TGeoManager):
        return _recorded(read, reading, key, read) if read._from_record else read
    members = getattr(read, "_xrd", None)
    if not isinstance(members, dict):
        raise UnsupportedFeatureError(
            f"the TGeoManager in {filename!r} was read as no more than its name, so the "
            f"geometry it holds is not there to be built; write the geometry as GDML and read "
            f"that instead"
        )
    return _recorded(built(members), reading, key, read)


def _recorded(manager: TGeoManager, reading: Any, key: Any, read: Any) -> TGeoManager:
    """The manager, told which record it was read from, so ``Export`` can write it again.

    What a ``TGeoManager`` is, is thirty-odd members ROOT streams for the class itself: its
    materials, media, solids, matrices, volumes and the placements between them, each the
    object the file described it as. Reading one rebuilds the tree xrdroot answers
    questions with; the record it was read from - the key's own bytes, and the descriptions
    the file described those classes with - is what makes it that geometry again, and
    writing those into a new file is what ``TGeoManager::Export`` does with a geometry, and
    ``roottest/root/io/geo`` exports nothing else. Saying the same bytes again one member at
    a time is what the writer would cost for them: 3.1M records and 108 s for e907's 16722
    nodes, where the file already holds the record.
    """
    source = reading._reading._source
    manager._recorded = (str(key.GetName()), str(read.GetTitle()), key._key.payload(source),
                         read_layouts(source))
    return manager


class _Streamed:
    """A record another file streamed, written out as it was read - what ``root_payload``
    hands the writer, where :class:`~.wdobjects.DeclaredObject` has members to lay out."""

    def __init__(self, classname: str, title: str, payload: bytes,
                 carried: dict[tuple[str, int], bytes]) -> None:
        self.classname = classname
        self.title = title
        self.payload = payload
        self.carried = carried

    def root_payload(
        self, keylen: int
    ) -> tuple[bytes, tuple[str, ...], dict[tuple[str, int], bytes]]:
        """The record's bytes, ROOT's classes it reached - which it names itself - and the
        descriptions the file it came from described them with.

        ``keylen`` is what the record knows of the key in front of it, and ROOT's
        ``TGeoManager`` needs nothing of one: every byte count inside the record is counted
        from the record's own start, which is why the same bytes are the same geometry under
        any name.
        """
        return self.payload, (), self.carried


def to_file(manager: Any, filename: str, name: str = "", voxels: bool = True) -> int:
    """``manager``, written as the ROOT file ``filename`` names - what ``Export`` writes - in a
    key called ``name``, or what the geometry is.

    A geometry read from a file is the record it was read from, written out again by the
    descriptions the source file described its classes with, which the new file carries too,
    so that it is read back by ROOT as the geometry that went in. One made in memory is made
    into such a record first, with the slices of its volumes when ``voxels`` says so.
    """
    recorded = manager._recorded
    if recorded is None:
        record = manager_record(manager, voxels)
        with create(filename) as writing:
            writing.write(name or manager.GetName(), record)
        return 1
    kept, title, payload, layouts = recorded
    name = name or kept
    carried = {(classname, version): info_entry(classname, sum_, version, elements)
               for classname, ((sum_, version, elements),) in layouts.items()}
    with create(filename, title=title) as writing:
        writing.write(name, _Streamed("TGeoManager", title, payload, carried))
    return 1


def _manager_key(reading: Any, filename: str) -> Any:
    """The first key of the file holding a ``TGeoManager``, as ROOT's ``Import`` finds it."""
    for key in reading.GetListOfKeys():
        if key.GetClassName() == "TGeoManager":
            return key
    raise UnsupportedFeatureError(
        f"the ROOT file {filename!r} holds no TGeoManager, so there is no geometry in it to "
        f"read; read the file that holds the geometry, or build it with TGeoManager's own "
        f"methods instead"
    )


def geometry_from_record(members: Any) -> TGeoManager:
    """A ``TGeoManager`` read from a file's key, made current, as ``TFile::Get`` reads one."""
    made = built(members)
    made._from_record = True
    return made
