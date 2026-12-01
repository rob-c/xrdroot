"""ROOT's window classes, recorded: a canvas window, a browser and the fit panel.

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

__all__ = ["TFitPanel", "TRootBrowser", "TRootCanvas"]


class _Recorded:
    """What the three windows share: the state a caller asks for, and the calls it made."""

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


class TRootBrowser(_Recorded):
    """``TRootBrowser``: ROOT's object browser, recorded."""

    TITLE = "Browser"

    def __init__(self, browser: Any = None, name: Any = "TBrowser", *arguments: Any,
                 title: Any = None) -> None:  # fmt: skip
        super().__init__(browser, *arguments, title=title or name)
        self._browser = browser

    def GetBrowser(self) -> Any:
        """``GetBrowser``: the ``TBrowser`` this window shows."""
        return self._browser

    def Open(self, *arguments: Any) -> None:
        """``Open``: the browser's own open, recorded."""
        self.calls.append("Open")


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
