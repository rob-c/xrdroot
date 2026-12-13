"""Vectors set and turned by an angle have the sine ROOT's compiled code has.

The numbers are ROOT 6.40.04's on an arm64 Mac, where the compiler takes a sine and a cosine
of one angle in one call whose sine is not always ``sin``'s: 450 of 100,000 angles differ."""

from __future__ import annotations

import ctypes
import math

import pytest

import xrdroot.pyroot as ROOT
from xrdroot import cint
from xrdroot.cppstd.contraction import CONTRACTS
from xrdroot.cppstd.sincos import sincos

#: Whether this machine's compiled code is what the numbers were printed by.
ROOTS = CONTRACTS and hasattr(ctypes.CDLL(None), "__sincos_stret")

CHAIN = r"""
double boosted(TRandom &rnd) {
   TLorentzVector sum;
   sum.SetPtEtaPhiM(rnd.Exp(15.), rnd.Uniform(-3, 3), rnd.Uniform(-M_PI, M_PI), 4.);
   TVector3 boost = sum.BoostVector();
   double phi = rnd.Uniform(-M_PI, M_PI);
   double pt = 2., pz = .3, e = 2.2;
   double px = pt*cos(phi);
   double py = pt*sin(phi);
   TLorentzVector p[2];
   p[0].SetXYZT(px, py, pz, e);
   p[1].SetXYZT(-px, -py, -pz, e);
   for (int i = 0; i < 2; i++) p[i].Boost(boost);
   sum = p[0] + p[1];
   return sum.M() + p[0].Phi() + p[1].Eta();
}
void chain() {
   TRandom3 rnd(4711);
   double h = 0, k = 0;
   for (int i = 0; i < 4000; i++) h = 0.5*h + boosted(rnd);
   TVector3 b(1, 2, 3);
   for (int i = 0; i < 4000; i++) {
      double x = 0.01 + i*7e-4;
      b.SetTheta(x); b.SetPhi(x); b.RotateX(x); b.RotateZ(.2);
      k = .5*k + b.X() + b.Y()*b.Z();
   }
   printf("%.17g %.17g\n", h, k);
}
"""


def test_a_decay_chain_of_boosted_vectors_is_roots_to_the_last_digit(tmp_path, capfd):
    macro = tmp_path / "chain.C"
    macro.write_text(CHAIN)
    cint.run(macro)
    found = capfd.readouterr().out.split()
    wanted = ["9.7351927674517125", "1.1262316284836495"]
    if ROOTS:
        assert found == wanted
    # elsewhere the sines are sin's own and nothing is fused: the last digits of 4000 sums
    assert [float(x) for x in found] == pytest.approx([float(x) for x in wanted], rel=1e-9)


def test_compiled_methods_join_sine_and_cosine_and_inline_ones_do_not():
    """``TVector3`` and ``TVector2`` are compiled whole; ``TLorentzVector::SetPtEtaPhiM`` is
    inline, and cling leaves its ``TMath::Sin`` a call of its own."""
    angles = [0.001 * i for i in range(1, 800)]
    three, two, four = ROOT.TVector3(), ROOT.TVector2(), ROOT.TLorentzVector()
    for angle in angles:
        sine = sincos(angle)[0]
        three.SetPtEtaPhi(1.0, 0.0, angle)
        assert (three.X(), three.Y()) == (math.cos(angle), sine)
        three.SetPtThetaPhi(1.0, 1.0, angle)
        assert three.Y() == sine
        two.SetMagPhi(1.0, angle)
        assert (two.X(), two.Y()) == (math.cos(angle), sine)
        four.SetPtEtaPhiM(1.0, 0.0, angle, 0.0)
        assert four.Py() == math.sin(angle)
