"""``&x`` where ROOT asks for an array: ``new TGraph(1, &x, &y)``.

A point or two is often handed over as the addresses of plain numbers. Every constructor and
setter that reads ``n`` numbers from a pointer reads the one there; the values are ROOT's own
for the same macro.
"""

from __future__ import annotations

import pytest

from xrdroot import cint, pyroot

#: What each line prints, as ROOT 6.40.04 prints it.
LINES = {
    "TGraph g(1, &x, &y); printf(\"%g %g\", g.GetX()[0], g.GetY()[0]);": "1 2",
    "TGraph g(1, &fx, &fy); printf(\"%g %g\", g.GetX()[0], g.GetY()[0]);": "3 4",
    "TGraph g(1, &ix, &iy); printf(\"%g %g\", g.GetX()[0], g.GetY()[0]);": "5 6",
    "TGraphErrors g(1, &x, &y, &e, &e); printf(\"%g %g\", g.GetX()[0], g.GetEY()[0]);": "1 0.1",
    "TGraphAsymmErrors g(1, &x, &y, &e, &e, &e, &e); printf(\"%g\", g.GetEYlow()[0]);": "0.1",
    "TGraph2D g(1, &x, &y, &z); printf(\"%g\", g.GetZ()[0]);": "9",
    "TPolyLine l(1, &x, &y); printf(\"%g\", l.GetX()[0]);": "1",
    "TPolyMarker m(1, &x, &y); printf(\"%g\", m.GetY()[0]);": "2",
    "TPolyLine3D l(1, &x, &y, &z); printf(\"%g\", l.GetP()[2]);": "9",
    "TH1D h(\"h\", \"\", 4, 0, 4); h.FillN(1, &x, &y); h.FillN(1, &x, nullptr);"
    " printf(\"%g\", h.GetBinContent(2));": "3",
    "TH2D h(\"h\", \"\", 4, 0, 4, 4, 0, 4); h.FillN(1, &x, &y, &e);"
    " printf(\"%g\", h.GetBinContent(2, 3));": "0.1",
    "TF1 f(\"f\", \"[0]*x\", 0, 3); f.SetParameters(&y); f.SetParErrors(&e);"
    " printf(\"%g %g\", f.Eval(2), f.GetParError(0));": "4 0.1",
    "TH1D h(\"h\", \"\", 4, 0, 4); h.Fill(1); double q, p = .5; h.GetQuantiles(1, &q, &p);"
    " printf(\"%g\", q);": "1.5",
    "TVectorD v(1, &x); TArrayD a(1, &y); printf(\"%g %g\", v[0], a[0]);": "1 2",
}  # fmt: skip


@pytest.mark.parametrize("line", LINES)
def test_the_address_of_a_number_is_read_as_an_array_of_one(line, capsys):
    declared = "double x = 1, y = 2, z = 9, e = .1; float fx = 3, fy = 4; int ix = 5, iy = 6;"
    scope: dict = {"ROOT": pyroot}
    exec(cint.translate(f"void m() {{ {declared} {line} }}"), scope)
    scope["m"]()
    assert capsys.readouterr().out == LINES[line]
