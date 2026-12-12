"""The enumerations of the unfolding classes, whose names a macro declares variables by."""

from __future__ import annotations

from enum import IntEnum

from ...unfold.response import CURVATURE, DERIVATIVE, MIXED, NO_CONDITIONS, SIZE

__all__ = [
    "EConstraint", "EDensityMode", "EHistMap", "ERegMode", "EScanTauMode", "ESysErrMode",
]  # fmt: skip


class EConstraint(IntEnum):
    """``TUnfold::EConstraint``: whether the truth is held to the data's total."""

    kEConstraintNone = 0
    kEConstraintArea = 1


class ERegMode(IntEnum):
    """``TUnfold::ERegMode``: what the regularisation holds down."""

    kRegModeNone = NO_CONDITIONS
    kRegModeSize = SIZE
    kRegModeDerivative = DERIVATIVE
    kRegModeCurvature = CURVATURE
    kRegModeMixed = MIXED


class EHistMap(IntEnum):
    """``TUnfold::EHistMap``: which axis of the response histogram the truth is on."""

    kHistMapOutputHoriz = 0
    kHistMapOutputVert = 1


class ESysErrMode(IntEnum):
    """``TUnfoldSys::ESysErrMode``: what a systematic source's histogram holds."""

    kSysErrModeMatrix = 0
    kSysErrModeShift = 1
    kSysErrModeRelative = 2


class EDensityMode(IntEnum):
    """``TUnfoldDensity::EDensityMode``: what a bin is divided by to be regularised."""

    kDensityModeNone = 0
    kDensityModeBinWidth = 1
    kDensityModeUser = 2
    kDensityModeBinWidthAndUser = 3


class EScanTauMode(IntEnum):
    """``TUnfoldDensity::EScanTauMode``: the correlation a scan makes least."""

    kEScanTauRhoAvg = 0
    kEScanTauRhoMax = 1
    kEScanTauRhoAvgSys = 2
    kEScanTauRhoMaxSys = 3
    kEScanTauRhoSquareAvg = 4
    kEScanTauRhoSquareAvgSys = 5
