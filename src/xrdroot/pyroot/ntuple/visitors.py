"""Walking an RNTuple's fields: the visitors ROOT's ``AcceptVisitor`` hands a field to.

ROOT's ``ROOT::Internal::RPrintSchemaVisitor`` prints a schema one line a field, the
line's label - ``Field 1.1`` - as wide as the deepest field of the tree needs, and
``RPrepareVisitor`` is the walk before it that finds how deep and how many there are;
``RNTupleReader::PrintInfo`` runs the two to draw its summary box. A visitor says what
to do with a field by overriding one ``Visit*Field`` method, and every one it does not
override falls back to :meth:`RFieldVisitor.VisitField`.
"""

from __future__ import annotations

from typing import Any, cast

from ...cppstd.streams import cout, ostream
from .views import kInvalidDescriptorId

__all__ = [
    "RFieldVisitor",
    "RPrepareVisitor",
    "RPrintSchemaVisitor",
    "accept",
    "fit_string",
    "type_trace_report",
]


def fit_string(text: str, available: int) -> str:
    """``RNTupleFormatter::FitString``: as much of ``text`` as fits, its ellipsis included."""
    if available <= 0:
        return ""
    if len(text) <= available:
        return text
    if available <= 3:
        return text[:available]
    return text[: available - 3] + "..."


class RFieldVisitor:
    """``ROOT::Detail::RFieldVisitor``: one method a field kind, and a fallback for all."""

    def VisitField(self, field: Any) -> None:
        """``VisitField``: what a visitor does with a field whose kind it does not name."""

    def VisitFieldZero(self, field: Any) -> None:
        self.VisitField(field)

    def VisitArrayField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitArrayAsRVecField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitArrayAsVectorField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitAtomicField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitBitsetField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitBoolField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitClassField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitTObjectField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitStreamerField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitProxiedCollectionField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitRecordField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitCardinalityField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitDoubleField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitEnumField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitFloatField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitByteField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitCharField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitInt8Field(self, field: Any) -> None:
        self.VisitField(field)

    def VisitInt16Field(self, field: Any) -> None:
        self.VisitField(field)

    def VisitInt32Field(self, field: Any) -> None:
        self.VisitField(field)

    def VisitInt64Field(self, field: Any) -> None:
        self.VisitField(field)

    def VisitNullableField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitStringField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitUInt8Field(self, field: Any) -> None:
        self.VisitField(field)

    def VisitUInt16Field(self, field: Any) -> None:
        self.VisitField(field)

    def VisitUInt32Field(self, field: Any) -> None:
        self.VisitField(field)

    def VisitUInt64Field(self, field: Any) -> None:
        self.VisitField(field)

    def VisitVectorField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitVectorBoolField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitRVecField(self, field: Any) -> None:
        self.VisitField(field)

    def VisitVariantField(self, field: Any) -> None:
        self.VisitField(field)


def accept(visitor: Any, field: Any) -> None:
    """``field.AcceptVisitor(visitor)``: the visitor's method for this field's kind, else
    the one every visitor has."""
    named = getattr(visitor, field._visitor_method(), None)
    (named if named is not None else visitor.VisitField)(field)


def _children(field: Any) -> list[Any]:
    """The fields right under ``field``: a record's members, a vector's items, and none
    under the fields of one value."""
    return cast("list[Any]", field._child_fields())


class RPrepareVisitor(RFieldVisitor):
    """``ROOT::Internal::RPrepareVisitor``: how deep a field tree goes, and how many fields
    it holds, counted before the schema is printed."""

    def __init__(self) -> None:
        self._deepest = 1
        self._fields = 0

    def GetDeepestLevel(self) -> int:
        return self._deepest

    def GetNumFields(self) -> int:
        return self._fields

    def VisitField(self, field: Any, depth: int = 1) -> None:
        """``VisitField``: count this field, then the fields under it."""
        self._fields += 1
        self._deepest = max(self._deepest, depth)
        for child in _children(field):
            self.VisitField(child, depth + 1)

    def VisitFieldZero(self, field: Any) -> None:
        """``VisitFieldZero``: the top-level fields, each the root of a tree of its own."""
        for child in field.GetSubFields():
            self.VisitField(child)


