"""ROOT's window classes, recorded: a canvas window, the fit panel and the structure viewer.

Each of these is a GUI class whose whole job in a batch run is to exist, be asked its
state, and be closed again. ROOT's own implementations are Qt/Cocoa widgets; here they
record what a macro asked of them - ``Show``, ``Hide``, ``SetOptions``, ``PerformFit`` -
and answer questions about it, so a tutorial that opens a window and then fits through
it runs, and a test can assert what it did without a display. Drawing is not their
business: the picture a session sees comes from :mod:`xrdroot.canvas` and
:mod:`xrdroot.plot`, and :class:`xrdroot.gui.CanvasWindow` is the window that shows it.

This is the project's rule for a click-only widget: record it, do not refuse it.
"""

from __future__ import annotations

from typing import Any

from ...errors import UnsupportedFeatureError

__all__ = ["TFitPanel", "TRootCanvas", "TStructViewer"]


class _Recorded:
    """What the windows share: the state a caller asks for, and the calls it made."""

    #: The title ROOT gives the window when the caller does not.
    TITLE = "ROOT window"

    def __init__(self, *arguments: Any, title: Any = None) -> None:
        self.arguments = arguments
        self.title = str(title or self.TITLE)
        self.visible = False
        self.calls: list[str] = []

    def Show(self) -> None:
        """``Show``: mark the window mapped; a batch session draws nothing."""
        self.visible = True
        self.calls.append("Show")

    def Hide(self) -> None:
        """``Hide``: and unmapped again."""
        self.visible = False
        self.calls.append("Hide")

    def IsVisible(self) -> bool:
        """``IsVisible``: whether it was last shown."""
        return self.visible

    def Close(self) -> None:
        """``Close``: close it, which a recorded window does by marking itself hidden."""
        self.visible = False
        self.calls.append("Close")

    def SetWindowName(self, name: Any = "", *rest: Any) -> None:
        """``SetWindowName``: name the window."""
        self.title = str(name)
        self.calls.append("SetWindowName")

    def GetWindowName(self) -> str:
        """``GetWindowName``: the name it was given."""
        return self.title

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.title!r}{' visible' if self.visible else ''}>"


class TRootCanvas(_Recorded):
    """``TRootCanvas``: the window a ``TCanvas`` is shown in."""

    TITLE = "Canvas"

    def __init__(self, canvas: Any = None, *arguments: Any, title: Any = None) -> None:
        super().__init__(canvas, *arguments, title=title)
        self._canvas = canvas

    def GetCanvas(self) -> Any:
        """``GetCanvas``: the canvas this window shows."""
        return self._canvas

    def SaveCanvas(self, *arguments: Any) -> bool:
        """``SaveCanvas``: ask the canvas to save itself, as the menu item does."""
        self.calls.append("SaveCanvas")
        save = getattr(self._canvas, "SaveAs", None)
        if save is None or not arguments:
            return False
        save(*arguments)
        return True


class TFitPanel(_Recorded):
    """``TFitPanel``: the fit panel's window, recorded - it can even perform the fit."""

    TITLE = "Fit Panel"

    def __init__(self, *arguments: Any, title: Any = None) -> None:
        super().__init__(*arguments, title=title)
        self._options = ""
        self._model: Any = None
        self._function: Any = None
        self._result: Any = None

    def SetOptions(self, options: str) -> None:
        """``SetOptions``: the fit options the panel's widgets would set."""
        self._options = str(options)

    def GetOptions(self) -> str:
        """``GetOptions``: them."""
        return self._options

    def SetModel(self, model: Any = None, function: Any = None) -> None:
        """``SetModel``: what is being fitted."""
        self._model, self._function = model, function

    def SetFitFunction(self, function: Any) -> None:
        """``SetFitFunction``: the function it fits with."""
        self._function = function

    def GetFitFunction(self) -> Any:
        """``GetFitFunction``: it."""
        return self._function

    def PerformFit(self) -> Any:
        """``PerformFit``: the panel's Fit button, which fits the model with the function."""
        from ...fit.hfit import fit_object

        self.calls.append("PerformFit")
        if self._model is None or self._function is None:
            self._result = None
            return None
        self._result = fit_object(self._model, self._function, self._options or "Q")
        return self._result

    def GetFitResult(self) -> Any:
        """``GetFitResult``: what the last ``PerformFit`` found."""
        return self._result


class TStructViewer(_Recorded):
    """``TStructViewer``: the window that shows what an object points at as boxes in 3-D.

    The object, the colours by type and the links are kept as they were given. What the
    boxes are sized by is how many bytes compiled C++ gives each object in memory, which
    no object here has, so the two maps of those are refused rather than made up.
    """

    TITLE = "Struct Viewer"

    def __init__(self, pointer: Any = None, clname: Any = None) -> None:
        super().__init__(pointer, clname)
        self._pointer = pointer
        #: The colour of each type, ``+`` being every type none is given for.
        self._colours = {"+": 17}
        self._links = True

    def SetPointer(self, pointer: Any, clname: Any = None) -> None:
        """``SetPointer``: another object to show; a null one leaves the last."""
        del clname
        if pointer is not None:
            self._pointer = pointer

    def GetPointer(self) -> Any:
        """``GetPointer``: the object shown."""
        return self._pointer

    def SetColor(self, name: Any, colour: int) -> None:
        """``SetColor(name, colour)``: the boxes of the type ``name`` in that colour.

        A type that has one already is given the colour whose pixel - not whose index -
        the number is, which is what ROOT's does with it.
        """
        from .colors import TColor

        known = str(name) in self._colours
        self._colours[str(name)] = TColor.GetColor(int(colour)) if known else int(colour)

    def GetColor(self, name: Any) -> Any:
        """``GetColor(name)``: the type's colour, or a new one nothing is drawn in."""
        from ..core.troot import gROOT
        from .colors import TColor

        index = self._colours.get(str(name))
        return TColor() if index is None else gROOT.GetColor(index)

    def SetLinksVisibility(self, visible: bool) -> None:
        """``SetLinksVisibility``: whether lines join an object to what it points at."""
        self._links = bool(visible)

    def GetLinksVisibility(self) -> bool:
        return self._links

    def GetFrame(self) -> Any:
        """``GetFrame``: the main window, which is all there is of this."""
        return self

    def Draw(self, option: Any = "") -> None:
        """``Draw``: the window shown."""
        del option
        self.Show()

    def GetLevelMembersCount(self) -> Any:
        """Refused, with ``GetLevelSize``: what they count is compiled C++'s memory."""
        raise UnsupportedFeatureError(
            "TStructViewer measures each object by the bytes compiled C++ gives it and its "
            "members in memory, and xrdroot's objects are Python's and have no such layout, so "
            "the members and the size of a level cannot be told; ls() on the object shown "
            "lists what it holds"
        )

    GetLevelSize = GetLevelMembersCount
