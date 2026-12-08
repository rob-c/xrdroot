"""``TFoam``: ROOT's own names, ROOT's own defaults, over the PyFoam engine."""

import numpy as np
import pytest

from pyfoam import TFoam, TFoamIntegrand, TRandom3
from pyfoam.densities import GaussianMixture

#: The mixture the whole suite samples: two bumps in the unit square.
MIX = GaussianMixture([[0.3, 0.4], [0.7, 0.6]], [0.08, 0.12])


class TwoBumps(TFoamIntegrand):
    """``foam_demo.C``'s integrand, in the ROOT shape: ``Density(ndim, x)``."""

    def Density(self, ndim: int, x) -> float:
        return MIX.Density(ndim, x)


def test_a_foam_needs_a_generator_and_an_integrand() -> None:
    with pytest.raises(ValueError, match="SetPseRan"):
        TFoam("FoamX").Initialize()
    foam = TFoam("FoamX")
    foam.SetPseRan(TRandom3(4357))
    with pytest.raises(ValueError, match="SetRho"):
        foam.Initialize()


def test_root_s_construction_protocol() -> None:
    foam = TFoam("FoamX")
    assert foam.GetName() == "FoamX"
    assert foam.GetTitle() == "FoamX"
    assert foam.ClassName() == "TFoam"
    foam.SetName("Other")
    assert foam.GetName() == "Other"
    assert "1.02M" in foam.GetVersion()


def test_events_before_initialize_are_refused() -> None:
    foam = TFoam("FoamX")
    with pytest.raises(ValueError, match="Initialize"):
        foam.MakeEvent()
    with pytest.raises(ValueError, match="Initialize"):
        foam.GetMCwt()


def test_a_foam_makes_root_s_events() -> None:
    foam = TFoam("FoamX")
    foam.SetkDim(2)
    foam.SetnCells(300)
    foam.SetChat(0)
    foam.SetRho(TwoBumps())
    foam.SetPseRan(TRandom3(4357))
    foam.Initialize()
    vectors, weights = [], []
    for _ in range(1000):
        foam.MakeEvent()
        vectors.append(list(foam.GetMCvect()))
        weights.append(foam.GetMCwt())
    vectors = np.array(vectors)
    weights = np.array(weights)
    assert np.all(vectors >= 0.0) and np.all(vectors <= 1.0)
    # almost every event weighs one; the few whose density passed their
    # cell's primary estimate carry the overflow weight ROOT gives them too
    assert np.all(weights >= 1.0)
    assert np.mean(weights == 1.0) > 0.99
    ordered = np.sort(vectors[:, 0])
    cdf = MIX.marginal_cdf(0, ordered)
    below = np.arange(0, len(ordered)) / len(ordered)
    above = np.arange(1, len(ordered) + 1) / len(ordered)
    distance = max(np.max(np.abs(cdf - below)), np.max(np.abs(cdf - above)))
    assert distance < 1.95 / np.sqrt(len(ordered))


def test_a_foam_takes_a_generator_and_an_integrand_at_initialize() -> None:
    foam = TFoam("FoamX")
    foam.SetkDim(2)
    foam.SetnCells(200)
    foam.SetChat(0)
    foam.Initialize(TRandom3(4357), TwoBumps())
    foam.MakeEvent()
    assert 0.0 <= foam.GetMCwt()


def test_getmcvect_fills_the_array_root_hands_in() -> None:
    foam = TFoam("FoamX")
    foam.SetkDim(2)
    foam.SetnCells(200)
    foam.SetChat(0)
    foam.SetRho(TwoBumps())
    foam.SetPseRan(TRandom3(4357))
    foam.Initialize()
    into = [0.0, 0.0]
    foam.MakeEvent()
    vector = foam.GetMCvect(into)
    assert into == list(vector)
    assert foam.GetX() is not None


