"""A session of ROOT's tree viewer: the draws it recorded, gone through and written as a macro.

``TTVRecord`` is one draw - what is on each axis, the cut and the option - and ``TTVSession`` the
list of them, with the one that is current. A record is put back in the viewer by ``PlugIn`` and
drawn by ``TTVSession::Show``, which is how a saved session is replayed.

``SaveSource`` writes the session as ROOT's does, but a macro that runs: ROOT 6.40 writes the
macro's name in quotation marks, leaves ``tv_record`` undeclared and the quotation marks of the
user's code bare, and cling refuses each of them.
"""

from __future__ import annotations

from typing import Any

from ..core.objects import TObject
from ..core.strings import TString
from .viewitems import EMPTY

__all__ = ["TTVRecord", "TTVSession", "quoted"]

#: A record's texts in the order ``SaveSource`` writes them.
TEXTS = ("fX", "fY", "fZ", "fCut", "fXAlias", "fYAlias", "fZAlias", "fCutAlias", "fOption")


def quoted(text: Any) -> str:
    """``text`` as C++ writes it."""
    plain = str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{plain}"'


def _said(flag: Any) -> str:
    return "true" if flag else "false"


class _Words:
    """A ``TString`` of a record's, which is one still when a macro has given it other text."""

    def __set_name__(self, owner: type, name: str) -> None:
        self._name = f"_{name}"

    def __get__(self, record: Any, owner: type | None = None) -> Any:
        return self if record is None else record.__dict__.setdefault(self._name, TString(""))

    def __set__(self, record: Any, text: Any) -> None:
        record.__dict__[self._name] = TString(str(text))


class TTVRecord(TObject):
    """``TTVRecord``: one draw, and what is run once it is drawn."""

    fName, fX, fY, fZ, fCut = _Words(), _Words(), _Words(), _Words(), _Words()
    fXAlias, fYAlias, fZAlias, fCutAlias = _Words(), _Words(), _Words(), _Words()
    fOption, fUserCode = _Words(), _Words()

    def __init__(self) -> None:
        super().__init__()
        self.fScanRedirected, self.fCutEnabled, self.fAutoexec = False, True, False

    def FormFrom(self, viewer: Any) -> None:
        """``FormFrom(viewer)``: the draw the viewer is set to now."""
        if not viewer:
            return
        for at, axis in enumerate(("fX", "fY", "fZ", "fCut")):
            item = viewer.ExpressionItem(at)
            setattr(self, axis, item.GetTrueName())
            setattr(self, f"{axis}Alias", item.GetAlias())
        self.fOption = viewer.GetGrOpt()
        self.SetRC(viewer.IsScanRedirected(), viewer.IsCutEnabled())

    def PlugIn(self, viewer: Any) -> None:
        """``PlugIn(viewer)``: the viewer set to this draw."""
        for at, axis in enumerate(("fX", "fY", "fZ", "fCut")):
            item = viewer.ExpressionItem(at)
            item.SetExpression(getattr(self, axis), getattr(self, f"{axis}Alias"))
        viewer.SetGrOpt(self.fOption)
        viewer.SetScanRedirect(self.fScanRedirected)
        viewer.SetCutMode(self.fCutEnabled)

    def GetName(self) -> str:
        return str(self.fName)

    def SetName(self, name: Any = "") -> None:
        self.fName = name

    def GetX(self) -> str:
        return str(self.fX)

    def GetY(self) -> str:
        return str(self.fY)

    def GetZ(self) -> str:
        return str(self.fZ)

    def SetX(self, expression: Any = "", alias: Any = EMPTY) -> None:
        self.fX, self.fXAlias = expression, alias

    def SetY(self, expression: Any = "", alias: Any = EMPTY) -> None:
        self.fY, self.fYAlias = expression, alias

    def SetZ(self, expression: Any = "", alias: Any = EMPTY) -> None:
        self.fZ, self.fZAlias = expression, alias

    def SetCut(self, expression: Any = "", alias: Any = EMPTY) -> None:
        self.fCut, self.fCutAlias = expression, alias

    def SetOption(self, option: Any = "") -> None:
        self.fOption = option

    def SetRC(self, redirected: bool = False, cut: bool = True) -> None:
        """``SetRC``: is a scan written to a file, and is the cut made?"""
        self.fScanRedirected, self.fCutEnabled = bool(redirected), bool(cut)

    def GetUserCode(self) -> str:
        return str(self.fUserCode)

    def HasUserCode(self) -> bool:
        return bool(str(self.fUserCode))

    def MustExecuteCode(self) -> bool:
        return bool(self.fAutoexec)

    def SetAutoexec(self, on: bool = True) -> None:
        self.fAutoexec = bool(on)

    def SetUserCode(self, code: Any, autoexec: bool = True) -> None:
        """``SetUserCode(code, autoexec)``: C++ to be run once it is drawn."""
        self.fUserCode, self.fAutoexec = code, bool(autoexec)

    def ExecuteUserCode(self) -> None:
        from ..core.troot import gROOT

        if self.HasUserCode():
            gROOT.ProcessLine(self.GetUserCode())

    def source(self, first: bool = False) -> str:
        """The lines that make it again; the first of them declares the variable."""
        lines = [
            "//--- tree viewer record",
            f"   {'TTVRecord *' if first else ''}tv_record = tv_session->AddRecord(true);",
            f"   tv_session->SetRecordName({quoted(self.fName)});",
            *(f"   tv_record->{one:<10}= {quoted(getattr(self, one))};" for one in TEXTS),
            f"   tv_record->fScanRedirected = {_said(self.fScanRedirected)};",
            f"   tv_record->fCutEnabled = {_said(self.fCutEnabled)};",
        ]
        if self.HasUserCode():
            lines.append(f"   tv_record->SetUserCode({quoted(self.fUserCode)});")
            lines += ["   tv_record->SetAutoexec();"] if self.fAutoexec else []
        return "\n".join(lines) + "\n"

    def SaveSource(self, out: Any) -> None:
        """``SaveSource(out)``: those lines in a stream, after another record's."""
        out << self.source()


