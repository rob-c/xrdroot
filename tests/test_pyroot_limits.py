"""``TFeldmanCousins``, ``TRolke`` and ``TLimit``: the numbers and the lines ROOT 6.40 gives.

The methods themselves are tested where they live, in ``pymaths``. Here it is ROOT's classes:
what they keep between calls, where they put an answer, and what they print on which stream.
"""

from __future__ import annotations

import ctypes
import math

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycint.execute import run

#: The limits are ROOT's but for the last digits, where the sums' own rounding is.
REL = 1e-11


def doubles():
    return ctypes.c_double(0.0), ctypes.c_double(0.0)


# -- TFeldmanCousins ------------------------------------------------------------------


def test_feldman_and_cousins_interval_keeps_both_limits():
    f = ROOT.TFeldmanCousins()
    assert f.CalculateUpperLimit(10, 3) == pytest.approx(13.505)
    assert f.GetLowerLimit() == pytest.approx(2.635)
    assert f.GetUpperLimit() == pytest.approx(13.505)
    assert (f.GetNobserved(), f.GetNbackground(), f.GetCL()) == (10.0, 3.0, 0.9)
    assert f.CalculateLowerLimit(17, 3) == pytest.approx(8.04)


def test_the_quick_option_jumps_to_where_the_count_says_the_limit_is():
    f = ROOT.TFeldmanCousins(0.9, "Q")
    assert f.CalculateUpperLimit(17, 0) == pytest.approx(28.045)
    assert f.CalculateUpperLimit(0, 12) == pytest.approx(0.67)


def test_the_scan_is_the_callers_to_choose():
    f = ROOT.TFeldmanCousins()
    f.SetCL(0.9)
    f.SetMuMin(1)
    f.SetMuMax(20)
    f.SetMuStep(0.02)
    f.SetNobserved(4)
    f.SetNbackground(2)
    assert (f.GetMuMin(), f.GetMuMax(), f.GetMuStep(), f.GetNMax()) == (1.0, 20.0, 0.02, 20.0)
    assert (f.GetNobserved(), f.GetNbackground()) == (4.0, 2.0)
    assert f.CalculateLowerLimit(8, 2.5) == pytest.approx(1.82)
    assert f.CalculateLowerLimit(30, 2.5) == -999


def test_a_step_of_nothing_is_refused_in_roots_words(capsys):
    f = ROOT.TFeldmanCousins()
    f.SetMuStep(0)
    assert f.GetMuStep() == 0.005
    assert capsys.readouterr().out == (
        "TFeldmanCousins::SetMuStep ERROR New step size is zero - unable to change value\n"
    )


# -- TRolke ---------------------------------------------------------------------------


def rolke(level=0.9):
    """Model 3 with five of background expected and ten seen."""
    t = ROOT.TRolke(level)
    t.SetGaussBkgGaussEff(10, 5, 0.9, 0.05, 0.5)
    return t


@pytest.mark.parametrize(
    ("setter", "measured", "expected"),
    [
        ("SetPoissonBkgBinomEff", (10, 10, 50, 2.5, 100), (2.0280830434240729, 24.281350328465791)),
        ("SetPoissonBkgGaussEff", (10, 3, 0.9, 2.5, 0.05), (4.6900476735107937, 16.8394099306477)),
        ("SetGaussBkgGaussEff", (10, 5, 0.9, 0.05, 0.5), (0.62666684732874101, 12.5123361493603)),
        ("SetPoissonBkgKnownEff", (10, 7, 2.5, 0.6), (3.9697380957169166, 22.55319457776254)),
        ("SetGaussBkgKnownEff", (10, 4, 1, 0.7), (1.8572436460184507, 17.611779400277047)),
        ("SetKnownBkgBinomEff", (10, 98, 100, 1.5), (4.242002941268602, 14.947421123646205)),
        ("SetKnownBkgGaussEff", (10, 0.8, 0.1, 2.5), (3.876838062849894, 17.77936368049193)),
    ],
)
def test_each_models_limits_go_where_the_references_say(setter, measured, expected):
    t = ROOT.TRolke()
    getattr(t, setter)(*measured)
    low, high = doubles()
    assert t.GetLimits(low, high)
    assert (low.value, high.value) == pytest.approx(expected, rel=REL)
    assert (t.GetLowerLimit(), t.GetUpperLimit()) == (low.value, high.value)


