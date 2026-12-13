"""ROOT's signals and slots, of the pads that send them: ``TQObject::Connect`` and ``Emit``.

A pad tells whoever asked that it was closed, cleared, modified or given a new range. What is
told - the slot - is named as ROOT has it named, by a string: a function of the program
``"closed(Int_t=3)"``, called with what the string says, or a method of an object, called with
as many of the signal's own arguments as it takes.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, ClassVar, NamedTuple

from ...pycxx.errors import CxxError
from ..core.messages import message

#: The signals of every pad, as its header marks them.
PAD_SIGNALS = frozenset(
    {"Closed()", "Modified()", "RangeChanged()", "RangeAxisChanged()", "Resized()", "UnZoomed()",
     "RecordPave(TObject*)", "RecordLatex(TObject*)", "EventPave()", "StartEditing()"}
)  # fmt: skip

#: What a canvas sends besides.
CANVAS_SIGNALS = frozenset(
    {"Picked(TPad*,TObject*,Int_t)", "Highlighted(TVirtualPad*,TObject*,Int_t,Int_t)",
     "ProcessedEvent(Int_t,Int_t,Int_t,TObject*)", "Selected(TVirtualPad*,TObject*,Int_t)",
     "Cleared(TVirtualPad*)"}
)  # fmt: skip


class _Connection(NamedTuple):
    """One slot listening: to which signal, of whose, by what name, and how it is called."""

    signal: str
    receiver: Any
    slot: str
    call: Callable[..., Any]


def _spelled(signature: Any) -> str:
    """A signature as it is compared: ``Cleared( const TVirtualPad * )`` without its spaces."""
    return str(signature).replace("const ", "").replace(" ", "")


def _somebody(receiver: Any) -> Any:
    """Who is to hear: nobody, for C++'s ``0`` and ``nullptr`` - but an empty list is somebody."""
    return None if isinstance(receiver, int) and receiver == 0 else receiver


def _evaluated(text: str) -> Any:
    """What the program knows by ``text``: a function's name, or the value of an argument."""
    from ..core.troot import gROOT  # which draws, and so imports the graphics

    return gROOT.ProcessLineFast(text)


def _function(receiver: Any, name: str) -> Any:
    """What the slot calls: the receiver's method, or the program's function. ``None`` if there
    is no such thing."""
    if receiver is not None:
        return getattr(receiver, name, None)
    try:
        return _evaluated(name)
    except CxxError:
        return None


def _slot(receiver: Any, text: str) -> Callable[..., Any] | None:
    """The slot ``text`` names, as something to call with the signal's arguments."""
    name, _, inside = text.rstrip(")").partition("(")
    function = _function(receiver, name)
    if not callable(function):
        return None
    wanted = [part for part in inside.split(",") if part]
    if any("=" in part for part in wanted):  # "closed(Int_t=3)": what it is always called with
        given = [_evaluated(part.partition("=")[2]) for part in wanted]
        return lambda *sent: function(*given)
    return lambda *sent: function(*sent[: len(wanted)])


class TPyDispatcher:
    """``TPyDispatcher``: a function of Python's as an object a signal can be connected to, its
    ``Dispatch`` the slot - with whatever the signal sends, as each of ROOT's overloads is."""

    def __init__(self, called: Callable[..., Any]) -> None:
        self._called = called

    def Dispatch(self, *arguments: Any) -> Any:
        return self._called(*arguments)


