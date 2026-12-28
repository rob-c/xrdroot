"""``ROOT::Math::Random<Engine>``: its engines, uniforms and distributions."""

from __future__ import annotations

import math

import pytest

import xrdroot.pyroot as ROOT
from xrdroot import UnsupportedFeatureError
from xrdroot import random as xrandom


def test_a_random_names_its_engine_and_draws_its_engine_s_numbers() -> None:
    kind = ROOT.Math.Random["MersenneTwisterEngine"]
    assert kind is ROOT.Math.Random["ROOT::Math::MersenneTwisterEngine"]
    assert issubclass(kind, ROOT.Math.Random)
    made = kind(17)
    beneath = xrandom.TRandom3(17)
    assert made() == float(beneath.rndm())
    assert made.Gaus(1, 2) == float(beneath.gaus(1, 2))


def test_mixmax_and_gsl_engines_are_the_generators_xrdroot_already_carries() -> None:
    mix = ROOT.Math.Random["ROOT::Math::MixMaxEngine<256, 2>"](42)
    beneath = xrandom.EngineRandom("MixMax256_2", 42)
    assert mix() == float(beneath.rndm())
    gsl = ROOT.Math.Random["GSLRngMT"]()
    assert gsl() == float(xrandom.TRandom3(4357).rndm())


def test_a_default_seed_is_each_engine_s_own_and_both_distributions_agree() -> None:
    first, second = ROOT.Math.Random["MersenneTwisterEngine"](), (
        ROOT.Math.Random["MersenneTwisterEngine"]()
    )
    assert first() == second()
    first, second = ROOT.Math.Random["MixMaxEngine240"](), ROOT.Math.Random["MixMaxEngine240"]()
    assert first.LogNormal(5.0, 2.0) == math.exp(second.Gaus(5.0, 2.0))


def test_random_without_an_engine_or_with_an_unknown_one_is_refused() -> None:
    with pytest.raises(UnsupportedFeatureError, match="name its engine"):
        ROOT.Math.Random()
    with pytest.raises(UnsupportedFeatureError, match="does not have"):
        ROOT.Math.Random["NotAnEngine"]