def test_the_limits_to_expect_of_the_background_alone():
    t = rolke()
    low, high = doubles()
    x = ctypes.c_int(0)
    assert t.GetSensitivity(low, high)
    once = low.value, high.value
    assert once == pytest.approx((0.038582737995116342, 5.2154306831003163), rel=REL)
    assert t.GetLimitsQuantile(low, high, x, 0.5)
    assert (x.value, high.value) == (5, pytest.approx(5.2291392987075609, rel=REL))
    assert t.GetLimitsML(low, high, x)
    assert (x.value, high.value) == (5, pytest.approx(5.2291392987075609, rel=REL))


def test_a_sensitivity_is_added_to_what_the_references_held():
    """ROOT never sets them to zero, and divides what they held by the weights with the rest."""
    low, high = ctypes.c_double(1.0), ctypes.c_double(2.0)
    rolke().GetSensitivity(low, high)
    assert (low.value, high.value) == pytest.approx((1.03858, 7.21543), rel=1e-4)


def test_the_critical_number_is_the_least_count_with_a_lower_limit(capsys):
    t = rolke()
    count = ctypes.c_int(0)
    assert t.GetCriticalNumber(count)
    assert count.value == 10
    assert not t.GetCriticalNumber(count, 3)
    assert count.value == -1
    assert capsys.readouterr().err == (
        "TRolke GetCriticalNumber : Error: problem finding rolke inverse. Specify a larger maxtry "
        "value. maxtry was: 3. highest x considered was j 3\n"
    )


def test_no_model_has_no_limits_and_says_so(capsys):
    t = ROOT.TRolke()
    low, high = doubles()
    assert not t.GetLimits(low, high)
    assert capsys.readouterr().err == (
        "TRolke - Error: Model id 0\nTRolke - Please specify a model with e.g. "
        "'SetGaussBkgGaussEff' (read the docs in Rolke.cxx )\n"
    )
    with pytest.raises(ValueError, match="numbered 1 to 7"):
        t.GetSensitivity(low, high)
    assert capsys.readouterr().err == "TRolke::GetBackground(): Model NR: 0 unknown\n"


def test_a_model_number_past_the_last_is_only_named(capsys):
    t = ROOT.TRolke()
    with pytest.raises(ValueError, match="8 is not one"):
        t.CalculateInterval(1, 1, 1, 1, 1, 1, 8, 1, 1, 1, 1, 1)
    capsys.readouterr()
    assert not t.GetLimits(*doubles())
    assert capsys.readouterr().err == "TRolke - Error: Model id 8\n"


def test_limits_with_nothing_between_them_are_none(capsys):
    """An efficiency below zero turns the interval round, which is how ROOT comes to say it."""
    t = ROOT.TRolke()
    t.SetBounding(True)
    t.SetGaussBkgKnownEff(10, 5, 0.5, -1.0)
    low, high = doubles()
    assert t.GetBounding()
    assert not t.GetLimits(low, high)
    assert (low.value, high.value) == (0.0, pytest.approx(-11.187266645626561, rel=REL))
    assert capsys.readouterr().err == "TRolke - Warning: no limits found\n"


def test_a_background_too_great_to_find_the_likeliest_count_of(monkeypatch, capsys):
    from xrdroot.pyroot import limits

    monkeypatch.setattr(limits, "_falls", lambda x, background: False)
    assert not rolke().GetLimitsML(*doubles(), ctypes.c_int(0))
    assert capsys.readouterr().out == "internal error finding maximum of distribution\n"


def test_the_deprecated_calls_work_and_warn_twice(capsys):
    t = ROOT.TRolke()
    t.SetCLSigmas(2)
    assert t.GetCL() == pytest.approx(0.95449973610364158, rel=1e-15)
    for _ in range(3):
        found = t.CalculateInterval(5, 10, 50, 0, 0, 0, 1, 0, 0, 2.5, 0, 100)
        t.SetSwitch(False)
    assert found == pytest.approx(14.047714630665103, rel=REL)
    said = capsys.readouterr().err
    assert said.count("'CalculateInterval' is deprecated and may be removed") == 2
    assert said.count("'SetSwitch' is deprecated and may be removed") == 2
    assert said.count("*" * 43 + "\n") == 8
    t.SetCL(0.5)
    assert t.GetCL() == 0.5


