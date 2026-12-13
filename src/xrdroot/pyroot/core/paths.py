"""Paths as ROOT expands them: ``~`` and ``$VARIABLE``, with ``$ROOTSYS`` where there is none.

ROOT sets ``ROOTSYS`` for itself when nobody has, so a macro may write ``$ROOTSYS/tutorials``
whatever the shell was told. There is no such place here; but the tutorials may be somewhere,
and ``ROOT_TUTORIAL_DIR`` says where, so a name that starts there is looked for there.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

__all__ = ["ETC", "expanded", "tutorials"]

#: What is ``$ROOTSYS/etc`` here: the files of ROOT's own that programs copy out of it.
#: ``HistFactorySchema.dtd`` is ROOT 6.40.04's, as it is (``roofit/etc``, LGPL-2.1-or-later).
ETC = Path(__file__).parents[2] / "etc"

#: The tutorials' directory, as a path in a macro starts with it.
TUTORIALS = re.compile(r"\$(?:ROOTSYS|\{ROOTSYS\}|\(ROOTSYS\))/tutorials(?=/|$)")


def tutorials() -> str:
    """``$ROOT_TUTORIAL_DIR``, else ``$ROOTSYS/tutorials``."""
    found = os.environ.get("ROOT_TUTORIAL_DIR")
    return found if found is not None else f"{os.environ.get('ROOTSYS', '.')}/tutorials"


def expanded(path: Any) -> str:
    """``path`` with its variables and a ``~`` filled in; one that is not set is left."""
    text = str(path)
    if "ROOTSYS" not in os.environ:
        text = TUTORIALS.sub(lambda _: tutorials(), text)
    return os.path.expandvars(os.path.expanduser(text))
