"""RuleFit: its forest's rules, its linear terms, its gradient-directed path, its weight file."""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from tmvafitsupport import reader
from tmvasupport import classify, loader, session
from xrdroot.tmva import TMVAError
from xrdroot.tmva.rules import Rule, rule_matrix

__all__ = ["session"]

RULEFIT = ROOT.TMVA.Types.kRuleFit
#: A forest and a path small enough to be quick.
SMALL = "!H:!V:nTrees=3:GDNSteps=300:GDTau=0.5"


def _extremes(title: str) -> tuple[float, float]:
    made = reader(title, silent=True)
    return (
        made.EvaluateMVA([2.0, 2.0, 2.0, 2.0], title),
        made.EvaluateMVA([-2.0, -2.0, -2.0, -2.0], title),
    )


@pytest.mark.parametrize(
    "options",
    [
        f"{SMALL}:Model=ModRuleLinear",
        f"{SMALL}:Model=ModRule:ForestType=Random",
        f"{SMALL}:Model=ModLinear",
        "!H:!V:nTrees=2:GDNSteps=200:GDTau=-1:GDTauPrec=0.05",
    ],
)
def test_every_model_is_fitted_printed_and_read_back_by_a_reader(session, capsys, options):
    classify([(RULEFIT, "RuleFit", options)])
    printed = capsys.readouterr().out
    assert "RULE ENSEMBLE SUMMARY" in printed and "M o d e l" in printed
    high, low = _extremes("RuleFit")
    assert high > low


def test_a_forest_of_many_rules_prints_only_the_ten_most_important(session, capsys):
    classify([(RULEFIT, "RuleFit", "!H:!V:nTrees=6:GDNSteps=300:GDTau=0:MinImp=0")])
    assert "Skipping the next" in capsys.readouterr().out


def test_rules_all_below_the_importance_cut_are_all_removed(session, capsys):
    classify([(RULEFIT, "RuleFit", f"{SMALL}:MinImp=2")])
    printed = capsys.readouterr().out
    assert "none passed!" in printed and "Rule terms were disabled" not in printed


@pytest.mark.parametrize(
    ("options", "said"),
    [
        ("RuleFitModule=RFFriedman", "Friedman's own RuleFit"),
        ("Model=ModTree", "not a RuleFit model"),
    ],
)
def test_a_module_or_model_xrdroot_does_not_have_is_refused(session, options, said):
    factory = ROOT.TMVA.Factory("job", "!V:Silent:AnalysisType=Classification")
    with pytest.raises(TMVAError, match=said):
        factory.BookMethod(loader(), RULEFIT, "RuleFit", options)


def test_a_rule_of_no_rules_is_a_matrix_of_no_columns():
    assert rule_matrix([], np.zeros((3, 2))).shape == (3, 0)
    inside = rule_matrix(
        [Rule({0: (None, 1.0), 1: (0.0, None)})], np.array([[0.5, 0.5], [2.0, 0.5]])
    )
    assert inside[:, 0].tolist() == [1.0, 0.0]


def test_rules_are_thinned_by_draws_of_the_scripts_own_generator(session):
    """``RemoveSimilarRules`` asks ``gRandom``, so a script that seeds it gets other rules."""
    kept = []
    for seed in (1, 1, 2):
        ROOT.gRandom.SetSeed(seed)
        classify([(RULEFIT, "RuleFit", f"{SMALL}:Model=ModRule")])
        kept.append(_extremes("RuleFit"))
    assert kept[0] == kept[1] != kept[2]


def test_what_the_rules_are_is_written_beside_the_linear_terms(session):
    classify([(RULEFIT, "RuleFit", f"{SMALL}:MinImp=0")])
    found = xrdroot.open_root("out.root")["dataset/Method_RuleFit/RuleFit"]
    rules = found["MonitorNtuple_RuleFit"].arrays()
    assert set(np.unique(rules["type"])) <= {-1, 1} and max(rules["importance"]) <= 1.0
    assert found["RuleDistNtuple"].num_entries == found["RuleDist"].entries
    assert found["sigvar0"].entries > 0 and found["bkgvar0"].entries > 0
