"""``RooFit::Evaluator`` and the batch-mode helpers RooFit's C++ tests drive by hand.

A likelihood that evaluates a whole batch of events at once is made of three things: a
model compiled for its normalisation set (``RooFit::Detail::compileForNormSet<T>``), the
columns of the dataset as spans (:class:`BatchModeDataHelpers`), and the evaluator that
takes those columns and answers one value per event (:class:`Evaluator`).

The engine evaluates one event at a time and has no batch interface; the shape of ROOT's is
given here so a translated C++ test that drives the batch path itself finds the names, the
signatures and the spans it expects.
"""

from __future__ import annotations

from typing import Any, NamedTuple

import numpy as np

from ...cppstd.containers import std
from ...roofit import detail

__all__ = ["BatchModeDataHelpers", "Detail", "Evaluator"]


class _CompileForNormSet:
    """``RooFit::Detail::compileForNormSet<T>(arg, normSet)``: the C++ function template.

    The template argument is one the translator spells as a subscript on the callee, so
    ``compileForNormSet['RooAbsReal']`` answers this class itself and calling it makes the
    model ready for its normalisation set, exactly as the engine's function does.
    """

    def __class_getitem__(cls, kind: Any) -> type[_CompileForNormSet]:
        return cls

    def __new__(cls, arg: Any, normSet: Any) -> Any:
        return detail.Detail.compileForNormSet(arg, normSet)


class Detail:
    """``RooFit::Detail``: the JSON document classes and the normalisation-set template."""

    JSONNode = detail.Detail.JSONNode
    JSONTree = detail.Detail.JSONTree
    CompileContext = detail.Detail.CompileContext
    compileForNormSet = _CompileForNormSet


class _DataSpan(NamedTuple):
    """One entry of a data map: the variable the column belongs to, and the column itself."""

    first: Any
    second: Any


class Evaluator:
    """``RooFit::Evaluator``: a compiled model evaluated over a whole batch of events.

    The model is the one ``compileForNormSet`` made. :meth:`setInput` hands the variable
    called ``name`` its column; :meth:`run` evaluates the model at every event, in the order
    the columns were given, and answers the values as a span of doubles - what ROOT's
    ``std::span<const double>`` is here.
    """

    def __init__(self, absReal: Any, useGPU: bool = False) -> None:
        self._top = absReal
        self._columns: dict[str, Any] = {}
        self._use_gpu = bool(useGPU)

    def setInput(self, name: Any, inputArray: Any, isOnDevice: bool = False) -> None:
        """``setInput``: hand the variable called ``name`` this column of the batch's values."""
        self._columns[str(name)] = inputArray

    def run(self) -> Any:
        """``run()``: the model's value at every event, as a span the caller can read.

        The model is evaluated once over the whole batch: the engine's ``value`` takes a
        context naming each variable's column, so one call answers every event as a NumPy
        array rather than reading the model one event at a time. Without any column, the
        model is evaluated once at its current variable values, answering one value as ROOT's
        evaluator does.
        """
        leaves = {one.GetName() for one in self._top.leaves()}
        columns = {
            name: np.asarray(list(values), dtype=float)
            for name, values in self._columns.items()
            if name in leaves
        }
        if not columns:
            return std.span(np.full(1, float(self._top.value({})), dtype=float))
        size = max((len(column) for column in columns.values()), default=0)
        if not size:
            return std.span(np.empty(0, dtype=float))
        found = np.asarray(self._top.value(columns), dtype=float)
        if found.ndim == 0:
            found = np.full(size, float(found))
        return std.span(found)


class BatchModeDataHelpers:
    """``RooFit::BatchModeDataHelpers``: a dataset's columns as spans in a map by name."""

    @staticmethod
    def getDataSpans(
        data: Any,
        rangeName: Any = "",
        simPdf: Any = None,
        skipZeroWeights: Any = False,
        takeGlobalObservablesFromData: Any = True,
        buffers: Any = None,
    ) -> list[_DataSpan]:
        """``getDataSpans``: one span per variable of ``data``, keyed by the variable itself.

        Every column of the dataset is given whole, in the dataset's order; the evaluator
        matches each key's name to the model's variables. ``buffers`` is where ROOT keeps the
        spans alive, which a span over the data's own NumPy column does not need.
        """
        return [
            _DataSpan(
                one,
                std.span(np.asarray(data.column(one.GetName()), dtype=float)),
            )
            for one in data.get()
        ]