class Signals:
    """``TQObject``, as a pad is one: what it sends, and who is listening."""

    #: The signals the class has, spelled as :func:`_spelled` spells one.
    signals: ClassVar[frozenset[str]] = PAD_SIGNALS

    def _connections(self) -> list[_Connection]:
        held: list[_Connection] = self.__dict__.setdefault("_connected", [])
        return held

    def _sends(self, signal: str) -> bool:
        """Is there such a signal?"""
        return signal in self.signals

    def _signal_name(self, signal: str) -> str:
        """What a complaint calls it."""
        return f"{type(self).__name__}::{signal}"

    def Connect(self, signal: str, receiver_class: Any, receiver: Any, slot: str) -> bool:
        """``Connect(signal, class, receiver, slot)``: from now ``signal`` calls ``slot`` - a
        method of ``receiver``, or with none a function of the program."""
        receiver = _somebody(receiver)
        sent, heard = _spelled(signal), _spelled(slot)
        if not self._sends(sent):
            return _missing("signal", self._signal_name(sent))
        call = _slot(receiver, heard)
        if call is None:
            return _missing("slot", heard if receiver is None else f"{receiver_class}::{heard}")
        self._connections().append(_Connection(sent, receiver, heard, call))
        return True

    def Disconnect(self, signal: Any = None, receiver: Any = None, slot: Any = None) -> bool:
        """``Disconnect(signal, receiver, slot)``: stop telling them, each left out meaning any;
        and whether anyone was being told."""
        held = self._connections()
        asked = (signal and _spelled(signal), _somebody(receiver), slot and _spelled(slot))
        kept = [each for each in held if not _is(each, asked)]
        gone = len(kept) < len(held)
        held[:] = kept
        return gone

    def Emit(self, signal: str, *arguments: Any) -> None:
        """``Emit(signal, ...)``: everyone listening to it is told, in the order they asked."""
        sent = _spelled(signal)
        for each in list(self._connections()):
            if each.signal == sent:
                each.call(*arguments)

    def Closed(self) -> None:
        self.Emit("Closed()")

    def RangeChanged(self) -> None:
        self.Emit("RangeChanged()")

    def RangeAxisChanged(self) -> None:
        self.Emit("RangeAxisChanged()")

    def Resized(self) -> None:
        self.Emit("Resized()")

    def UnZoomed(self) -> None:
        self.Emit("UnZoomed()")


class TQObjSender(Signals):
    """``TQObjSender``: the signals of a class that is no ``TQObject``, as ``RQ_OBJECT`` in it
    has one hold them. It sends for another, whose member functions its signals are."""

    def __init__(self) -> None:
        self._sender: Any = None
        self._of = ""

    def SetSender(self, sender: Any) -> None:
        self._sender = sender

    def GetSender(self) -> Any:
        return self._sender

    def SetSenderClassName(self, name: str = "") -> None:
        self._of = str(name)

    def GetSenderClassName(self) -> str:
        return self._of

    def _sends(self, signal: str) -> bool:
        return callable(getattr(self._sender, signal.partition("(")[0], None))

    def _signal_name(self, signal: str) -> str:
        return f"{self._of}::{signal}"


class CanvasSignals(Signals):
    """The signals a canvas sends besides a pad's, each of which a program may send itself."""

    signals = PAD_SIGNALS | CANVAS_SIGNALS

    def Cleared(self, pad: Any) -> None:
        self.Emit("Cleared(TVirtualPad*)", pad)

    def Picked(self, pad: Any, selected: Any, event: int) -> None:
        self.Emit("Picked(TPad*,TObject*,Int_t)", pad, selected, event)

    def Selected(self, pad: Any = None, obj: Any = None, event: int = 0) -> None:
        self.Emit("Selected(TVirtualPad*,TObject*,Int_t)", pad, obj, event)

    def Highlighted(self, pad: Any, obj: Any, x: int, y: int) -> None:
        self.Emit("Highlighted(TVirtualPad*,TObject*,Int_t,Int_t)", pad, obj, x, y)

    def ProcessedEvent(self, event: int, x: int, y: int, selected: Any) -> None:
        self.Emit("ProcessedEvent(Int_t,Int_t,Int_t,TObject*)", event, x, y, selected)


def _is(held: _Connection, asked: tuple[Any, Any, Any]) -> bool:
    """Is this connection one of those asked for, where nothing given means any?"""
    signal, receiver, slot = asked
    return (
        (not signal or held.signal == signal)
        and (receiver is None or held.receiver is receiver)
        and (not slot or held.slot == slot)
    )


def _missing(what: str, name: str) -> bool:
    """ROOT's error for a signal or a slot there is none of."""
    message("Error", "TQObject::CheckConnectArgs", f"{what} {name} does not exist")
    return False
