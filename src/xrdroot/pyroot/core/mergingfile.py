"""``TParallelMergingFile``: a file in memory, sent to a program that merges it with others'.

Several programs filling the same histograms and trees open
``TFile::Open("out.root?pmerge=host:port", "RECREATE")``, and each ``Write`` sends what has
been written to the server at that address - ``parallelMergeServer.C`` is ROOT's - which
puts them all together into the one ``out.root``. What is sent, and the two numbers the
server greets a client with, are ROOT's, so either end may be ROOT.
"""

from __future__ import annotations

from typing import Any

from .files import DEFAULT_COMPRESSION, TMemFile
from .messages import message
from .net import TMessage, TSocket, kMESS_ANY

__all__ = ["TParallelMergingFile"]

#: Where the server is when the file's name does not say.
DEFAULT_HOST, DEFAULT_PORT = "localhost", 1095
#: The option of a file's URL that names the server: ``out.root?pmerge=localhost:1095``.
OPTION = "pmerge="
#: What the server's two greetings are: a client's number, and the protocol's.
GREETINGS = (0, 1)


def server_named(options: str) -> tuple[str, ...]:
    """What a socket to the server is made of: a host and a port, or a local path."""
    given = (each[len(OPTION) :] for each in options.split("&") if each.startswith(OPTION))
    place = next(given, "")
    if "/" in place:
        return (place,)
    host, _, port = place.partition(":")
    return host or DEFAULT_HOST, port or str(DEFAULT_PORT)


class TParallelMergingFile(TMemFile):
    """``TParallelMergingFile(name, option)``: ``name`` is the output's, and after a ``?`` the
    server's: ``out.root?pmerge=host:port``, or ``?pmerge=/path`` for a local socket."""

    CLASS_TITLE = "A ROOT file in memory, uploaded to a server that merges it"

    def __init__(
        self, fname: Any, option: Any = "", ftitle: Any = "",
        compress: int = DEFAULT_COMPRESSION,
    ) -> None:  # fmt: skip
        name, _, options = str(fname).partition("?")
        self._server = server_named(options)
        self._socket: Any = None
        self._client = -1
        super().__init__(name, option, ftitle, compress)

    def GetServerIdx(self) -> int:
        """``GetServerIdx``: the number the server gave this client, or ``-1`` before it has."""
        return self._client

    def OpenConnection(self) -> bool:
        """``OpenConnection``: reach the server, if it has not been, and take its greeting."""
        if self._socket is not None:
            return True
        where = ":".join(self._server)
        host, *port = self._server
        reached = TSocket(host, *[int(each) for each in port])
        if not reached.IsValid():
            message("Error", "TParallelMergingFile::UploadAndReset",
                    "Could not contact the server %s\n", where)  # fmt: skip
            return False
        greeted = [reached.Recv(), reached.Recv()]
        if None in greeted or tuple(each.What() for each in greeted) != GREETINGS:
            message("Error", "TParallelMergingFile::UploadAndReset",
                    "Unexpected server message from %s\n", where)  # fmt: skip
            reached.Close()
            return False
        self._socket, self._client = reached, greeted[0].ReadInt()
        message("Info", "TParallelMergingFile::UploadAndReset",
                "Connected to fastMergeServer version %d with index %d\n",
                greeted[1].ReadInt(), self._client)  # fmt: skip
        return True

    def UploadAndReset(self) -> bool:
        """``UploadAndReset``: send what has been written, and begin the file again."""
        if not self.OpenConnection():
            return False
        upload = TMessage(kMESS_ANY)
        upload.WriteInt(self._client)
        upload.WriteTString(self.GetName())
        upload.WriteLong64(self.GetSize())
        self.CopyTo(upload)
        sent = self._socket.Send(upload)
        if sent <= 0:
            message("Error", "TParallelMergingFile::UploadAndReset",
                    "Upload to the merging server failed with %d\n", sent)  # fmt: skip
            self._socket.Close()
            self._socket = None
            return False
        self.ResetAfterMerge()
        return True

    def Write(self, name: Any = None, option: int = 0, bufsize: int = 0) -> int:
        """``Write``: everything here written, and sent."""
        written = super().Write(None, option, bufsize)
        self.UploadAndReset()
        return written

    def DatasetCommitted(self) -> None:
        """An RNTuple in the file has been written whole: ROOT writes the file it is in, which
        for this one is to send it."""
        self.Write()

    def Close(self, option: str = "") -> None:
        """``Close``: the file finished, and the server told so. What was not written is not
        sent, as in ROOT."""
        super().Close(option)
        if self._socket is not None:
            self._socket.Send("Finished")
            self._socket.Close()
            self._socket = None
        self._client = -1
