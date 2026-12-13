"""``TRandomGen`` and the generators ROOT makes of it, against what ROOT 6.40.04 prints."""

from __future__ import annotations

import pickle

import pytest

import xrdroot.pyroot as ROOT
from xrdroot import UnsupportedFeatureError

#: The thousandth ``Rndm()`` after ``SetSeed(4357)``, by engine: later than any first run of
#: an engine's numbers, so that what is skipped between runs is in it.
THOUSANDTH = {
    "ROOT::Math::MixMaxEngine<240,0>": 0.95185395765115499,
    "ROOT::Math::MixMaxEngine<17,0>": 0.73568151265044679,
    "ROOT::Math::MixMaxEngine<17,1>": 0.22820508532991174,
    "ROOT::Math::MixMaxEngine<256,2>": 0.22355344015025005,
    "ROOT::Math::StdEngine<std::mt19937_64>": 0.97576568864222457,
}


@pytest.mark.parametrize("engine", list(THOUSANDTH))
def test_a_generator_of_a_named_engine_draws_roots_numbers(engine: str) -> None:
    generator = ROOT.TRandomGen[engine](1)
    generator.SetSeed(4357)
    assert [generator.Rndm() for _ in range(1000)][-1] == THOUSANDTH[engine]


def test_the_typedefs_are_the_template_about_their_engines() -> None:
    assert ROOT.TRandomGen["ROOT::Math::MixMaxEngine<256, 2>"] is ROOT.TRandomMixMax256
    assert ROOT.TRandomGen["StdEngine<std::ranlux48>"] is ROOT.TRandomRanlux48
    named = [str(kind().GetName()) for kind in (ROOT.TRandomMT64, ROOT.TRandomRanlux48)]
    assert named == ["Random_std_mt19937_64", "Random_std_ranlux48"]


def test_the_class_is_named_as_roots_dictionary_names_it() -> None:
    assert ROOT.TRandomRanlux48().ClassName() == (
        "TRandomGen<ROOT::Math::StdEngine<discard_block_engine<"
        "subtract_with_carry_engine<ULong64_t,48,5,12>,389,11> > >"
    )


def test_a_seed_of_all_its_bits_is_taken_whole() -> None:
    assert ROOT.TRandomMixMax(123456789012345).Rndm() == 0.93513843294373367


def test_an_engine_kept_in_a_pickle_goes_on_where_it_was() -> None:
    engine = ROOT.TRandomMixMax17(3)._xrd
    engine.rndm(40)
    assert pickle.loads(pickle.dumps(engine)).rndm() == engine.rndm()


def test_a_template_without_an_engine_or_with_a_strange_one_is_refused() -> None:
    with pytest.raises(UnsupportedFeatureError, match="an engine has to be named"):
        ROOT.TRandomGen()
    with pytest.raises(UnsupportedFeatureError, match="does not have"):
        ROOT.TRandomGen["ROOT::Math::RanluxppEngine<2048>"]
