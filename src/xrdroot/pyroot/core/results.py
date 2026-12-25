"""``ROOT::RResult<T>``: what a maker that may fail hands back, and how it says so.

ROOT's foundation layer answers a call that can refuse with a result rather than an
exception: the value, or the :class:`~xrdroot.errors.RError` saying why there is none. A
caller takes the value out with ``Unwrap()`` or ``Inspect()``, and either of them throws over
an error; a caller that reads nothing at all is told so at the ``;`` that destroys the
temporary, because ROOT's ``~RResultBase`` throws there. A result let go while another
exception unwinds the stack only warns - an exception out of a destructor ends the program -
and that warning, ``unhandled RResult exception during stack unwinding``, is what ROOT's
``gtest/core/foundation/testException`` asserts rather than reads.
"""

from __future__ import annotations

import sys
from typing import Any

from ...errors import RError, RException, RLocation
from . import messages

__all__ = ["RError", "RException", "RLocation", "RResult"]

#: The text ROOT appends to an error thrown by ``ThrowOnError()``, which sets the checked flag
#: first and so throws once: a result read the wrong way is said to have been read unchecked.
UNCHECKED = " (unchecked RResult access!)"

#: What ``ForwardError`` answers when it is asked to forward an error that never happened.
UNFORWARDED = "internal error: attempt to forward error of successful operation"

#: The warning a result destroyed while another exception unwinds prints instead of throwing.
UNWINDING = "unhandled RResult exception during stack unwinding"


class _Absent:
    """The value of a result that answers no value - ``RResult<void>``'s, and an error's."""


#: The one instance standing for "no value here", tested by identity.
ABSENT = _Absent()


class _Success:
    """``RResult<T>::Success()``: the result of a call that had nothing to answer.

    The translator writes ``RResult<void>::Success()`` as ``ROOT.RResult.Success['void']()``,
    since the template argument it is given says only which class answers, so this stands in
    for ``Success`` itself and answers the same empty success for every argument it is asked
    with.
    """

    def __getitem__(self, kind: Any) -> _Success:
        return self

    def __call__(self) -> RResult:
        return RResult()


class RResult:
    """``ROOT::RResult<T>``: a value, or the error that stopped one being made.

    ``RResult<T>`` is written ``RResult[T]`` in a translated program, and stands for this one
    class: nothing here checks that a value is of the type the program named.
    """

    #: ``RResult<T>::Success()``, reachable by subscript as a program writes it.
    Success = _Success()

    _value: Any
    _error: RError | None
    #: Has a caller looked at whether this result holds a value? ROOT's ``fIsChecked``.
    _checked: bool

    def __init__(self, value: Any = ABSENT, error: str | RError | None = None) -> None:
        """A result holding ``value``, or else ``error`` - which may be given as the value,
        as ``return RError(...)`` from a function that answers a result does.

        ``RResult`` deletes its copy constructor, so C++ never hands one result to another:
        a translation that builds a result out of one - ``RResult<void>::Success()`` read
        back through the class, or ``std::move(inner.Forward(...))``, whose type nothing
        here infers - means the whole of what the inner result holds, its error too. The
        checked flag is not carried over: what C++ builds there is a new result, and only
        the one that was looked at knows it was.
        """
        if isinstance(value, RResult):
            inner = value
            value, error = inner._value, inner._error
        if isinstance(value, RError):
            error, value = value, ABSENT
        self._value = value
        if error is None:
            self._error = None
        elif isinstance(error, RError):
            self._error = error
        else:
            self._error = RError(error)
        self._checked = False

    def __class_getitem__(cls, kind: Any) -> type[RResult]:
        return cls

    def IsValid(self) -> bool:
        return self._error is None

    def __bool__(self) -> bool:
        """``static_cast<bool>(res)``: whether there is a value, and a look that counts as the
        check that keeps the destructor from throwing."""
        self._checked = True
        return self._error is None

    def GetError(self) -> RError | None:
        """``GetError()``: why there is no value, and nothing at all when there is one."""
        return self._error

    def __repr__(self) -> str:
        if self._error is not None:
            return f"<RResult {self._error!r}>"
        shown = "void" if self._value is ABSENT else repr(self._value)
        return f"<RResult {shown}>"

    # -- reading the value -----------------------------------------------------

    def _thrown(self) -> RException:
        """The exception an error is thrown as; the ntuple layer's is also a ``ValueError``."""
        assert self._error is not None
        return RException(self._error)

    def Unwrap(self) -> Any:
        """``Unwrap()``: the value, as ROOT hands it over and throws where it has none."""
        if self._error is not None:
            raise self._thrown()
        return None if self._value is ABSENT else self._value

    def ThrowOnError(self) -> Any:
        """``ThrowOnError()``: the value, with the error it may carry thrown and marked read."""
        self._checked = True
        if self._error is not None:
            self._error.AppendToMessage(UNCHECKED)
            raise self._thrown()
        return None if self._value is ABSENT else self._value

    def Inspect(self) -> Any:
        """``Inspect()``: ``ThrowOnError()`` as ROOT's ``Inspect`` spells it."""
        return self.ThrowOnError()

    # -- forwarding an error ---------------------------------------------------

    def Forward(self, location: Any) -> RResult:
        """``Forward(location)``: the same result with the caller's frame added to its error."""
        if self._error is not None:
            self._error.AddFrame(location)
        return self

    def ForwardError(self, result: RResult, location: Any) -> RResult:
        """``ForwardError(result, location)``: the error ``result`` carries, with a frame for
        the function that forwards it - what ROOT's *static* ``ForwardError`` answers
        (``RError.hxx``), a successful operation being forwarded coming back as that
        function's own internal error rather than as a forwarded one.

        Being static, it reads the error out of the argument and not out of the object it is
        asked on. A translated ``res.ForwardError(std::move(res), ...)`` names one object
        twice, so the frame lands on that one result and it is answered back.
        """
        if result._error is None:
            result._error = RError(UNFORWARDED, location)
        else:
            result._error.AddFrame(location)
        return result

    # -- the end of the statement that made it ---------------------------------

    def _destruct(self) -> None:
        """``~RResultBase()``: an error nobody looked at is thrown as the statement ends.

        While another exception is unwinding the stack ROOT warns instead, and so does this:
        the result is let go in a ``finally`` that an exception is already passing through,
        and an exception raised there would replace the one being handled.
        """
        if self._error is None or self._checked:
            return
        if sys.exc_info()[0] is None:
            raise self._thrown()
        messages.Warning("ROOT::RResultBase::~RResultBase()", UNWINDING)
