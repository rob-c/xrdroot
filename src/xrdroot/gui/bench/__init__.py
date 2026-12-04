"""The workbench without a window: the behaviour the Qt window and the browser page share.

See ``docs/architecture/the-workbench-is-the-window-a-new-root-user-starts-in.md``, and
``docs/architecture/the-workbench-looks-like-root-and-moves-like-a-modern-tool.md`` for the
loop a face in another process talks to.

The toolkit-free half of that loop is public here: the two services, the protocol they both
answer, the loop a service drives, and the snapshot a window paints from.
"""

from __future__ import annotations

from ._client import Delivery, InlineService, ProcessService, Service
from ._service import (
    CANCELLED,
    DONE,
    LANES,
    PROGRESS,
    READY,
    REFUSED,
    VERBS,
    Cancel,
    Done,
    Event,
    Loop,
    Progress,
    Request,
    Verb,
)
from ._snapshot import FileRow, Snapshot, Toggles, carried

__all__ = [
    "CANCELLED", "DONE", "LANES", "PROGRESS", "READY", "REFUSED", "VERBS",
    "Cancel", "Delivery", "Done", "Event", "FileRow", "InlineService",
    "Loop", "ProcessService", "Progress", "Request", "Service", "Snapshot",
    "Toggles", "Verb", "carried",
]  # fmt: skip
