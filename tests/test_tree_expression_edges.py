"""What ``TTree::Draw``'s arithmetic makes of what has no value: a quotient with nothing under
it, the logarithm of nought, the root of a negative number."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from xrdroot import cint
from xrdroot.formula import compile_formula

DATA = Path(__file__).parent / "data"


def test_an_expression_with_no_value_has_the_one_root_gives_it(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    cint.run(str(DATA / "tree_edges.C"))
    printed = capsys.readouterr().out.splitlines()
    assert printed == (DATA / "tree_edges-6.40.txt").read_text().splitlines()


@pytest.mark.parametrize(("text", "held"), [("log(x)", [0.0, 0.0]), ("std::log(x)", [-np.inf] * 2),
                                            ("TMath::Log(x)", [-np.inf] * 2)])  # fmt: skip
def test_cs_own_functions_keep_the_values_c_gives(text, held):
    with np.errstate(divide="ignore"):
        values = compile_formula(text, ["x"]).evaluate({"x": np.zeros(2)})
    assert list(values) == held
