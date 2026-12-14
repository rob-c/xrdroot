"""The TrueType fonts ROOT ships, found among the ones this machine has installed.

ROOT's install has a ``fonts`` directory, and a macro names a file in it by
``TROOT::GetDataDir() + "/fonts/trebuc.ttf"``. xrdroot ships no fonts, so there is no such
file unless ``ROOTSYS`` names a ROOT; but most of the faces are Microsoft's web fonts, which
a Mac and a Windows machine have and a Linux one can install, under names of their own. So a
file of ROOT's that is not there is looked for as the face it holds, and only in exactly its
style: another face in its place would be a picture of something the macro did not ask for,
and ROOT's own error for a file it cannot read is the better answer.
"""

from __future__ import annotations

from pathlib import Path

from ...core.troot import TROOT

__all__ = ["SHIPPED", "installed"]

#: The families ROOT ships in four styles, by the start of their files' names, and how the
#: names of the italic, the bold and the bold italic end - which Microsoft never settled on.
_FOUR = {
    "arial": ("Arial", "i", "bd", "bi"), "cour": ("Courier New", "i", "bd", "bi"),
    "georgia": ("Georgia", "i", "b", "z"), "times": ("Times New Roman", "i", "bd", "bi"),
    "trebuc": ("Trebuchet MS", "it", "bd", "bi"), "verdana": ("Verdana", "i", "b", "z"),
}  # fmt: skip
#: The four styles in the order of :data:`_FOUR`, the upright first: whether italic, and bold.
_STYLES = ((False, False), (True, False), (False, True), (True, True))
#: Each of ROOT's font files: the family in it, and whether that is italic and bold.
SHIPPED: dict[str, tuple[str, bool, bool]] = {
    **{
        f"{start}{ending}.ttf": (family, italic, bold)
        for start, (family, *endings) in _FOUR.items()
        for ending, (italic, bold) in zip(("", *endings), _STYLES, strict=True)
    },
    "ariblk.ttf": ("Arial Black", False, False),
    "comic.ttf": ("Comic Sans MS", False, False),
    "comicbd.ttf": ("Comic Sans MS", False, True),
    "impact.ttf": ("Impact", False, False),
    "webdings.ttf": ("Webdings", False, False),
    "wingding.ttf": ("Wingdings", False, False),
}


def installed(path: Path) -> Path:
    """``path``, or the installed file of the same face where it is ROOT's and is not there.

    Only a file of ROOT's own ``fonts`` directory is looked for: a macro's own file that is
    missing is missing, whatever it is called.
    """
    wanted = SHIPPED.get(path.name)
    if wanted is None or path.exists() or path.parent != Path(str(TROOT.GetDataDir())) / "fonts":
        return path
    from matplotlib import font_manager

    found = sorted(
        entry.fname
        for entry in font_manager.fontManager.ttflist
        if (entry.name, entry.style != "normal", entry.weight in ("bold", 700)) == wanted
        and entry.fname.lower().endswith(".ttf")
    )
    return Path(found[0]) if found else path
