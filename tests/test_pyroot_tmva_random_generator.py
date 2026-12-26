"""``TMVA::RandomGenerator`` over ROOT's ``TRandom`` generators."""

from __future__ import annotations

import xrdroot.pyroot as ROOT


def test_random_generator_adapts_a_trandom_to_the_stl_engine_interface() -> None:
    assert ROOT.kMaxUInt == 2**32 - 1
    engine = ROOT.TMVA.RandomGenerator["TRandom3"](100)
    assert engine.min() == 0
    assert engine.max() == ROOT.kMaxUInt
    first = engine()
    assert isinstance(first, int)
    assert 0 <= first <= engine.max()
    matching = ROOT.TMVA.RandomGenerator["TRandom3"](100)
    assert first == matching()


def test_random_generator_discard_advances_the_same_stream() -> None:
    first = ROOT.TMVA.RandomGenerator["TRandom3"](100)
    second = ROOT.TMVA.RandomGenerator["TRandom3"](100)
    for _ in range(10):
        first()
    second.discard(10)
    assert [first() for _ in range(5)] == [second() for _ in range(5)]
    second.seed(100)
    assert second() == ROOT.TMVA.RandomGenerator["TRandom3"](100)()


def test_random_generator_template_arguments_name_the_generator_and_its_range() -> None:
    two_args = ROOT.TMVA.RandomGenerator["TRandom2", "unsigned int"]
    assert two_args(1).max() == ROOT.kMaxUInt
    wrapped = ROOT.TMVA.RandomGenerator["TRandom1", "unsigned int", 2**64 - 1](1)
    assert wrapped.max() == 2**32 - 1
    wide = ROOT.TMVA.RandomGenerator["TRandom3", "unsigned long long", 2**64 - 1](1)
    assert wide.max() == 2**64 - 1
    assert ROOT.TMVA.RandomGenerator(1).max() == ROOT.kMaxUInt
