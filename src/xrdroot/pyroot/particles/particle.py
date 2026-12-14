"""``TParticle``: one particle of an event, by ROOT's numbers for what it is.

Its four-momentum, its production vertex, the indices of its mothers and daughters, and
- through the table - the mass, width, charge and name the PDG gives its code. It
streams as ROOT's class does, its line attributes inherited from ``TAttLine`` and
``fParticlePDG``, a pointer into the table, not written at all:
:data:`xrdroot.winfo.INFOS` carries the description ROOT writes for the class, so a
``TClonesArray`` of them is written and read by that description like any class of
ROOT's.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ...winfo import INFOS
from ..core.cformat import printf
from ..core.messages import Warning
from ..core.objects import TObject
from ..core.records import MEMBERS, tobject_members
from ..core.vectors import TLorentzVector, TVector3
from ..core.wrapping import register_members
from .database import TDatabasePDG, TParticlePDG

__all__ = ["TParticle"]

class TParticle(TObject):
    """One particle of an event: what it is, where it was made, and what it came from."""

    CLASS_TITLE = "TParticle vertex particle information"

    def __init__(self, *args: Any) -> None:
        super().__init__()
        self.fPdgCode = 0
        self.fStatusCode = 0
        self.fMother = [0, 0]
        self.fDaughter = [0, 0]
        self.fWeight = 0.0
        self.fCalcMass = 0.0
        self.fPx = self.fPy = self.fPz = self.fE = 0.0
        self.fVx = self.fVy = self.fVz = self.fVt = 0.0
        self.fPolarTheta = 0.0
        self.fPolarPhi = 0.0
        #: The line attributes ``TAttLine`` gives it, which its streamer writes.
        self.fLineColor = 1
        self.fLineStyle = 1
        self.fLineWidth = 1
        #: The table's record of this particle, looked up when it is first asked for.
        self.fParticlePDG: TParticlePDG | None = None
        if args:
            self._built(args)

    def _built(self, args: tuple[Any, ...]) -> None:
        """One of ROOT's two constructors, or the copy of another particle they also have."""
        if len(args) == 1 and isinstance(args[0], TParticle):
            self._copied(args[0])
            return
        pdg, status, mother1, mother2, daughter1, daughter2 = (int(word) for word in args[:6])
        self.fStatusCode = status
        self.fMother = [mother1, mother2]
        self.fDaughter = [daughter1, daughter2]
        self.fWeight = 1.0
        self.SetPolarisation(0.0, 0.0, 0.0)
        momentum, vertex = args[6:10], args[10:14]
        if len(args) == 8:  # two TLorentzVectors: the momentum and the vertex
            momentum, vertex = (args[6].Px(), args[6].Py(), args[6].Pz(), args[6].E()), (
                args[7].X(), args[7].Y(), args[7].Z(), args[7].T())  # fmt: skip
        self.fPx, self.fPy, self.fPz, self.fE = (float(word) for word in momentum)
        self.fVx, self.fVy, self.fVz, self.fVt = (float(word) for word in vertex)
        self.SetPdgCode(pdg)

    def _copied(self, other: TParticle) -> None:
        self.__dict__.update(dict(other.__dict__.items()))
        self.fMother = list(other.fMother)
        self.fDaughter = list(other.fDaughter)

    # -- what it is -----------------------------------------------------------

    def GetStatusCode(self) -> int:
        return self.fStatusCode

    def SetStatusCode(self, status: int) -> None:
        self.fStatusCode = int(status)

    def GetPdgCode(self) -> int:
        return self.fPdgCode

    def SetPdgCode(self, pdg: int) -> None:
        """``SetPdgCode``: the code, its table record, and the mass that record gives."""
        self.fPdgCode = int(pdg)
        self.fParticlePDG = TDatabasePDG.Instance().GetParticle(self.fPdgCode)
        if self.fParticlePDG is not None:
            self.fCalcMass = self.fParticlePDG.Mass()
            return
        if TParticle._unknown < 10:
            Warning(
                "TParticle::SetPdgCode", "PDG code %d unknown from TDatabasePDG", self.fPdgCode
            )
            TParticle._unknown += 1
        square = self.fE * self.fE - self.fPx * self.fPx - self.fPy * self.fPy - self.fPz * self.fPz
        self.fCalcMass = math.sqrt(square) if square >= 0 else -math.sqrt(-square)

    #: How many unknown codes have warned: ROOT stops after ten of them.
    _unknown = 0

    def GetPDG(self, mode: int = 0) -> TParticlePDG | None:
        """``GetPDG``: the table's record, looked up again unless ``mode`` keeps the last one."""
        if not mode or self.fParticlePDG is None:
            self.fParticlePDG = TDatabasePDG.Instance().GetParticle(self.fPdgCode)
        return self.fParticlePDG

    def GetMass(self) -> float:
        """``GetMass``: the table's mass for the code."""
        record = self.GetPDG()
        return 0.0 if record is None else record.Mass()

    def GetCalcMass(self) -> float:
        return self.fCalcMass

    def GetWeight(self) -> float:
        return self.fWeight

    def SetWeight(self, weight: float = 1.0) -> None:
        self.fWeight = float(weight)

    def Beauty(self) -> int:
        record = self.GetPDG()
        return 0 if record is None else record.Beauty()

    def Charm(self) -> int:
        record = self.GetPDG()
        return 0 if record is None else record.Charm()

    def Strangeness(self) -> int:
        record = self.GetPDG()
        return 0 if record is None else record.Strangeness()

    def GetName(self) -> str:
        record = TDatabasePDG.Instance().GetParticle(self.fPdgCode)
        return "XXX" if record is None else record.GetName()

    def GetTitle(self) -> str:
        record = TDatabasePDG.Instance().GetParticle(self.fPdgCode)
        return "XXX" if record is None else record.GetTitle()

    # -- its mothers and daughters --------------------------------------------

    def GetFirstMother(self) -> int:
        return self.fMother[0]

    def GetMother(self, i: int) -> int:
        return self.fMother[i]

    def GetSecondMother(self) -> int:
        return self.fMother[1]

    def GetLastMother(self) -> int:
        """The second mother's index, under the name its setter ``SetLastMother`` pairs with.

        ROOT reads that slot back with ``GetSecondMother`` and has no ``GetLastMother`` at all,
        where the daughters have both, so this is the getter its own setter's name asks for.
        """
        return self.fMother[1]

    def IsPrimary(self) -> bool:
        return self.fMother[0] <= -1

    def GetFirstDaughter(self) -> int:
        return self.fDaughter[0]

    def GetDaughter(self, i: int) -> int:
        return self.fDaughter[i]

    def GetLastDaughter(self) -> int:
        return self.fDaughter[1]

    def GetNDaughters(self) -> int:
        return self.fDaughter[1] - self.fDaughter[0] + 1 if self.fDaughter[1] > 0 else 0

    def SetFirstMother(self, code: int) -> None:
        self.fMother[0] = int(code)

    def SetMother(self, i: int, code: int) -> None:
        self.fMother[i] = int(code)

    def SetLastMother(self, code: int) -> None:
        self.fMother[1] = int(code)

    def SetFirstDaughter(self, code: int) -> None:
        self.fDaughter[0] = int(code)

    def SetDaughter(self, i: int, code: int) -> None:
        self.fDaughter[i] = int(code)

    def SetLastDaughter(self, code: int) -> None:
        self.fDaughter[1] = int(code)

    def SetCalcMass(self, mass: float) -> None:
        self.fCalcMass = float(mass)

    # -- its kinematics -------------------------------------------------------

    def Vx(self) -> float:
        return self.fVx

    def Vy(self) -> float:
        return self.fVy

    def Vz(self) -> float:
        return self.fVz

    def T(self) -> float:
        return self.fVt

    def R(self) -> float:
        return math.sqrt(self.fVx * self.fVx + self.fVy * self.fVy)

    def Rho(self) -> float:
        return math.sqrt(self.fVx * self.fVx + self.fVy * self.fVy + self.fVz * self.fVz)

    def Px(self) -> float:
        return self.fPx

    def Py(self) -> float:
        return self.fPy

    def Pz(self) -> float:
        return self.fPz

    def Energy(self) -> float:
        return self.fE

    def Ek(self) -> float:
        return self.fE - self.fCalcMass

    def P(self) -> float:
        return math.sqrt(self.fPx * self.fPx + self.fPy * self.fPy + self.fPz * self.fPz)

    def Pt(self) -> float:
        return math.sqrt(self.fPx * self.fPx + self.fPy * self.fPy)

    def Eta(self) -> float:
        """``Eta``: ``1e30`` along the beam, where the logarithm has no answer."""
        momentum = self.P()
        if momentum != abs(self.fPz):
            return 0.5 * math.log((momentum + self.fPz) / (momentum - self.fPz))
        return 1.0e30

    def Y(self) -> float:
        if self.fE != abs(self.fPz):
            return 0.5 * math.log((self.fE + self.fPz) / (self.fE - self.fPz))
        return 1.0e30

    def Phi(self) -> float:
        """``Phi``: the azimuth, as ``TLorentzVector::Phi`` gives it, so a particle and the
        four-momentum it was made from agree.

        ROOT's own ``TParticle::Phi()`` is ``pi + ATan2(-py, -px)``, which is this angle with
        a full turn added when it is negative - what :meth:`PhiZ` answers here. Analysis code
        pairs a ``TParticle`` with a ``TLorentzVector`` and expects one number of the two.
        """
        return math.atan2(self.fPy, self.fPx)

    def Theta(self, other: TParticle | None = None) -> float:
        """``Theta()``: its angle to the beam; ``Theta(other)``: its angle to ``other``."""
        if other is not None:
            return _angle_between(self, other)
        if self.fPz == 0:
            return math.pi / 2
        return _acos(self.fPz / self.P())

    def PhiX(self) -> float:
        return math.pi + math.atan2(-self.fPz, -self.fPy)

    def PhiY(self) -> float:
        return math.pi + math.atan2(-self.fPx, -self.fPz)

    def PhiZ(self) -> float:
        """``PhiZ``: ``pi + atan2(-py, -px)``, ROOT's azimuth in ``[0, 2 pi)``."""
        return math.pi + math.atan2(-self.fPy, -self.fPx)

    def ThetaX(self) -> float:
        return math.pi / 2 if self.fPx == 0 else _acos(self.fPx / self.P())

    def ThetaY(self) -> float:
        return math.pi / 2 if self.fPy == 0 else _acos(self.fPy / self.P())

    def ThetaZ(self) -> float:
        return math.pi / 2 if self.fPz == 0 else _acos(self.fPz / self.P())

    def Momentum(self, vector: TLorentzVector) -> None:
        """``Momentum(v)``: fill ``v`` with this particle's four-momentum, as ROOT fills it."""
        vector.SetPxPyPzE(self.fPx, self.fPy, self.fPz, self.fE)

    def SetMomentum(self, *args: Any) -> None:
        """``SetMomentum(px, py, pz, e)``, or ``SetMomentum(TLorentzVector)``."""
        if len(args) == 1:
            args = (args[0].Px(), args[0].Py(), args[0].Pz(), args[0].E())
        self.fPx, self.fPy, self.fPz, self.fE = (float(word) for word in args)

    def ProductionVertex(self, vector: TLorentzVector) -> None:
        """``ProductionVertex(v)``: fill ``v`` with where the particle was made."""
        vector.SetXYZT(self.fVx, self.fVy, self.fVz, self.fVt)

    def SetProductionVertex(self, *args: Any) -> None:
        """``SetProductionVertex(vx, vy, vz, t)``, or ``SetProductionVertex(TLorentzVector)``."""
        if len(args) == 1:
            args = (args[0].X(), args[0].Y(), args[0].Z(), args[0].T())
        self.fVx, self.fVy, self.fVz, self.fVt = (float(word) for word in args)

    # -- its polarisation -----------------------------------------------------

    def GetPolarTheta(self) -> float:
        return self.fPolarTheta

    def GetPolarPhi(self) -> float:
        return self.fPolarPhi

    def SetPolarTheta(self, theta: float) -> None:
        self.fPolarTheta = float(theta)

    def SetPolarPhi(self, phi: float) -> None:
        self.fPolarPhi = float(phi)

    def SetPolarisation(self, *args: Any) -> None:
        """``SetPolarisation(x, y, z)``, or ``SetPolarisation(TVector3)``: the direction of the
        spin. No direction at all - ``(0, 0, 0)`` - is ROOT's ``-99``, which says there is
        none, and a vector rather than the angles is read the way ROOT reads one."""
        if len(args) == 1:
            args = (args[0].X(), args[0].Y(), args[0].Z())
        polx, poly, polz = (float(word) for word in args)
        if polx or poly or polz:
            self.fPolarTheta = math.acos(polz / math.sqrt(polx * polx + poly * poly + polz * polz))
            self.fPolarPhi = math.pi + math.atan2(-poly, -polx)
        else:
            self.fPolarTheta = -99.0
            self.fPolarPhi = -99.0

    def GetPolarisation(self, vector: TVector3) -> None:
        """``GetPolarisation(v)``: fill ``v`` with the polarisation, nought when there is none."""
        if self.fPolarTheta == -99 and self.fPolarPhi == -99:
            vector.SetXYZ(0.0, 0.0, 0.0)
            return
        vector.SetXYZ(
            math.cos(self.fPolarPhi) * math.sin(self.fPolarTheta),
            math.sin(self.fPolarPhi) * math.sin(self.fPolarTheta),
            math.cos(self.fPolarTheta),
        )

    # -- what it prints, and what it streams ----------------------------------

    def Print(self, option: str = "") -> None:
        printf("TParticle: %-13s  p: %8f %8f %8f Vertex: %8e %8e %8e %5d %5d\n",
               self.GetName(), self.fPx, self.fPy, self.fPz, self.fVx, self.fVy, self.fVz,
               self.fMother[0], self.fMother[1])  # fmt: skip

    @property
    def members(self) -> dict[str, Any]:
        """The members ROOT's streamer writes, under the names ROOT gives them."""
        return {
            "fLineColor": self.fLineColor,
            "fLineStyle": self.fLineStyle,
            "fLineWidth": self.fLineWidth,
            "fPdgCode": self.fPdgCode,
            "fStatusCode": self.fStatusCode,
            "fMother": list(self.fMother),
            "fDaughter": list(self.fDaughter),
            "fWeight": self.fWeight,
            "fCalcMass": self.fCalcMass,
            "fPx": self.fPx,
            "fPy": self.fPy,
            "fPz": self.fPz,
            "fE": self.fE,
            "fVx": self.fVx,
            "fVy": self.fVy,
            "fVz": self.fVz,
            "fVt": self.fVt,
            "fPolarTheta": self.fPolarTheta,
            "fPolarPhi": self.fPolarPhi,
        }


