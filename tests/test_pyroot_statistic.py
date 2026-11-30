"""``TStatistic`` keeps ROOT's weighted sums, so its summary is ROOT's arithmetic."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as R


def test_three_unit_samples_have_the_mean_and_rms_a_macro_expects(capsys):
    stat = R.TStatistic("a", "three samples")
    for value in (1, 2, 3):
        stat.Fill(value)
    assert (stat.GetN(), stat.GetW(), stat.GetSum(), stat.GetSum2()) == (3, 3.0, 6.0, 14.0)
    assert stat.GetMean() == 2.0
    assert stat.GetVariance() == pytest.approx(2 / 3)
    assert stat.GetRMS() == pytest.approx(0.816496580927726)
    assert stat.GetStandardDeviation() == pytest.approx(1.0)
    assert stat.GetMeanErr() == pytest.approx(1 / 3 ** 0.5)
    stat.Print()
    assert "TStatistic a: n=3 mean=2.0" in capsys.readouterr().out


def test_an_empty_statistic_answers_zero_rather_than_dividing_by_nothing():
    stat = R.TStatistic()
    assert (stat.GetN(), stat.GetMean(), stat.GetVariance(), stat.GetRMS()) == (0, 0.0, 0.0, 0.0)
    assert stat.GetStandardDeviation() == 0.0
    assert stat.GetMeanErr() == 0.0


def test_one_sample_has_no_spread_to_measure():
    stat = R.TStatistic()
    stat.Fill(5.0, 2.0)
    assert (stat.GetN(), stat.GetW()) == (2, 2.0)
    assert stat.GetMean() == 5.0
    assert stat.GetVariance() == 0.0
    one = R.TStatistic()
    one.Fill(1.5)
    assert one.GetStandardDeviation() == 0.0


def test_merge_adds_the_other_sums_as_though_both_had_been_filled():
    first, second = R.TStatistic(), R.TStatistic()
    for value in (1, 2, 3):
        first.Fill(value)
    second.Fill(4)
    first.Merge(second)
    assert (first.GetN(), first.GetMean(), first.GetSum2()) == (4, 2.5, 30.0)


def test_the_engine_base_answers_inheritsfrom_as_root_does():
    engine = R.TRandomEngine()
    assert engine.InheritsFrom("TRandomEngine")
    assert engine.InheritsFrom("TObject")
    assert not engine.InheritsFrom("TRandom3")
