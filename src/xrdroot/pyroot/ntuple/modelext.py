"""``RNTupleModelUpdater``: fields added to an RNTuple after it has been filled into.

ROOT writes the schema in the file's header, once, when the RNTuple is made; a field
added later has no place there, so it goes into the footer's *header extension*, and
the columns it brings are deferred - they hold no value for the entries written before
the field existed, which a reader answers with zeros.

An update runs between :meth:`BeginUpdate` and :meth:`CommitUpdate`, and the model is
unfrozen for its length: a field is made with :meth:`MakeField`, added whole with
:meth:`AddField`, or projected onto another field's values with
:meth:`AddProjectedField`, as the model itself takes them.
"""

from __future__ import annotations

from typing import Any

from ..core.objects import typed
from .model import RException, RNTupleModel

__all__ = ["RNTupleModelUpdater"]


class RNTupleModelUpdater:
    """``ROOT::RNTupleModelUpdater``: one written RNTuple's model, grown a field at a time."""

    def __init__(self, writer: Any) -> None:
        self._writer = writer
        self._model: RNTupleModel = writer.GetModel()
        #: Whether an update is running: ROOT refuses both a second begin and a bare commit.
        self._updating = False
        #: The top-level fields and projected fields this update adds, in the order it adds
        #: them, which is the order the file's schema grows in.
        self._added: list[str] = []
        self._projected: list[str] = []

    def __repr__(self) -> str:
        return f"<RNTupleModelUpdater of {self._writer._sink.ntuple.name!r}>"

    def BeginUpdate(self) -> None:
        """``BeginUpdate()``: the model unfrozen, so that fields can be added to it."""
        if self._updating:
            raise RException(
                "an update is already in progress: CommitUpdate() ends the one that is "
                "running before another can begin"
            )
        self._model.Unfreeze()
        self._model._updating = True
        self._updating = True
        self._added, self._projected = [], []

    @typed
    def MakeField(self, kind: Any, name: Any, description: Any = "") -> Any:
        """``MakeField<T>(name)``: a new field, and the holder of its value in the entry."""
        self._require_updating("MakeField")
        made = self._model._made_field(kind, name, description)
        self._added.append(str(name))
        return made

    def AddField(self, field: Any, parent: Any = "") -> None:
        """``AddField(field[, parent])``: a field made apart joined to the model.

        ``parent`` names an untyped record the field is a member of, which is what grows a
        record's memory layout rather than the model's list of fields.
        """
        self._require_updating("AddField")
        if field is None:
            raise RException("Cannot add a null field to an RNTuple model.")
        if str(parent):
            self._model._extend_record(str(parent), field)
            return
        self._model.AddField(field)
        self._added.append(str(field.GetFieldName()))

    def AddProjectedField(self, field: Any, mapping: Any) -> Any:
        """``AddProjectedField(field, mapping)``: a field reading another field's values."""
        self._require_updating("AddProjectedField")
        made = self._model.AddProjectedField(field, mapping)
        if made:
            self._projected.append(str(field.GetFieldName()))
        return made

    def CommitUpdate(self) -> None:
        """``CommitUpdate()``: the fields added to the file's schema, from the next entry on."""
        self._require_updating("CommitUpdate")
        added = [self._model.fields()[name] for name in self._added]
        streamer = [field.GetFieldName() for field in added if _is_streamer(field)]
        if streamer:
            raise RException(
                "a Model cannot be extended with Streamer fields: the class a streamer "
                f"field reads has no dictionary the extension could be read back with "
                f"({', '.join(streamer)})"
            )
        sink = self._writer._sink
        # The entries gathered so far are a batch of the width the model had before the
        # update, and they go into the file before the schema grows.
        self._writer._flush()
        for name, field in zip(self._added, added, strict=True):
            sink.add_field(name, field.kind())
        for name in self._projected:
            projection = self._model.projected()[name]
            sink.add_projection(name, projection.field, projection.source_of_top())
        self._writer._rebuild_batch()
        self._model.Freeze()
        self._model._updating = False
        self._updating = False
        self._added, self._projected = [], []

    def _require_updating(self, what: str) -> None:
        """ROOT's refusal to change a model no update is running for."""
        if not self._updating:
            raise RException(
                f"no update in progress: {what}() is called between BeginUpdate() and "
                f"CommitUpdate(), which is the only time the model may be extended"
            )


def _is_streamer(field: Any) -> bool:
    """Whether a field is an ``RStreamerField``, which no late model extension takes."""
    return type(field).__name__ in ("RStreamerField", "_StreamerField")