def _acos(value: float) -> float:
    """``TMath::ACos``: the angle, its argument held inside ``[-1, 1]`` as ROOT holds it."""
    return math.acos(min(1.0, max(-1.0, value)))


def _angle_between(one: TParticle, other: TParticle) -> float:
    """The angle between two particles' momenta, as ``TParticle::Theta(p)`` gives it."""
    product = one.P() * other.P()
    cosine = 1.0 if product == 0 else (
        one.Px() * other.Px() + one.Py() * other.Py() + one.Pz() * other.Pz()
    ) / product  # fmt: skip
    return _acos(cosine)


def _flattened(members: dict[str, Any]) -> dict[str, Any]:
    """A record's members with its bases' beside its own, as ROOT names them."""
    flat: dict[str, Any] = {}
    for name, value in members.items():
        if isinstance(value, dict):
            flat.update(_flattened(value))
        else:
            flat[name] = value
    return flat


def _from_members(members: Any) -> TParticle:
    """A ``TParticle`` from the members one entry of a branch held, as ROOT reads one back.

    A split ``TClonesArray`` of them hands over a column of each member - ``fMother`` a row of
    its two, or ``fMother[0]`` and ``fMother[1]`` apart - and a whole object hands over its
    members and its bases' under the names its description gives them, so both shapes are
    filled in here.
    """
    particle = TParticle()
    for name, value in _flattened(members).items():
        leaf, _, rest = name.partition("[")
        if leaf == "fUniqueID":
            particle.SetUniqueID(int(value))
            continue
        if leaf == "fBits":
            particle._store_bits(int(value))
            continue
        if leaf in ARRAYS:
            setattr(particle, leaf, _array_of(getattr(particle, leaf), value, rest))
            continue
        setattr(particle, leaf, value)
    return particle


#: The members ``TParticle`` keeps as fixed-size arrays of two numbers, which a record may
#: give whole or one element at a time.
ARRAYS = ("fMother", "fDaughter")


def _array_of(current: list[int], value: Any, rest: str) -> list[int]:
    """One of the two-element arrays, from a row of them - ``fMother[2]`` - or from the one
    element a column of its own gave, ``fMother[0]``."""
    if isinstance(value, (int, float)):
        held = list(current)
        held[int(rest.rstrip("]"))] = int(value)
        return held
    return [int(word) for word in np.asarray(value).reshape(-1)]


register_members("TParticle", _from_members)


def _members(obj: TParticle, writer: Any) -> dict[str, Any]:
    """A ``TParticle``'s members, which it keeps under ROOT's own names for them."""
    _checksum, _version, elements = INFOS["TParticle"]
    line = {name: getattr(obj, name) for name in ("fLineColor", "fLineStyle", "fLineWidth")}
    own = {element[1]: getattr(obj, element[1]) for element in elements
           if element[0] != "TStreamerBase"}  # fmt: skip
    return {"TObject": tobject_members(obj, writer), "TAttLine": line, "TAtt3D": {}, **own}


MEMBERS["TParticle"] = _members