class TTVSession(TObject):
    """``TTVSession``: the records of one viewer, and which of them it is at."""

    def __init__(self, viewer: Any) -> None:
        super().__init__()
        self._name = ""
        self._viewer, self._current = viewer, 0
        self._records: list[TTVRecord] = []

    def GetName(self) -> str:
        return self._name

    def SetName(self, name: Any) -> None:
        self._name = str(name)

    def GetEntries(self) -> int:
        return len(self._records)

    def AddRecord(self, fromFile: bool = False) -> TTVRecord:
        """``AddRecord()``: the draw the viewer is set to, named by its expressions; or, for a
        macro to fill in, an empty one."""
        made = TTVRecord()
        self._records.append(made)
        self._current = len(self._records) - 1
        if not fromFile:
            made.FormFrom(self._viewer)
            axes = (made.GetZ(), made.GetY(), made.GetX())
            self.SetRecordName(":".join(one for one in axes if one))
        return made

    def GetRecord(self, index: int) -> TTVRecord | None:
        """``GetRecord(i)``: that one, which is now current - the first or the last for a number
        before or past them, and the null pointer where there is none at all."""
        if not self._records:
            return None
        self._current = min(max(int(index), 0), len(self._records) - 1)
        self._viewer.SetCurrentRecord(self._current)
        return self._records[self._current]

    def GetCurrent(self) -> TTVRecord | None:
        return self.GetRecord(self._current)

    def First(self) -> TTVRecord | None:
        return self.GetRecord(0)

    def Last(self) -> TTVRecord | None:
        return self.GetRecord(len(self._records) - 1)

    def Next(self) -> TTVRecord | None:
        return self.GetRecord(self._current + 1)

    def Previous(self) -> TTVRecord | None:
        return self.GetRecord(self._current - 1)

    def _needed(self, record: TTVRecord | None, what: str) -> TTVRecord:
        if record is None:
            raise ValueError(f"the session has no record to {what}: AddRecord makes one")
        return record

    def SetRecordName(self, name: Any) -> None:
        """``SetRecordName``: the current one's."""
        self._needed(self.GetCurrent(), "name").SetName(name)

    def UpdateRecord(self, name: Any) -> None:
        """``UpdateRecord(name)``: the current one is now the draw the viewer is set to."""
        self._needed(self.GetCurrent(), "change").FormFrom(self._viewer)
        self.SetRecordName(name)

    def RemoveLastRecord(self) -> None:
        if self._records:
            self._records.pop()
            self._current = max(min(self._current, len(self._records) - 1), 0)
            self.GetCurrent()

    def Show(self, record: TTVRecord | None) -> None:
        """``Show(record)``: drawn, its code run if it is to be, and the histogram given the
        record's name for its title."""
        shown = self._needed(record, "show")
        shown.PlugIn(self._viewer)
        self._viewer.ExecuteDraw()
        if shown.HasUserCode() and shown.MustExecuteCode():
            shown.ExecuteUserCode()
        self._viewer.SetHistogramTitle(shown.GetName())

    def source(self) -> str:
        """The lines that make the session again, ending at its first record."""
        records = "".join(one.source(not at) for at, one in enumerate(self._records))
        return (
            "//--- session object\n"
            "   TTVSession* tv_session = new TTVSession(treeview);\n"
            "   treeview->SetSession(tv_session);\n"
            f"{records}"
            "//--- Connect first record\n"
            "   tv_session->First();\n"
        )

    def SaveSource(self, out: Any) -> None:
        self.Last()
        out << self.source()
