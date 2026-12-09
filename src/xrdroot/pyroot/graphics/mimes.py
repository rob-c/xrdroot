"""ROOT's ``root.mimes``: which picture an entry gets, and what a double click does.

``TGMimeTypes`` reads ``$ROOTSYS/etc/root.mimes``: a pattern - a class name or
a file name, with wildcards - an icon, and an action. An action beginning
``->`` is a method of the object (``->Draw()``, ``->Browse()``), one beginning
``!`` is a shell command, and anything else is a line for the interpreter with
``%s`` standing for the file's name. These are ROOT's own entries for the
classes and files a browser meets, with ROOT's patterns.
"""

from __future__ import annotations

import re
from fnmatch import translate
from typing import Any

__all__ = ["MIMES", "action", "class_icon", "file_icon", "icon_name"]

_IMAGE = 'TImage::Open("%s")->Draw("nxxx")'

#: ``(patterns, icon, action)``, first match wins, as in ``root.mimes``.
MIMES = (
    ("*.e?ps *.E?PS *.pdf", "image", _IMAGE),
    ("*.gif *.GIF *.jpeg *.jp[ge] *.JPEG *.JP[GE] *.png *.PNG *.tiff? *.TIFF? "
     "*.x[bp]m *.X[PB]M *.bmp *.BMP", "image", _IMAGE),
    ("*.te?xt *.TE?XT *.tex *.html", "doc", ""),
    ("*.c", "c_src", ""),
    ("*.h *.H *.hxx *.hpp", "h_src", ""),
    ("*.cxx *.cpp *.cc", "c_src", ""),
    ("*.C", "macro", ".x %s"),
    ("*.root", "rootdb", 'TFile *ftmp = new TFile("%s")'),
    ("TFile TNetFile TWebFile TMemFile", "rootdb", "->Browse()"),
    ("TH1[CSFDIK]", "h1", "->Draw()"),
    ("TH2[CSFDI]", "h2", "->Draw()"),
    ("TH3[CSFDI]", "h3", "->Browse()"),
    ("TF1", "f1", "->Draw()"),
    ("TF2", "f2", "->Draw()"),
    ("TProfile", "profile", "->Draw()"),
    ("TTree", "tree", "->Browse()"),
    # the shapes' own entries; a volume's icon is its shape's name, ``TGeoVolume::GetIconName``
    ("TGeoArb8 TGeoBBox TGeoPara TGeoTrd1 TGeoTrd2 TGeoTrap TGeoGtra TGeoXtru TGeoCompositeShape",
     "geobox", "->Browse()"),
    ("TGeoCone TGeoConeSeg TGeoCtub TGeoEltu TGeoHype TGeoParaboloid TGeoPcon TGeoPgon "
     "TGeoSphere TGeoTorus TGeoTube TGeoTubeSeg", "geotube", "->Browse()"),
    ("TNtuple TNtupleD", "ntuple", "->Browse()"),
    ("TChain", "chain", "->Browse()"),
    ("TBranchElement-folder", "branch_folder", "->Browse()"),
    ("TBranchElement-leaf", "leaf", "->Browse()"),
    ("TLeaf*", "leaf", "->Browse()"),
)


def _compiled() -> re.Pattern[str]:
    """Every entry's patterns as one expression, a group per entry, first entry first.

    A directory of a hundred thousand files asks for each file's picture, so a name
    is matched once against all of ``root.mimes``, not once per pattern.
    """
    groups = [f"(?P<m{at}>{'|'.join(translate(p) for p in patterns.split())})"
              for at, (patterns, _picture, _act) in enumerate(MIMES)]  # fmt: skip
    return re.compile("|".join(groups))


_MATCHER = _compiled()


def _find(name: str) -> tuple[str, str] | None:
    """The icon and action of the first entry whose pattern matches all of ``name``."""
    found = _MATCHER.match(name)
    if found is None or found.lastgroup is None:
        return None
    _patterns, picture, act = MIMES[int(found.lastgroup[1:])]
    return picture, act


def action(name: str) -> str | None:
    """``TGMimeTypes::GetAction``: what a double click on ``name`` does, if anything."""
    found = _find(str(name))
    return found[1] if found is not None and found[1] else None


def class_icon(name: str) -> str | None:
    """The icon of a class name, or ``None`` when ``root.mimes`` gives it none."""
    found = _find(str(name))
    return found[0] if found is not None else None


def file_icon(name: str, executable: bool = False) -> str:
    """A file's icon: its type's, else an application or a plain page, as ROOT chooses."""
    found = _find(str(name))
    if found is not None:
        return found[0]
    return "app" if executable else "doc"


def icon_name(obj: Any) -> str:
    """The name an entry's icon is looked up by: its class, or the key's class.

    A branch of objects is ``TBranchElement-folder`` or ``-leaf`` by whether it
    opens, as ``TBranchElement::GetIconName`` says; a key is its object's class.
    """
    getter = getattr(obj, "GetClassName", None)
    named = _class_name(obj)
    if named == "TKey" and callable(getter):
        return str(getter())
    if named == "TBranchElement":
        return "TBranchElement-folder" if obj.IsFolder() else "TBranchElement-leaf"
    own = getattr(obj, "GetIconName", None)
    return str(own()) if callable(own) and own() else named


def _class_name(obj: Any) -> str:
    named = getattr(obj, "ClassName", None)
    return str(named()) if callable(named) else type(obj).__name__