def test_a_rolke_prints_what_it_holds(capsys):
    t = ROOT.TRolke()
    t.SetGaussBkgGaussEff(1, 5, 0.9, 0.05, 0.5)
    t.GetUpperLimit()
    t.Print()
    lines = capsys.readouterr().out.splitlines()
    assert lines[:8] == [
        "*******************************************",
        "* TRolke::Print() - dump of internals:                ",
        "*",
        "* model id, mid = 3",
        "*",
        "*             x = 1",
        "*            bm = 5",
        "*            em = 0.9",
    ]
    assert lines[16:] == [
        "*",
        "*            CL = 0.9",
        "*      Bounding = 0",
        "*",
        "* calculated on demand only:",
        "*   fUpperLimit = 0.422986",
        "*   fLowerLimit = 0",
        "*******************************************",
    ]


def test_a_macros_references_are_written(tmp_path, capsys):
    macro = tmp_path / "rolke.C"
    macro.write_text(
        """void rolke() {
   TRolke t; double low, high; int x, critical;
   t.SetGaussBkgGaussEff(10, 5, 0.9, 0.05, 0.5);
   t.GetLimits(low, high);
   cout << low << " " << high << endl;
   t.GetLimitsQuantile(low, high, x);
   t.GetCriticalNumber(critical);
   cout << high << " " << x << " " << critical << endl;
}
"""
    )
    run(macro, use_cache=False)
    assert capsys.readouterr().out == "0.626667 12.5123\n5.22914 5 10\n"


# -- TLimit ---------------------------------------------------------------------------


def channels(kind, prefix):
    made = [kind(prefix + name, "", 4, 0, 4) for name in "sbd"]
    contents = ((0.3, 1.1, 2.2, 0, 0.7, 0.1), (1.5, 8.3, 31.7, 4.4, 0, 2.5), (1, 9, 30, 5, 0, 1))
    for histogram, values, error in zip(made, contents, (0.1, 0.05, 0.0), strict=True):
        histogram.Sumw2()
        for at, value in enumerate(values):
            histogram.SetBinContent(at, value)
            histogram.SetBinError(at, value * error)
    return made


def vector(*values):
    made = ROOT.TVectorD(len(values))
    for at, value in enumerate(values):
        made[at] = value
    return made


def named(*names):
    made = ROOT.TObjArray()
    for name in names:
        made.Add(ROOT.TObjString(name))
    return made


def test_a_limit_from_numbers_is_roots(capsys):
    generator = ROOT.TRandom3(7)
    made = ROOT.TLimit.ComputeLimit(3.0, 5.0, 6, 2000, False, generator)
    assert generator.Rndm() == 0.45804044092074037
    assert made.CLb() == 0.6265
    assert made.CLsb() == pytest.approx(0.31165703321445554, rel=REL)
    assert made.CLs() == pytest.approx(0.49745735548995301, rel=REL)
    assert made.CLs(True) == pytest.approx(0.48124501197126895, rel=REL)
    assert (made.GetDtot(), made.GetStot(), made.GetBtot()) == (6, 3.0, 5.0)
    assert made.GetStatistic() == pytest.approx(0.35995644905117263, rel=1e-12)
    assert capsys.readouterr().out == ""


def test_the_expected_levels_are_roots():
    made = ROOT.TLimit.ComputeLimit(3.0, 5.0, 6, 2000, False, ROOT.TRandom3(7))
    assert made.GetExpectedStatistic_b(1) == pytest.approx(3.1799782245255863, rel=1e-12)
    assert made.GetExpectedStatistic_sb(-2) == pytest.approx(-7.1601016188805975, rel=1e-12)
    assert made.GetExpectedCLsb_b() == pytest.approx(0.19221079201239222, rel=REL)
    assert made.GetExpectedCLb_b(2) == 0.0465
    assert made.GetExpectedCLb_sb(-1) == pytest.approx(0.075240973929620328, rel=REL)
    assert made.GetExpectedCLs_b(-1) == pytest.approx(0.51497141723419282, rel=REL)
    assert made.GetAverageCLsb() == pytest.approx(0.19695196890824443, rel=REL)
    assert made.GetAverageCLs() == pytest.approx(0.29502667660201021, rel=REL)


@pytest.mark.parametrize("name", ["Statistic_b", "Statistic_sb", "CLsb_b", "CLb_b", "CLb_sb"])
def test_nothing_is_expected_past_two_deviations(name):
    made = ROOT.TLimit.ComputeLimit(3.0, 5.0, 6, 10)
    assert getattr(made, "GetExpected" + name)(3) == 0
    assert math.isnan(made.GetExpectedCLs_b(3))


