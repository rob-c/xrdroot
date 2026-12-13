"""``TGLLightSet``: which of the GL viewer's lamps are lit, and how bright.

ROOT's viewer has five lamps - in front, above, below, left and right - and a macro turns them
off one at a time. The set keeps what it is told, as ROOT's does. The viewer's page lights a
scene its own way, so a lamp turned off here does not darken the picture.
"""

from __future__ import annotations

from ..core.messages import Error
from ..core.objects import TObject

__all__ = ["TGLLightSet"]


class TGLLightSet(TObject):
    """``TGLLightSet``: the five lamps, all lit to begin with, and the specular light."""

    kLightFront, kLightTop, kLightBottom, kLightLeft, kLightRight = 1, 2, 4, 8, 16
    kLightMask, kLightSpecular = 0x1F, 0x100
    ELight = int

    def __init__(self) -> None:
        super().__init__()
        self._state, self._specular = self.kLightMask, True
        self._front, self._side, self._shine = 0.4, 0.7, 0.8

    def ToggleLight(self, light: int) -> None:
        """``ToggleLight``: the lamp lit if it was out, and out if it was lit."""
        if light == self.kLightSpecular:
            self._specular = not self._specular
        elif light >= self.kLightMask:
            Error("TGLLightSet::TGLLightSet::ToggleLight", "invalid light type")
        else:
            self._state ^= light

    def SetLight(self, light: int, on: bool) -> None:
        """``SetLight``: a lamp lit or put out. The specular light's bit is set among the lamps'
        as well, as ROOT's falls through to it."""
        if light == self.kLightSpecular:
            self._specular = bool(on)
        elif light >= self.kLightMask:
            Error("TGLLightSet::TGLViewer::ToggleLight", "invalid light type")  # as ROOT says it
            return
        self._state = self._state | light if on else self._state & ~light

    def GetLightState(self) -> int:
        return self._state

    def GetUseSpecular(self) -> bool:
        return self._specular

    def SetUseSpecular(self, use: bool) -> None:
        self._specular = bool(use)

    def GetFrontPower(self) -> float:
        return self._front

    def SetFrontPower(self, power: float) -> None:
        self._front = float(power)

    def GetSidePower(self) -> float:
        return self._side

    def SetSidePower(self, power: float) -> None:
        self._side = float(power)

    def GetSpecularPower(self) -> float:
        return self._shine

    def SetSpecularPower(self, power: float) -> None:
        self._shine = float(power)
