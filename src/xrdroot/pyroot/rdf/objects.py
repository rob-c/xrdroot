"""A frame's column of collections of objects: an ``RVec`` of a class, read and written.

A tree holds a ``std::vector<ROOT::Math::XYZTVector>`` as one branch per
coordinate - ``tracks.fCoordinates.fX`` and its three fellows - so what a
frame reads as one entry's collection has to be made again from them, and
what ``Snapshot`` writes has to be split back into them. This is the ROOT
layer's half of that: the engine hands it the class a branch holds and the
members of each entry, and gets back the objects, ROOT's branch declaration
for writing them, and the columns such a branch is filled from.

The engine reaches this through :func:`kinds`, declared as the provider of
``rdf.objects``. A class this layer knows nothing about stays what it is, a
dictionary of its members per entry.
"""

from __future__ import annotations

from typing import Any

from ...wbranch import Collection, column_keys
from ...wclasses import harvested
from ..trees.objects import LORENTZ, Lorentzes
from ..trees.rebuild import rebuilt

__all__ = ["kinds"]


def _vector_kind(classname: str) -> RecordVectors | None:
    """Adapter for a ``vector<...>`` column holding declared records or nested vectors."""
    normalised = classname.replace("ROOT::VecOps::RVec<", "vector<").replace("std::", "")
    element = normalised[7:-1].strip()
    if element.startswith("vector<"):
        return _nested_vectors(normalised)
    return RecordVectors(normalised, element) if _declared_class(element) else None


def kinds(classname: str) -> FourVectors | DeclaredObjects | RecordVectors | None:
    """How a collection of ``classname`` or a declared C++ class is read and written."""
    from ...graph import GRAPHS
    from ...hist import HISTOGRAMS
    from ...profile import PROFILES

    if classname in GRAPHS or classname in HISTOGRAMS or classname in PROFILES:
        return StreamedObjects(classname)
    if _four_vectors(classname):
        return FourVectors(classname)
    if classname.startswith("vector<"):
        return _vector_kind(classname)
    cls = _declared_class(classname)
    if cls is not None:
        return DeclaredObjects(classname, cls)
    if classname in SHAPED:
        return ShapedObjects(classname)
    return None


def _declared_class(classname: str) -> type | None:
    """Locate a C++ class declared via ``pycint`` (carrying ``_cxx_layout_``) by name."""
    from ..core.declared import find_class

    found = find_class(classname)
    if isinstance(found, type) and hasattr(found, "_cxx_layout_"):
        return found
    return None


class _SnapshotObjects:
    classname: str

    def ntuple_field(self, rows: Any) -> tuple[Any, list[Any]]:
        """Use the model writer's schema and member conversion for computed records too."""
        from ..ntuple.fields import field_type
        from ..ntuple.writing import _snapshot

        kind = field_type(self.classname)
        return kind.spec, [_snapshot(row, kind) for row in rows]


class DeclaredObjects(_SnapshotObjects):
    """A single-object column of a declared C++ class: written via ``MacroWhole`` and rebuilt."""

    #: Marks one scalar object per entry (not a collection of objects).
    scalar = True
    __slots__ = ("classname", "_cls")

    def __init__(self, classname: str, cls: type | None = None) -> None:
        self.classname = classname
        self._cls = cls

    def _target_cls(self) -> type | None:
        return self._cls if self._cls is not None else _declared_class(self.classname)

    def column_type(self) -> str:
        return self.classname

    def read(self, rows: Any) -> list[Any]:
        cls = self._target_cls()
        return [rebuilt(self.classname, row, cls) if isinstance(row, dict) else row for row in rows]

    def spec(self, name: str) -> Any:
        from ..trees.objects import MacroWhole

        cls = self._target_cls()
        sample = cls() if cls is not None else None
        return MacroWhole().spec(sample, 0, None)

    def columns(self, name: str, values: Any) -> dict[str, Any]:
        from ..trees.objects import MacroWhole

        packer = MacroWhole()
        return {name: [packer.entry(each) for each in values]}


#: The classes ROOT's own reader gives an object of, one for each entry: a branch of a
#: ``TVector3`` is written whole by ROOT - it cannot be split - and a C++ function of such a
#: column is given the vector, not the members a whole branch is read as.
SHAPED = ("TVector3", "TLorentzVector")


class ShapedObjects(DeclaredObjects):
    """One ``TVector3`` or ``TLorentzVector`` each entry, made again from its members.

    A function a macro compiles over such a column takes the object - ``a.X()`` is a member
    access - so the dict of members one entry is read as is made into the object here, by the
    same :func:`~xrdroot.pyroot.trees.rebuild.rebuilt` that fills a reader's pointer. The
    branch written back is ROOT's own: whole, as a class that cannot be split is written.
    """

    def read(self, rows: Any) -> list[Any]:
        return [rebuilt(self.classname, row, None) if isinstance(row, dict) else row
                for row in rows]  # fmt: skip

    def spec(self, name: str) -> Any:
        from ...wbranch import Whole

        return Whole(self.classname, object=True, split=0)

    def columns(self, name: str, values: Any) -> dict[str, Any]:
        from ..trees.rootobjects import RootWhole

        packer = RootWhole(self.classname, (), split=-1)
        return {name: [packer.entry(each) for each in values]}