def test_makeevents_is_the_batched_extension_of_makeevent() -> None:
    foam = TFoam("FoamX")
    foam.SetkDim(2)
    foam.SetnCells(300)
    foam.SetChat(0)
    foam.SetRho(MIX)  # a DensityBatch integrand is picked up on its own
    foam.SetPseRan(TRandom3(4357))
    foam.Initialize()
    points, weights = foam.MakeEvents(50000)
    assert points.shape == (50000, 2)
    assert np.all(points >= 0.0) and np.all(points <= 1.0)
    assert np.all(weights >= 1.0)


def test_a_foam_can_be_built_in_parallel_through_root_s_names() -> None:
    foam = TFoam("FoamX")
    foam.SetkDim(2)
    foam.SetnCells(400)
    foam.SetChat(0)
    foam.SetRho(MIX)
    foam.SetPseRan(TRandom3(4357))
    foam.SetWorkers(4)
    foam.Initialize()
    _points, _ = foam.MakeEvents(50000)
    assert foam.GetPrimary() > 0.0
    result, error = foam.GetIntegMC()
    assert abs(result - MIX.integral()) < 4.0 * error
    assert foam.Finalize() == (result, error)


def test_weight_parameters_and_calls_are_reported() -> None:
    foam = TFoam("FoamX")
    foam.SetkDim(2)
    foam.SetnCells(200)
    foam.SetChat(0)
    foam.SetRho(MIX)
    foam.SetPseRan(TRandom3(4357))
    foam.Initialize()
    foam.MakeEvents(5000)
    count, mean, largest, spread = foam.GetWtParams()
    assert count >= 5000.0
    assert largest >= mean >= 0.0
    assert spread >= 0.0
    assert foam.GetnCalls() > 0
    assert foam.GetNCells() == 200


def test_chat_one_prints_root_s_banner(capsys: pytest.CaptureFixture) -> None:
    foam = TFoam("FoamX")
    foam.SetkDim(2)
    foam.SetnCells(30)
    foam.SetRho(MIX)
    foam.SetPseRan(TRandom3(4357))
    foam.Initialize()
    out = capsys.readouterr().out
    assert "TFoam::Initialize" in out
    assert "XPrime" in out
    assert "mcResult" in out
    assert "FINISHED" in out


def test_a_plain_callable_is_a_density_too() -> None:
    def bumps(ndim: int, x: np.ndarray) -> float:
        return float(np.exp(-20.0 * ((x[0] - 0.5) ** 2 + (x[1] - 0.5) ** 2)))

    foam = TFoam("FoamX")
    foam.SetkDim(2)
    foam.SetnCells(200)
    foam.SetChat(0)
    foam.SetRho(bumps)
    foam.SetPseRan(TRandom3(4357))
    foam.Initialize()
    foam.MakeEvent()
    vector = foam.GetMCvect()
    assert 0.0 <= vector[0] <= 1.0


def test_a_generator_with_root_s_names_is_taken_as_is() -> None:
    class OldRandom:
        """A generator in ROOT's own spelling, with no PyFoam names at all."""

        def __init__(self) -> None:
            self._stream = TRandom3(4357)

        def Rndm(self) -> float:
            return self._stream.rndm()

        def RndmArray(self, n: int) -> np.ndarray:
            return self._stream.rndm(n)

    foam = TFoam("FoamX")
    foam.SetkDim(2)
    foam.SetnCells(200)
    foam.SetChat(0)
    foam.SetRho(MIX)
    foam.SetPseRan(OldRandom())
    foam.Initialize()
    foam.MakeEvent()
    assert 0.0 <= foam.GetMCvect()[0] <= 1.0


def test_something_that_is_not_a_generator_is_refused() -> None:
    foam = TFoam("FoamX")
    foam.SetkDim(2)
    foam.SetRho(MIX)
    with pytest.raises(ValueError, match="random generator"):
        foam.Initialize(random=object())


def test_something_that_is_not_a_density_is_refused() -> None:
    foam = TFoam("FoamX")
    foam.SetkDim(2)
    foam.SetPseRan(TRandom3(4357))
    with pytest.raises(ValueError, match="not a density"):
        foam.Initialize(integrand=object())