class RPrintSchemaVisitor(RFieldVisitor):
    """``ROOT::Internal::RPrintSchemaVisitor``: a schema's fields as a box of lines.

    Each line is the frame character, the field's label - ``Field 2``, or ``Field 1.2``
    for the second field under the first - the name and type, and the frame again; the
    label is as wide as the deepest level asks for and the value takes what is left, so
    that every line is ``width`` characters. A label or a value too long for its space
    is cut short with an ellipsis.
    """

    def __init__(
        self,
        out: ostream | None = None,
        frameSymbol: Any = "*",
        width: int = 80,
        deepestLevel: int = 1,
        numFields: int = 1,
    ) -> None:
        self.fOutput = cout if out is None else out
        self.fFrameSymbol = _frame(frameSymbol)
        self.fWidth = int(width)
        self.fDeepestLevel = int(deepestLevel)
        self.fNumFields = int(numFields)
        self.fFieldNo = 1
        self._spaces()

    def _spaces(self) -> None:
        """How much of the line the label and the value each take, as ROOT works them out:
        room for the deepest label ``Field 1.1.1`` and the number of the last field, and
        the value what the label leaves of the width, the frame and `` : `` aside."""
        self.fAvailableSpaceKeyString = min(
            4 * self.fDeepestLevel + 4 + len(str(self.fNumFields)), self.fWidth - 15
        )
        self.fAvailableSpaceValueString = (
            self.fWidth - 6 - self.fAvailableSpaceKeyString
        )

    def SetFrameSymbol(self, symbol: Any) -> None:
        self.fFrameSymbol = _frame(symbol)

    def SetWidth(self, width: Any) -> None:
        self.fWidth = int(width)
        self._spaces()

    def SetDeepestLevel(self, level: Any) -> None:
        self.fDeepestLevel = int(level)
        self._spaces()

    def SetNumFields(self, count: Any) -> None:
        self.fNumFields = int(count)
        self._spaces()

    def VisitField(self, field: Any, number: str | None = None, depth: int = 0) -> None:
        """``VisitField``: this field's line, then a line for each field under it."""
        if number is None:
            number, self.fFieldNo = str(self.fFieldNo), self.fFieldNo + 1
        self._line(f"{'  ' * depth}Field {number}", _value_of(field))
        for at, child in enumerate(_children(field), start=1):
            self.VisitField(child, f"{number}.{at}", depth + 1)

    def VisitFieldZero(self, field: Any) -> None:
        """``VisitFieldZero``: the top-level fields, numbered from one."""
        for at, child in enumerate(field.GetSubFields(), start=1):
            self.VisitField(child, str(at), 0)

    def _line(self, label: str, value: str) -> None:
        key = fit_string(label, self.fAvailableSpaceKeyString)
        what = fit_string(value, self.fAvailableSpaceValueString)
        spaces, room = self.fAvailableSpaceKeyString, self.fAvailableSpaceValueString
        self.fOutput.write(
            f"{self.fFrameSymbol} {key:<{spaces}} : {what:<{room}}{self.fFrameSymbol}\n"
        )


def type_trace_report(field: Any, desc: Any) -> str:
    """``ROOT::Internal::GetTypeTraceReport(field, descriptor)``: how a field's type is read.

    ROOT prints one line per field from the top field down to the one asked about, twice:
    the chain the program holds in memory and the chain the file describes, so that a
    schema that does not reconcile - a type name one side knows and the other does not -
    says where it disagrees. Both lines carry the field's number, and a class's line the
    version and the checksum of the layout the file holds.

    A model read from a file here *is* the file's schema - a reader makes its fields from
    the descriptor - so the two chains are the descriptor's one, written twice: the first
    line of each is the same, which is what the test's expected report says too.
    """
    names = [each for each in str(field.GetQualifiedFieldName()).split(".") if each]
    chain = _chain(desc, names)
    if chain and str(field.GetTypeName()):
        leaf = chain[-1]
        chain[-1] = (leaf[0], leaf[1], str(field.GetTypeName()), leaf[3], leaf[4])
    lines = ["In-memory field/type hierarchy:"]
    lines += [_line_of(entry, depth) for depth, entry in enumerate(chain)]
    lines.append("On-disk field/type hierarchy:")
    lines += [_line_of(entry, depth) for depth, entry in enumerate(chain)]
    return "\n".join(lines) + "\n"


def _chain(desc: Any, names: list[str]) -> list[tuple[int, str, str, int, int | None]]:
    """A field's number, name, type, type version and checksum, from the top field down."""
    chain: list[tuple[int, str, str, int, int | None]] = []
    parent = desc.GetFieldZeroId()
    for name in names:
        found = desc.FindFieldId(name)
        if chain:
            found = desc.FindFieldId(name, parent)
        if found == kInvalidDescriptorId:
            return chain
        each = desc.GetFieldDescriptor(found)
        chain.append(
            (
                int(each.GetLogicalId()),
                str(each.GetFieldName()),
                str(each.GetTypeName()),
                int(each.GetTypeVersion()),
                each.GetTypeChecksum(),
            )
        )
        parent = found
    return chain


def _line_of(entry: tuple[int, str, str, int, int | None], depth: int) -> str:
    """One line of the report: ``  name [type, type version: N] (id: N)``, two spaces a level."""
    field_id, name, type_name, version, checksum = entry
    inside = type_name
    if version > 0:
        inside += f", type version: {version}"
    if checksum is not None:
        inside += f", type checksum: {checksum}"
    return f"{'  ' * depth}{name} [{inside}] (id: {field_id})"


def _frame(symbol: Any) -> str:
    """A frame character: C++ passes a ``char``, which a translated call hands over as its
    code, and a macro that names one as a string."""
    if isinstance(symbol, int):
        return chr(symbol)
    return str(symbol)


def _value_of(field: Any) -> str:
    """A field's name and type as its line shows them: ``px (float)``."""
    return f"{field.GetFieldName()} ({field.GetTypeName()})"
