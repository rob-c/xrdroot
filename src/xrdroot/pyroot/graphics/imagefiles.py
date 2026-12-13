"""What a ``TASImage`` reads and writes: a file's kind by its ending, and its quality.

ROOT reads a picture by what is in the file and writes it by what it is called. A name ending
in a number after its ending (``frames.gif.2``) is that picture of several. One that cannot be
read leaves the ``TImage`` without a picture and says nothing, whatever is asked of it next
being what complains.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

from ...errors import UnsupportedFeatureError
from ..core.messages import message

__all__ = ["kind_of", "read_file", "write_file"]

#: What is written for each ending, and the rest ``TImage`` names that are not written here.
KINDS = {
    "png": "png", "jpg": "jpeg", "jpeg": "jpeg", "gif": "gif", "xpm": "xpm", "bmp": "bmp",
    "tif": "tiff", "tiff": "tiff",
}  # fmt: skip
OTHERS = frozenset({"xcf", "ppm", "pnm", "ico", "cur", "xbm", "fits", "tga", "xml"})
#: ``TImage::EImageFileTypes``, by the ending each stands for where it is written.
TYPES = {0: "xpm", 3: "png", 4: "jpeg", 8: "bmp", 11: "gif", 12: "tiff"}
#: The quality a JPEG is written at for each ``TAttImage::EImageQuality``.
QUALITY = {-1: 75, 0: 25, 1: 75, 2: 50, 3: 100}
#: The files read by another program in ROOT: Ghostscript's, which is not one of ours.
PAGES = frozenset({"ps", "eps", "pdf"})


def read_file(name: str) -> Any:
    """A file's pixels, or ``None`` for one that is not there or is no picture."""
    from ...canvas.picture import read

    path, frame = name, 0
    ending = re.search(r"\.(\d+)$", name)
    if ending is not None:
        path, frame = name[: ending.start()], int(ending[1])
    if Path(path).suffix.lstrip(".").lower() in PAGES:
        _page(name)
        return None
    if frame:
        raise UnsupportedFeatureError("Reading one picture of a file of several, as "
                                      f"{name!r} asks, is not supported; name the file alone "
                                      "for the first of them.")  # fmt: skip
    try:
        return read(path)
    except OSError:
        return None


def _page(name: str) -> None:
    """ROOT's word on a page where Ghostscript is not installed, and a refusal where it is:
    ROOT would have it draw the page."""
    if shutil.which("gs") is not None:
        raise UnsupportedFeatureError(f"Drawing the page {name!r} as a picture is not "
                                      "supported; have Ghostscript write it as a PNG.")  # fmt: skip
    message("Warning", "TASPluginGS::File2ASImage", "GhostScript is not available")


def kind_of(name: str, given: int) -> str | None:
    """What a picture written to ``name`` is: by its ending, or the type ``given`` where it has
    none. ``None`` is for a kind ROOT does not know, which it complains of."""
    head, dot, ending = name.rpartition(".")
    del head
    ending = ending.lower() if dot else TYPES.get(given, "")
    if ending in OTHERS:
        raise UnsupportedFeatureError(f"Writing a picture as {ending.upper()} is not supported; "
                                      "PNG, JPEG, GIF, XPM, BMP and TIFF are.")  # fmt: skip
    if ending in KINDS or ending.startswith("gif+"):
        return KINDS.get(ending, "gif+")
    if dot:
        message("Error", "TASImage::WriteImage", "cannot determine a valid file type")
    else:
        message("Error", "TASImage::WriteImage", "not a valid file type was specified")
    return None


def write_file(name: str, rgba: Any, kind: str, quality: int) -> None:
    """The pixels written to ``name``, or added to an animation where it ends in ``.gif+``."""
    from ...canvas.picture import write

    if kind != "gif+":
        write(name, rgba, kind, QUALITY[quality])
        return
    from PIL import Image

    from . import gifs

    wanted = gifs.asked(name)
    if wanted is not None and wanted.name:
        gifs.append(Image.fromarray(rgba), wanted)
