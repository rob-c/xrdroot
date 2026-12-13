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
from ..core.strings import TString

__all__ = ["THttpCallArg"]

#: What ROOT writes for the type of an answer there is none of.
MISSING = "_404_"


#: What keeps a browser from showing an answer again that has changed since.
NO_CACHE = "private, no-cache, no-store, must-revalidate, max-age=0, proxy-revalidate, s-maxage=0"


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
    """A request - its method, path, file and query - and what it is answered with.

    What comes over a web socket is one too: its method is ``WS_CONNECT``, ``WS_READY``,
    ``WS_DATA`` or ``WS_CLOSE``, its number is the connection's, and the message is the data
    posted with it.
    """

    def __init__(self) -> None:
        super().__init__()
        self._method, self._path, self._file, self._query = "GET", "", "", ""
        self._type, self._content = "", b""
        self._headers: dict[str, str] = {}
        self._asked: dict[str, str] = {}
        self._posted: Any = ""
        self._top, self._user, self._socket = "", "", 0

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

    def SetPathName(self, name: Any) -> None:
        self._path = str(name)

    def SetFileName(self, name: Any) -> None:
        self._file = str(name)

    def SetTopName(self, name: Any) -> None:
        self._top = str(name)

    def GetTopName(self) -> str:
        return self._top

    def SetUserName(self, name: Any) -> None:
        self._user = str(name)

    def GetUserName(self) -> str | None:
        """``GetUserName``: who the browser said it is, null for a server that did not ask."""
        return self._user or None

    def GetPathName(self) -> str:
        return self._path

    def GetFileName(self) -> str:
        return self._file

    def SetQuery(self, query: Any) -> None:
        self._query = str(query)

    def GetQuery(self) -> str:
        """``GetQuery``: what was after the ``?``."""
        return self._query

    def SetRequestHeader(self, header: Any) -> None:
        """``SetRequestHeader``: every field of the request's header, a line each."""
        lines = (line.partition(":") for line in str(header).splitlines())
        self._asked = {name.strip(): value.strip() for name, colon, value in lines if colon}

    def NumRequestHeader(self) -> int:
        return len(self._asked)

    def GetRequestHeaderName(self, number: int) -> TString:
        """``GetRequestHeaderName``: the name of the field so many along, empty after the last."""
        return TString("".join(list(self._asked)[int(number) : int(number) + 1]))

    def GetRequestHeader(self, name: Any) -> TString:
        """``GetRequestHeader``: one field of the request's header, empty where it has none."""
        return TString(self._asked.get(str(name), ""))

    def SetPostData(self, data: Any, length: int | None = None, copy: bool = False) -> None:
        """``SetPostData``: what came with the request, or its first ``length`` bytes."""
        del copy  # it always is one
        whole = data if length is None else data[: int(length)]
        self._posted = whole if isinstance(whole, str) else bytes(whole)

    def GetPostData(self) -> Any:
        """``GetPostData``: what came with the request - text as text, and else the bytes."""
        return self._posted

    def GetPostDataLength(self) -> int:
        return len(_body(self._posted))

    def SetWSId(self, number: int) -> None:
        self._socket = int(number)

    def GetWSId(self) -> int:
        """``GetWSId``: which connection this came over, 0 for a request that did not."""
        return self._socket

    def GetWSKind(self) -> str:
        """``GetWSKind``: always a web socket. ROOT's long polls are not answered here."""
        return "websocket"

    def GetWSPlatform(self) -> str:
        return "http"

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

    def AddNoCacheHeader(self) -> None:
        """``AddNoCacheHeader``: the browser is to ask again each time."""
        self.AddHeader("Cache-Control", NO_CACHE)

    def GetHeader(self, name: Any) -> TString:
        """``GetHeader``: one field of the answer's header, empty where it is not set."""
        return TString(self._headers.get(str(name), ""))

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
