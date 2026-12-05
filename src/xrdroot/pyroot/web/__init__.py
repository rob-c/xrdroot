"""``THttpServer``: ROOT's HTTP server over the objects registered with it.

Its endpoints answer a browser - the hierarchy, one object's JSON, one object's
streamed record, the value of a method, a command - and nothing of the machine's
filesystem, which ROOT's ``AddLocation`` would also publish and this refuses.
"""

from __future__ import annotations

from .httpserver import THttpServer

__all__ = ["THttpServer"]
