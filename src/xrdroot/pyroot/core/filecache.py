"""``TFile``'s directory of remote files kept here, which ``"CACHEREAD"`` reads through.

``TFile::SetCacheFileDir`` names the directory. A file opened by its URL with ``"CACHEREAD"``
is then copied below it, at the path the URL gives, and the copy is what is read - that time
and, unless the cache is asked to look at the server, every time after.
"""

from __future__ import annotations

import os
from contextlib import suppress
from pathlib import Path
from typing import Any

from ...remote import fetch, is_remote
from .messages import message
from .urls import TUrl

__all__ = ["CACHE", "cached", "set_directory", "wants_cache"]

#: ``fgCacheFileDir``, with its last slash; whether a copy is trusted without asking the
#: server; and whether every file read is read through the cache.
CACHE: dict[str, Any] = {"directory": "", "disconnected": True, "force": False}

#: How much of a copy is compared with the server's file, where the cache may ask.
HEADER = 256

#: Whom ROOT's messages name.
OPENER = "TFile::OpenFromCache"


def set_directory(directory: Any, disconnected: bool = True, force: bool = False) -> bool:
    """``TFile::SetCacheFileDir``: the directory, made if there is none; ``false`` if it
    cannot be, with no cache then."""
    name = str(directory)
    path = name if name.endswith("/") else f"{name}/"
    try:
        os.makedirs(path, 0o700, exist_ok=True)
    except OSError:
        message("Error", "TFile::SetCacheFileDir",
                "no sufficient permissions on cache directory %s or cannot create it",
                name)  # fmt: skip
        CACHE["directory"] = ""
        return False
    CACHE.update(directory=path, disconnected=bool(disconnected), force=bool(force))
    return True


def wants_cache(option: Any) -> bool:
    """Whether a file opened with ``option`` is read through the cache."""
    said = str(option).upper()
    return said == "CACHEREAD" or (bool(CACHE["force"]) and said in ("", "READ"))


def cached(name: str) -> str | None:
    """The copy of a remote file, made now if there is none; ``name`` itself where nothing is
    cached, as ROOT says why; ``None`` where the file cannot be had."""
    if not CACHE["directory"]:
        message("Warning", OPENER, "you want to read through a cache, but you have no valid "
                "cache directory set - reading remotely")  # fmt: skip
        message("Info", OPENER, "set cache directory using TFile::SetCacheFileDir()")
        return name
    if not is_remote(name):
        if not CACHE["force"]:
            message("Warning", OPENER, "you want to read through a cache, but you are reading "
                    "local files - CACHEREAD disabled")  # fmt: skip
        return name
    return _copy(name)


def _copy(name: str) -> str | None:
    """The path below the cache's directory that holds the file, fetched if it has to be."""
    path = f"{CACHE['directory']}{TUrl(name).GetFile()}"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if _stale(name, path):
            made = Path(f"{path}{os.getpid()}.tmp")
            made.write_bytes(fetch(name))
            made.replace(path)
    except OSError:
        message("Warning", OPENER, "you want to read through a cache, but I cannot make a cache "
                "copy of %s - CACHEREAD disabled", os.path.dirname(path))  # fmt: skip
        return None
    message("Info", OPENER, "using local cache copy of %s [%s]", name, path)
    with suppress(FileExistsError):  # how ROOT marks a file that is a copy
        os.symlink(os.path.basename(path), f"{path}.ROOT.cachefile")
    return path


def _stale(name: str, path: str) -> bool:
    """Whether the file has to be fetched: there is no copy, or the server's begins otherwise."""
    if not os.path.exists(path):
        return True
    if CACHE["disconnected"]:
        return False
    with open(path, "rb") as held:
        if held.read(HEADER) == fetch(name)[:HEADER]:
            return False
    message("Warning", OPENER, "the header of the cache file differs from the remote file - "
            "forcing an update")  # fmt: skip
    return True
