"""ROOT's plain C structs as records: the ``*_t`` types its own signatures name.

``gSystem->GetCpuInfo(&info)`` hands back a ``CpuInfo_t``, an event an ``Event_t``. ROOT
declares each as a struct of public fields, so a Python record of the same shape is one
attribute per field, defaulting to 0 and assignable by name.
"""

from __future__ import annotations

from typing import Any

__all__ = [
    "ColorStruct_t",
    "CpuInfo_t",
    "Event_t",
    "ExceptionContext_t",
    "GCValues_t",
    "MemInfo_t",
    "PictureAttributes_t",
    "Point_t",
    "Rectangle_t",
    "RedirectHandle_t",
    "Segment_t",
    "SetWindowAttributes_t",
    "SysInfo_t",
]


class Record:
    """A ROOT struct: a fixed set of fields, each set by name and defaulting to 0."""

    #: The field names ROOT declares, in its own order.
    FIELDS: tuple[str, ...] = ()
    #: The ROOT name, so ``ClassName`` answers as every other object here does.
    ClassName = "Record"

    def __init__(self, **values: Any) -> None:
        for field in self.FIELDS:
            setattr(self, field, values.get(field, 0))

    def __repr__(self) -> str:
        written = ", ".join(f"{field}={getattr(self, field)!r}" for field in self.FIELDS)
        return f"{type(self).__name__}({written})"


def _record(name: str, *fields: str) -> type[Record]:
    """The record class for one ROOT struct, its fields taken from ROOT's own declaration."""
    return type(name, (Record,), {"FIELDS": fields, "ClassName": name})


ColorStruct_t = _record("ColorStruct_t", "fRed", "fGreen", "fBlue", "fPixel", "fMask")
CpuInfo_t = _record("CpuInfo_t", "fLoad1m", "fLoad5m", "fLoad15m",
                    "fUser", "fSys", "fIdle", "fTotal")
Event_t = _record("Event_t", "fType", "fWindow", "fHandle", "fTime", "fX", "fY", "fXRoot",
                  "fYRoot", "fCode", "fState", "fWidth", "fHeight", "fCount", "fFormat",
                  "fSendEvent", "fUser")
ExceptionContext_t = _record("ExceptionContext_t", "fBuf")
GCValues_t = _record("GCValues_t", "fMask", "fFunction", "fPlaneMask", "fForeground",
                     "fBackground", "fLineWidth", "fLineStyle", "fCapStyle", "fJoinStyle",
                     "fFillStyle", "fFillRule", "fTile", "fStipple", "fFont", "fSubwindowMode",
                     "fGraphicsExposures", "fClipXOrigin", "fClipYOrigin", "fClipMask",
                     "fDashOffset", "fDashes", "fArcMode", "fTsXOrigin", "fTsYOrigin")
MemInfo_t = _record("MemInfo_t", "fMemTotal", "fMemUsed", "fMemFree", "fMemShared",
                    "fMemBuffer", "fMemCached", "fSwapTotal", "fSwapUsed", "fSwapFree",
                    "fMemAvailable", "fSReclaimable", "fSwapCached")
PictureAttributes_t = _record("PictureAttributes_t", "fMask", "fXHotspot", "fYHotspot",
                              "fWidth", "fHeight", "fDepth", "fCloseness", "fColormap",
                              "fNpixels", "fPixels")
Point_t = _record("Point_t", "fX", "fY")
Rectangle_t = _record("Rectangle_t", "fX", "fY", "fWidth", "fHeight")
RedirectHandle_t = _record("RedirectHandle_t", "fFile", "fReadOffSet", "fStdOutTty",
                           "fStdErrTty", "fStdOutDup", "fStdErrDup")
Segment_t = _record("Segment_t", "fX1", "fY1", "fX2", "fY2")
SetWindowAttributes_t = _record("SetWindowAttributes_t", "fMask", "fBackgroundPixmap",
                                "fBackgroundPixel", "fBorderPixmap", "fBorderPixel",
                                "fBitGravity", "fWinGravity", "fBackingStore",
                                "fBackingPlanes", "fBackingPixel", "fSaveUnder", "fEventMask",
                                "fDoNotPropagateMask", "fOverrideRedirect", "fColormap",
                                "fCursor", "fBorderWidth")
SysInfo_t = _record("SysInfo_t", "fOS", "fModel", "fCpuType", "fCpus", "fCpuSpeed",
                    "fBusSpeed", "fL2Cache", "fPhysRam")
