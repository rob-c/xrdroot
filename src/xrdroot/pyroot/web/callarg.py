"""``THttpCallArg``: one request to a ``THttpServer``, and the answer a program writes to it.

A server answers what is registered with it; what it has no answer for it hands to its own
``MissedRequest``, which a program overrides in a class made from ``THttpServer`` to answer
paths of its own. The request is read from this object and the answer written into it - whole,
or a piece at a time while it is marked as ``chunked``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

from ...errors import UnsupportedFeatureError
from ..core.objects import TObject

__all__ = ["THttpCallArg"]

#: What ROOT writes for the type of an answer there is none of.
MISSING = "_404_"


def _body(content: Any) -> bytes:
    """What an answer holds, text or bytes, as the bytes sent."""
    return bytes(content) if isinstance(content, (bytes, bytearray)) else str(content).encode()


def _typed(kind: str) -> tuple[Callable[..., None], Callable[..., None]]:
    """``SetText`` and ``SetTextContent``, of an answer of the type ``kind``."""

    def typed(self: THttpCallArg) -> None:
        self.SetContentType(kind)

    def filled(self: THttpCallArg, content: Any) -> None:
        self.SetContentType(kind)
        self.SetContent(content)

    return typed, filled


class THttpCallArg(TObject):
    """A request - its method, path, file and query - and what it is answered with."""

    def __init__(self) -> None:
        super().__init__()
        self._method, self._path, self._file, self._query = "GET", "", "", ""
        self._type, self._content = "", b""
        self._headers: dict[str, str] = {}

    # -- the request -------------------------------------------------------------------

    def SetMethod(self, method: Any) -> None:
        self._method = str(method)

    def GetMethod(self) -> str:
        return self._method

    def IsMethod(self, name: Any) -> bool:
        return self._method == str(name)

    def IsPostMethod(self) -> bool:
        return self.IsMethod("POST")

    def SetPathAndFileName(self, full: Any) -> None:
        """``SetPathAndFileName``: what is after the last slash is the file, the rest the path."""
        path, _, self._file = str(full).rpartition("/")
        self._path = path.lstrip("/")

    def GetPathName(self) -> str:
        return self._path

    def GetFileName(self) -> str:
        return self._file

    def SetQuery(self, query: Any) -> None:
        self._query = str(query)

    def GetQuery(self) -> str:
        """``GetQuery``: what was after the ``?``."""
        return self._query

    # -- the answer --------------------------------------------------------------------

    def SetContentType(self, kind: Any) -> None:
        self._type = str(kind)

    def GetContentType(self) -> str:
        return self._type

    def IsContentType(self, kind: Any) -> bool:
        return self._type == str(kind)

    def Set404(self) -> None:
        """``Set404``: there is nothing at that path."""
        self.SetContentType(MISSING)

    def Is404(self) -> bool:
        return self.IsContentType(MISSING)

    def SetContent(self, content: Any) -> None:
        self._content = _body(content)

    def GetContent(self) -> bytes:
        return self._content

    def GetContentLength(self) -> int:
        return len(self._content)

    SetText, SetTextContent = _typed("text/plain")
    SetXml, SetXmlContent = _typed("text/xml")
    SetJson, SetJsonContent = _typed("application/json")
    SetBinary, SetBinaryContent = _typed("application/x-binary")

    def AddHeader(self, name: Any, value: Any) -> None:
        self._headers[str(name)] = str(value)

    SetExtraHeader = AddHeader

    def GetHeader(self, name: Any) -> str:
        """``GetHeader``: one field of the answer's header, empty where it is not set."""
        return self._headers.get(str(name), "")

    def headers(self) -> tuple[tuple[str, str], ...]:
        """The fields to send with the answer, but the one saying it is in pieces, which is the
        connection's to write."""
        return tuple(one for one in self._headers.items() if one[0] != "Transfer-Encoding")

    def SetChunked(self, on: bool = True) -> None:
        """``SetChunked``: this is a piece of the answer, and there is another after it."""
        self._headers.pop("Transfer-Encoding", None)
        if on:
            self.AddHeader("Transfer-Encoding", "chunked")

    def IsChunked(self) -> bool:
        return self.GetHeader("Transfer-Encoding") == "chunked"

    def pieces(self, asked: Callable[[THttpCallArg], None]) -> Iterator[bytes]:
        """The answer's pieces: ``asked`` is asked for another until one is empty, or is not
        marked as a piece and so is the last."""
        yield self._content
        while self.IsChunked() and self._content:
            self.SetContent("")
            asked(self)
            yield self._content

    def SetPostponed(self) -> None:
        """Refused: each request here is a thread's own, which answers it or does not."""
        raise UnsupportedFeatureError(
            "THttpCallArg::SetPostponed leaves a request to be answered later by another, and "
            "this server answers each in a thread of its own; wait in MissedRequest for what "
            "the answer needs, which holds up no other request"
        )

    def SetFile(self, filename: Any = None) -> None:
        """Refused, as ``THttpServer::AddLocation`` is: it serves a file of the disk."""
        raise UnsupportedFeatureError(
            f"THttpCallArg::SetFile({filename!r}) answers a request with a file of the local "
            "disk, and this server hands out none; read the file and give its text to "
            "SetTextContent"
        )
