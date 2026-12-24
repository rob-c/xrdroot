"""Where a target's URL is read: the transport, asked for when it is needed.

``xrdclient`` is a hard dependency of this package, but nothing a command that
reads a local file does needs it - and importing it is twenty-six milliseconds
of every process, a tenth of what a command costs before it does anything. A
target is handed to it when one is opened, and never before; what opens and
reads it asks for :mod:`xrdclient.io` itself, at the same moment.

A mirror of the remote files may be asked for with :data:`MIRROR_ENV`, which
says where it is kept. A remote file is copied there the first time it is
opened and read from the copy ever after: a test harness that runs the same
few hundred tutorials again and again over a slow link reads each dataset
once, and no tutorial's verdict then depends on the network's mood. The copy
is a snapshot, as the harness's own oracle outputs are - delete the directory
to take a fresh one.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from xrdclient.url import XRootDURL

__all__ = ["MIRROR_ENV", "mirrored", "parse"]

#: The environment variable that names the directory a mirror of the remote files
#: is kept in, where one is wanted at all.
MIRROR_ENV = "XRDROOT_REMOTE_MIRROR"


def parse(target: Any) -> XRootDURL:
    """A path or URL as the transport reads it: its scheme, host and path."""
    from xrdclient.url import parse as read

    return read(target)


def mirrored(target: Any) -> Path | None:
    """Where a mirror would keep ``target``, or ``None`` when there is no mirror of it.

    The host is kept below the root, so two servers can agree on a path and
    still hold different files. A local target is never mirrored - it is its
    own copy already.
    """
    root = os.environ.get(MIRROR_ENV, "")
    if not root or "://" not in str(target):
        return None
    url = parse(target)
    if url.is_local:
        return None
    return Path(root) / url.host / str(url.path).lstrip("/")
