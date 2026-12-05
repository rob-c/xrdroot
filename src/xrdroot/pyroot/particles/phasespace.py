"""``TGenPhaseSpace``: GENBOD, ROOT's n-body phase space, drawing from ``gRandom``.

It decays a four-momentum into ``n`` particles of given masses by the Raubold-Lynch
method, drawing from ``gRandom`` in the order ROOT draws - ``n - 2`` for the masses,
then two angles for every step of the recursion - so a seed gives the same events, and
the same weights, here as there.
"""

from __future__ import annotations

import math
from typing import Any

from ..core import randoms
from ..core.objects import TObject
from ..core.vectors import TLorentzVector

__all__ = ["TGenPhaseSpace"]

#: ``kMAXP``: the most particles one ``TGenPhaseSpace`` decays a four-momentum into.
MAX_PARTICLES = 18

def _pdk(a: float, b: float, c: float) -> float:
    """``TGenPhaseSpace::PDK``: the momentum of a two-body decay, over GENBOD's argument."""
    x = (a - b - c) * (a + b + c) * (a - b + c) * (a + b - c)
    return math.sqrt(x) / (2 * a)


def _rndm() -> float:
    """One draw from the generator ``gRandom`` stands for now, as ``gRandom->Rndm()``."""
    return float(randoms.current_generator().rndm())


#: ``ffq``: ``pi * (2 pi)**(n-2) / (n-2)!`` for every ``n`` a phase space decays into, which
#: is the Fermi energy dependence's normalisation.
FFQ = (
    0.0, 3.141592, 19.73921, 62.01255, 129.8788, 204.0131,
    256.3704, 268.4705, 240.9780, 189.2637, 132.1308, 83.0202,
    47.4210, 24.8295, 12.0006, 5.3858, 2.2560, 0.8859,
)  # fmt: skip


class TGenPhaseSpace(TObject):
    """``TGenPhaseSpace``: GENBOD's n-body decay, drawing from ``gRandom`` as ROOT draws."""

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.fNt = 0
        self.fMass = [0.0] * MAX_PARTICLES
        self.fBeta = [0.0, 0.0, 0.0]
        self.fTeCmTm = 0.0
        self.fWtMax = 0.0
        self.fDecPro = [TLorentzVector() for _ in range(MAX_PARTICLES)]

    def GetNt(self) -> int:
        return self.fNt

    def GetWtMax(self) -> float:
        return self.fWtMax

    def SetDecay(
        self, P: TLorentzVector, nt: int, mass: Any, option: str = ""
    ) -> bool:
        """``SetDecay(P, nt, mass, option)``: whether the decay is kinematically possible, and
        the weights and the boost that generate it - ``"Fermi"`` for the Fermi energy
        dependence of the cross section, anything else for a constant one."""
        self.fNt = int(nt)
        if self.fNt < 2 or self.fNt > MAX_PARTICLES:
            return False
        self.fTeCmTm = P.Mag()
        for n in range(self.fNt):
            self.fMass[n] = float(mass[n])
            self.fTeCmTm -= self.fMass[n]
        if self.fTeCmTm <= 0:
            return False
        if option.lower() == "fermi":
            self.fWtMax = (
                math.pow(self.fTeCmTm, self.fNt - 2) * FFQ[self.fNt - 1] / P.Mag()
            )
        else:
            self.fWtMax = 1.0 / self._constant_weight(P)
        self._save_betas(P)
        return True

    def _constant_weight(self, P: TLorentzVector) -> float:
        """The largest weight a constant cross section can give, which normalises the rest."""
        emmax = self.fTeCmTm + self.fMass[0]
        emmin = 0.0
        wtmax = 1.0
        for n in range(1, self.fNt):
            emmin += self.fMass[n - 1]
            emmax += self.fMass[n]
            wtmax *= _pdk(emmax, emmin, self.fMass[n])
        return wtmax

    def _save_betas(self, P: TLorentzVector) -> None:
        """The decaying particle's boost, which every decay product is given at the end."""
        beta = P.Beta()
        if beta:
            weight = beta / P.Rho()
            self.fBeta = [P(0) * weight, P(1) * weight, P(2) * weight]
        else:
            self.fBeta = [0.0, 0.0, 0.0]

    def GetDecay(self, n: int) -> TLorentzVector | None:
        """``GetDecay(n)``: the ``n``-th decay product, as generated; ``None`` past the last."""
        if n > self.fNt:
            return None
        return self.fDecPro[n]

    def Generate(self) -> float:
        """One event, returning its un-normalised weight as ROOT's does."""
        momentum, inv_mas, weight = self._drawn()
        first = math.sqrt(momentum[0] ** 2 + self.fMass[0] ** 2)
        self.fDecPro[0].SetPxPyPzE(0.0, momentum[0], 0.0, first)
        self._recursion(momentum, inv_mas)
        for n in range(self.fNt):
            self.fDecPro[n].Boost(*self.fBeta)
        return weight

    def _drawn(self) -> tuple[list[float], list[float], float]:
        """The ``n - 2`` masses ROOT draws and sorts, the invariant masses they make, and the
        event's un-normalised weight - the part of ``Generate`` that touches ``gRandom`` once
        per mass and never again."""
        rno = [0.0] * MAX_PARTICLES
        if self.fNt > 2:
            for n in range(1, self.fNt - 1):
                rno[n] = _rndm()
            rno[1 : self.fNt - 1] = sorted(rno[1 : self.fNt - 1])
        rno[self.fNt - 1] = 1.0
        inv_mas = [0.0] * MAX_PARTICLES
        total = 0.0
        for n in range(self.fNt):
            total += self.fMass[n]
            inv_mas[n] = rno[n] * self.fTeCmTm + total
        weight = self.fWtMax
        momentum = [0.0] * MAX_PARTICLES
        for n in range(self.fNt - 1):
            momentum[n] = _pdk(inv_mas[n + 1], inv_mas[n], self.fMass[n + 1])
            weight *= momentum[n]
        return momentum, inv_mas, weight

    def _recursion(self, momentum: list[float], inv_mas: list[float]) -> None:
        """Raubold-Lynch's recursion: each product's turn about two axes, then a boost of it
        and every product before it into the frame of the one it came from."""
        i = 1
        while True:
            self._step(i, momentum, inv_mas)
            if i == self.fNt - 1:
                return
            beta = momentum[i] / math.sqrt(momentum[i] ** 2 + inv_mas[i] ** 2)
            for j in range(i + 1):
                self.fDecPro[j].Boost(0.0, beta, 0.0)
            i += 1

    def _step(self, i: int, momentum: list[float], inv_mas: list[float]) -> None:
        """The ``i``-th product's momentum in the frame of the ones before it, and the turn of
        those and it about two axes that gives the event its angles."""
        self.fDecPro[i].SetPxPyPzE(
            0.0, -momentum[i - 1], 0.0, math.sqrt(momentum[i - 1] ** 2 + self.fMass[i] ** 2)
        )
        cos_z = 2 * _rndm() - 1
        sin_z = math.sqrt(1 - cos_z * cos_z)
        angle = 2 * math.pi * _rndm()
        cos_y, sin_y = math.cos(angle), math.sin(angle)
        for j in range(i + 1):
            vector = self.fDecPro[j]
            x, y = vector.Px(), vector.Py()
            vector.SetPx(cos_z * x - sin_z * y)
            vector.SetPy(sin_z * x + cos_z * y)
            x, z = vector.Px(), vector.Pz()
            vector.SetPx(cos_y * x - sin_y * z)
            vector.SetPz(sin_y * x + cos_y * z)
