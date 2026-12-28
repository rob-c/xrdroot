"""``TStatistic`` keeps ROOT's running second moment, so its summary is ROOT's arithmetic.

The numbers are the ones PyROOT's own ``TStatistic`` answers, asked of the 6.40.04 oracle
for the same fills, and the printed lines are the ones it prints.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as R


def test_three_unit_samples_have_the_mean_and_rms_a_macro_expects(capsys):
    stat = R.TStatistic("a", "three samples")
    for value in (1, 2, 3):
        stat.Fill(value)
    assert (stat.GetN(), stat.GetW(), stat.GetW2(), stat.GetM2()) == (3, 3.0, 3.0, 2.0)
    assert stat.GetMean() == 2.0
    assert stat.GetVar() == pytest.approx(1.0)  # over the fills less one, as ROOT has it
    assert stat.GetRMS() == pytest.approx(1.0)
    assert stat.GetMeanErr() == pytest.approx(0.5773502691896257)
    assert stat.GetNeff() == 3
    assert (stat.GetMin(), stat.GetMax()) == (1.0, 3.0)
    stat.Print()
    assert (
        capsys.readouterr().out == " OBJ: TStatistic\t a \t Mean = 2 +- 0.5774 \t RMS = 1 \t"
        " Count = 3 \t Min = 1 \t Max = 3\n"
    )


def test_an_empty_statistic_answers_root_s_minus_one_for_a_spread():
    stat = R.TStatistic()
    assert (stat.GetN(), stat.GetMean(), stat.GetMeanErr(), stat.GetNeff()) == (0, 0.0, 0.0, 0)
    assert (stat.GetVar(), stat.GetRMS()) == (-1.0, -1.0)


def test_a_weight_counts_its_square_but_only_one_fill():
    """A single fill of weight two is one sample of two entries' weight, with no spread."""
    stat = R.TStatistic()
    stat.Fill(5.0, 2.0)
    assert (stat.GetN(), stat.GetW(), stat.GetW2()) == (1, 2.0, 4.0)
    assert (stat.GetMean(), stat.GetVar(), stat.GetNeff()) == (5.0, 0.0, 1)
    assert stat.GetMeanErr() == 0.0
    stat.Fill(7.0, 2.0)  # two fills now, so a spread to measure
    assert (stat.GetN(), stat.GetW(), stat.GetVar()) == (2, 4.0, pytest.approx(2.0))
    assert stat.GetMeanErr() == pytest.approx(1.0)


def test_a_zero_weight_adds_nothing_and_a_weight_that_cancels_is_warned_about(capsys):
    stat = R.TStatistic()
    stat.Fill(5.0, 0.0)
    assert (stat.GetN(), stat.GetW(), stat.GetMin()) == (0, 0.0, stat.LARGEST)
    stat.Fill(1.0, 1.0)
    stat.Fill(2.0, -1.0)
    assert "Warning in <TStatistic::Fill>: Sum of weights is zero" in capsys.readouterr().err
    assert (stat.GetN(), stat.GetW()) == (1, 1.0)


def test_merge_pools_the_second_moments_as_though_one_pass_filled_both():
    first, second = R.TStatistic(), R.TStatistic()
    for value in (1, 2, 3):
        first.Fill(value)
    second.Fill(4)
    assert first.Merge(second) == 2
    assert (first.GetN(), first.GetMean(), first.GetVar()) == (4, 2.5, pytest.approx(5 / 3))
    assert first.GetRMS() == pytest.approx(1.2909944487358056)
    assert (first.GetMin(), first.GetMax()) == (1.0, 4.0)


def test_merge_takes_a_list_of_statistics_and_leaves_out_the_empty_ones():
    first, second, empty = R.TStatistic("a"), R.TStatistic("b"), R.TStatistic("c")
    first.Fill(1.0)
    second.Fill(3.0)
    listed = R.TList()
    listed.Add(second)
    listed.Add(empty)
    assert first.Merge(listed) == 2
    assert (first.GetN(), first.GetMean()) == (2, 2.0)
    assert R.TStatistic().Merge(R.TList()) == 0  # nothing filled anywhere


def test_the_engine_base_answers_inheritsfrom_as_root_does():
    engine = R.TRandomEngine()
    assert engine.InheritsFrom("TRandomEngine")
    assert engine.InheritsFrom("TObject")
    assert not engine.InheritsFrom("TRandom3")


def test_a_count_and_an_array_fill_the_statistic_as_root_s_constructor_does():
    stat = R.TStatistic("batch", 4, [1.0, 2.0, 3.0, 4.0])
    assert (stat.GetN(), stat.GetMean(), stat.GetRMS()) == (
        4,
        pytest.approx(2.5),
        pytest.approx(1.2909944487358056),
    )
    weighted = R.TStatistic("weighted", 2, [1.0, 3.0], [3.0, 1.0])
    assert (weighted.GetN(), weighted.GetW(), weighted.GetMean()) == (
        2,
        4.0,
        pytest.approx(1.5),
    )
    default = R.TStatistic("default", 2, [2.0, 4.0], None)
    assert (default.GetN(), default.GetMean()) == (2, 3.0)