@pytest.mark.usefixtures("fused")
def test_a_limit_from_histograms_warns_of_bins_with_no_background(capsys):
    made = ROOT.TLimit.ComputeLimit(*channels(ROOT.TH1D, "d"), 2000)
    assert capsys.readouterr().out == (
        "WARNING: Ignoring bin 4 of channel 0 which has s=0.7 but b=0\n"
        "         Maybe the MC statistic has to be improved...\n"
    )
    assert made.CLb() == 0.3885
    assert made.CLsb() == pytest.approx(0.095735241399046184, rel=REL)
    assert made.GetDtot() == 44


def test_systematics_move_the_channels_that_share_them_together(capsys):
    """After the draws of three computations before it, as ROOT was run."""
    generator, errors = ROOT.TRandom3(7), (vector(0.1, 0.2), vector(0.3, 0.05))
    names, d = named("lumi", "eff"), channels(ROOT.TH1D, "d")
    ROOT.TLimit.ComputeLimit(3.0, 5.0, 6, 2000, False, generator)
    generator.Rndm()
    ROOT.TLimit.ComputeLimit(*d, 2000, True, generator)
    generator.Rndm()
    shared = ROOT.TLimit.ComputeLimit(*d, *errors, names, 2000, False, generator)
    assert shared.CLb() == 0.578
    assert generator.Rndm() == 0.6993955485522747
    source = ROOT.TLimitDataSource(*d, *errors, names)
    source.AddChannel(*channels(ROOT.TH1F, "f"), vector(0.15), vector(0.4), named("lumi"))
    both = ROOT.TLimit.ComputeLimit(source, 2000, True, generator)
    assert both.CLb() == 0.569
    assert both.CLsb() == pytest.approx(0.054677198676658205, rel=REL)
    assert both.GetStot() == pytest.approx(8.0000000596046448, rel=1e-15)
    assert generator.Rndm() == 0.79193220590241253


def test_a_source_holds_a_channel_in_six_arrays():
    s, b, d = channels(ROOT.TH1D, "d")
    source = ROOT.TLimitDataSource()
    source.AddChannel(s, b, d)
    source.SetOwner(False)
    assert source.GetSignal().At(0) is s
    assert source.GetBackground().At(0) is b
    assert source.GetCandidates().At(0) is d
    assert source.GetErrorOnSignal().At(0).GetNrows() == 1
    assert source.GetErrorOnBackground().At(0)[0] == 0
    assert source.GetErrorNames().At(0).GetEntries() == 0


def test_a_generator_with_draws_of_its_own_is_refused():
    class Mine(ROOT.TRandom3):
        def Rndm(self):
            return 0.5

    with pytest.raises(UnsupportedFeatureError, match="Mine draws with a Rndm of its own"):
        ROOT.TLimit.ComputeLimit(3.0, 5.0, 6, 10, False, Mine())


def test_a_confidence_level_may_be_filled_by_hand(capsys):
    """Ten experiments whose statistics are their numbers, as ``TLimit`` fills one."""
    made = ROOT.TConfidenceLevel(10, False)
    statistics, weights = np.arange(10.0), np.full(10, 1e3)
    made.SetTSB(statistics)
    made.SetTSS(statistics + 1)
    made.SetLRB(weights)
    made.SetLRS(weights)
    made.SetTSD(4)
    made.SetStot(2)
    made.SetBtot(3)
    made.SetDtot(5)
    assert made.CLb() == 0.4
    assert made.CLsb() == pytest.approx(500.0)
    assert made.Get3sProbability() == 0.9
    assert made.Get5sProbability() == 0.0
    made.SetTSD(-1)
    assert made.CLs() == 0
    assert capsys.readouterr().out == "Warning: clb = 0 !\n"


def test_a_confidence_level_draws_both_hypotheses_over_one_range():
    made = ROOT.TLimit.ComputeLimit(3.0, 5.0, 6, 800, False, ROOT.TRandom3(7))
    canvas = ROOT.TCanvas("limits", "limits")
    made.Draw()
    background, signal = (canvas.FindObject(name) for name in ("b_hist", "sb_hist"))
    assert background.GetEntries() == signal.GetEntries() == 800
    assert background.GetMean() > signal.GetMean()
    ends = {(one.GetXaxis().GetXmin(), one.GetXaxis().GetXmax()) for one in (background, signal)}
    assert len(ends) == 1
    assert signal.GetLineStyle() == 3
    assert not ROOT.gDirectory.FindObject("TConfidenceLevel_Draw")
