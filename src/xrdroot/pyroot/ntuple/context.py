"""The ``with`` protocol ROOT's Python layer gives ``RNTupleWriter`` and ``RNTupleReader``.

ROOT wraps each of them in a ``RNTupleContextWrapper``: ``with`` hands the
object itself back, the end of the block gives the file back - so what was
written is closed - and every public attribute afterwards is refused, since
the object the wrapper held is gone. Asking for two blocks on one object at
once, or a second block after the first, is refused too. The messages are
ROOT's own word for word, because a test matches on them.
"""

from __future__ import annotations

from typing import Any, Literal

__all__: list[str] = []


class Guarded:
    """One ``with`` at a time, then nothing: what :class:`RNTupleReader` and a writer are.

    Subclasses say what ROOT's wrapper calls them - ``CONTEXT_NAME`` - and
    what giving the object up means, :meth:`_close`.
    """

    #: The word ROOT's wrapper puts in its refusals.
    CONTEXT_NAME = "RNTuple object"

    _in_context = False
    _closed = False

    def __enter__(self) -> Any:
        known = type(self).CONTEXT_NAME
        if self._closed:
            raise RuntimeError(f"cannot reuse {known} in multiple `with` statements")
        if self._in_context:
            raise RuntimeError(f"cannot nest `with` statements using the same {known}")
        self._in_context = True
        return self

    def __exit__(self, *args: Any) -> Literal[False]:
        self._close()
        self._in_context = False
        self._closed = True
        self.__class__ = _refusing(type(self))
        return False

    def _close(self) -> None:
        """What the end of the ``with`` block does to the object: ROOT's lets its pointer go."""

    def reset(self) -> None:
        """``reset()``: give the object up, as the end of a ``with`` block does.

        ROOT's Python layer holds a ``shared_ptr`` to the reader or the writer, and a
        macro that calls ``reset()`` on it lets it go there and then - the file is
        closed, and what the object still is refuses every name, as it does after the
        block. What other things the macro took hold of first - an entry token, whose
        own ``SetEntryNumber`` keeps working - is what they were.
        """
        self._close()
        self._in_context, self._closed = False, True
        self.__class__ = _refusing(type(self))


#: Each class's refusing subclass, made the first time an object of the class is given up.
_REFUSING: dict[type[Guarded], type[Guarded]] = {}


def _refusing(kind: type[Guarded]) -> type[Guarded]:
    """``kind`` as an object is once its ``with`` block is over: every public name refused.

    The refusal lives on a subclass the object becomes at the end of the block rather
    than on :class:`Guarded` itself, so that an open reader pays nothing for it - a
    loop that reads a vector an item at a time asks the reader for its column millions
    of times, and a ``__getattribute__`` of Python's own on every one of those lookups
    was most of what the loop cost.
    """
    found = _REFUSING.get(kind)
    if found is None:
        found = _REFUSING[kind] = type(kind.__name__, (kind,), {
            "__getattribute__": _refused,
            "__module__": kind.__module__,
            "__qualname__": kind.__qualname__,
        })  # fmt: skip
    return found


def _refused(self: Guarded, name: str) -> Any:
    if not name.startswith("_"):
        known = object.__getattribute__(self, "CONTEXT_NAME")
        raise RuntimeError(f"cannot access {known} after the `with` statement is exited")
    return object.__getattribute__(self, name)