class StreamedObjects(DeclaredObjects):
    """Use the same object streamer for snapshots and ordinary tree branches."""

    def spec(self, name: str) -> Any:
        from ...wbranch import Whole
        from ..trees.rootobjects import KEPT_WHOLE

        return Whole(self.classname, object=self.classname not in KEPT_WHOLE, split=0)

    def columns(self, name: str, values: Any) -> dict[str, Any]:
        from ..trees.rootobjects import RootWhole

        packer = RootWhole(self.classname, (), split=0)
        return {name: [packer.entry(each) for each in values]}


class RecordVectors(_SnapshotObjects):
    """Unsplit vectors use the class dictionary for each element and for Snapshot."""

    def __init__(self, classname: str, element: str) -> None:
        self.classname, self._element = classname, element

    def column_type(self) -> str:
        return f"ROOT::VecOps::RVec<{self._element}>"

    def read(self, rows: Any) -> list[Any]:
        return [[rebuilt(self._element, item, None) for item in row] for row in rows]

    unpack = read

    def pack(self, rows: Any) -> list[Any]:
        from ..core.declared import catalogue_for, plain_value

        catalogue = catalogue_for(self._element)
        return [[plain_value(obj, self._element, catalogue).members for obj in row] for row in rows]

    def _writer(self) -> Any:
        from ..trees.objects import DeclaredRecords

        cls = _declared_class(self._element)
        assert cls is not None  # kinds only offers this adapter for a declared element
        return DeclaredRecords(self.classname, cls)

    def spec(self, name: str) -> Any:
        return self._writer().spec([], 0, None)

    def columns(self, name: str, values: Any) -> dict[str, Any]:
        writer = self._writer()
        return {name: [writer.entry(row) for row in values]}


def _nested_vectors(classname: str) -> RecordVectors | None:
    from ...wclasses import TYPES
    from ...wdeclared import parse_type

    found = parse_type(classname)
    while found.name == "vector" and len(found.args) == 1:
        found = found.args[0]
    element = found.text()
    if element not in TYPES and _declared_class(element) is None:
        return None
    return NestedVectors(parse_type(classname).text(), element)


class NestedVectors(RecordVectors):
    """Rows with independent counts at every depth, streamed as unsplit vectors."""

    def column_type(self) -> str:
        return self.classname.replace("vector<", "ROOT::VecOps::RVec<").replace(" >", ">")

    def _writer(self) -> Any:
        from ..trees.objects import _nested_writer

        return _nested_writer(self.classname)

    def read(self, rows: Any) -> list[Any]:
        from .rvec import RVec

        child = self.column_type().partition("<")[2][:-1]
        vector = RVec[child]
        return [_nested_row(row, vector) for row in rows]

    unpack = read

    def pack(self, rows: Any) -> list[Any]:
        return self.ntuple_field(rows)[1]


def _nested_row(row: Any, vector: Any) -> Any:
    """Rebuild inner vectors first so each comparison is element-wise."""
    if vector.value_type.startswith("ROOT::VecOps::RVec<"):
        return vector([_nested_row(item, vector.element) for item in row])
    if _declared_class(vector.value_type):
        return vector([rebuilt(vector.value_type, item, None) for item in row])
    return vector(row)


def _four_vectors(classname: str) -> bool:
    """Is this a collection of GenVector's Cartesian four-vectors?

    A branch spells the class out, ``vector<ROOT::Math::LorentzVector<
    ROOT::Math::PxPyPzE4D<double> > >``; a column a macro filled spells the
    typedef ``vector<ROOT::Math::XYZTVector>``. Whatever container holds them - the
    collection the branch was declared as - the coordinates are what makes them these.
    """
    from ...cppstd.containers import is_container_class

    return is_container_class(classname) and (
        "PxPyPzE4D" in classname or "XYZTVector" in classname
    )


class FourVectors:
    """A ``std::vector<ROOT::Math::XYZTVector>``: ROOT reads it as an ``RVec`` of the element
    class, and writes it with each coordinate in a branch of its own."""

    __slots__ = ("classname",)

    def __init__(self, classname: str) -> None:
        self.classname = classname

    def __getstate__(self) -> str:
        return self.classname  # a worker process is sent the class, which is all it holds

    def __setstate__(self, state: str) -> None:
        self.classname = state

    def column_type(self) -> str:
        """The C++ type of the column, an ``RVec`` of the class one element is."""
        element = self.classname[len("vector<") : -1]
        return f"ROOT::VecOps::RVec<{element}>"

    def read(self, rows: list[dict[str, Any]]) -> list[Any]:
        """Each entry's collection, made again from the coordinate columns under the branch."""
        return [rebuilt(self.classname, row, None) for row in rows]

    def pack(self, rows: list[Any]) -> list[list[tuple[float, ...]]]:
        """Each entry's collection as numbers, which a worker process can be sent."""
        return [[tuple(one._cartesian()) for one in row] for row in rows]

    def unpack(self, packed: list[list[tuple[float, ...]]]) -> list[Any]:
        """The collections those numbers were."""
        from ..core.genvector import XYZTVector

        return [[XYZTVector(*one) for one in row] for row in packed]

    def spec(self, name: str) -> Collection:
        """The branch ROOT declares for the column: the collection, split level and all."""
        layout = harvested(LORENTZ)
        assert layout is not None  # harvested from the 6.40 donor, see winfo
        return Collection(layout)

    def columns(self, name: str, values: Any) -> dict[str, Any]:
        """The columns a tree takes the collections from, by the names it gave them: each
        entry's length, and one column per coordinate."""
        kind = Lorentzes()
        keys = column_keys(name, self.spec(name).build(name, 32000))
        return kind.columns(keys, [kind.entry(each) for each in values])
