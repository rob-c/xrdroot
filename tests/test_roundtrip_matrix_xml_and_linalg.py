"""Tests for real-file round-trip matrix, TXMLEngine, TMatrixDSparse, Polynomial, and TF1.GetX."""

from __future__ import annotations

from pathlib import Path

import numpy as np

import xrdroot.pyroot as ROOT
from xrdroot.cppstd.cells import Cell
from xrdroot.pyroot.core import funcs
from xrdroot.pyroot.linalg import matrixkinds


def test_real_file_round_trip_matrix_across_core_streamer_layouts(tmp_path: Path) -> None:
    root_path = tmp_path / "matrix.root"
    fout = ROOT.TFile.Open(str(root_path), "RECREATE")
    h1 = ROOT.TH1D("h1", "1D", 4, 0.0, 4.0)
    h1.Fill(1.5)
    h2 = ROOT.TH2D("h2", "2D", 2, 0.0, 2.0, 2, 0.0, 2.0)
    h2.Fill(0.5, 1.5)
    h3 = ROOT.TH3D("h3", "3D", 2, 0.0, 2.0, 2, 0.0, 2.0, 2, 0.0, 2.0)
    h3.Fill(0.5, 0.5, 0.5)
    prof = ROOT.TProfile("p1", "prof", 2, 0.0, 2.0)
    prof.Fill(0.5, 4.0)
    gr = ROOT.TGraph(2, np.array([0.0, 1.0]), np.array([2.0, 4.0]))
    gr.SetName("g1")
    named = ROOT.TNamed("nm", "tt")
    for obj in (h1, h2, h3, prof, gr, named):
        obj.Write()
    fout.Close()

    fin = ROOT.TFile.Open(str(root_path), "READ")
    assert (
        fin.Get("h1").GetEntries(),
        fin.Get("h2").GetEntries(),
        fin.Get("h3").GetEntries(),
        fin.Get("p1").GetBinContent(1),
        fin.Get("g1").GetN(),
        fin.Get("nm").GetTitle(),
    ) == (1.0, 1.0, 1.0, 4.0, 2, "tt")
    fin.Close()


def test_tfile_open_xml_dispatch_and_xmlengine_entities(tmp_path: Path) -> None:
    xml_path = tmp_path / "objects.xml"
    xf = ROOT.TFile.Open(str(xml_path), "RECREATE")
    assert xf is not None and xf.cd()
    xf.WriteObject(ROOT.TNamed("item", "val"), "item")
    xf.Close()

    xread = ROOT.TFile.Open(str(xml_path), "READ")
    cell = Cell(None)
    got = xread.GetObject("item", cell)
    got_plain = xread.GetObject("item", object())
    assert (got.GetTitle(), cell.value.GetTitle(), got_plain.GetName()) == ("val", "val", "item")
    xread.Close()
    assert ROOT.TFile.Open(str(tmp_path / "missing.xml"), "READ") is None

    (tmp_path / "inc.xml").write_text("<extra>ok</extra>", encoding="utf-8")
    main_xml = tmp_path / "main.xml"
    main_xml.write_text(
        '<?xml version="1.0"?>\n'
        '<!DOCTYPE root [\n'
        '  <!ENTITY inc SYSTEM "inc.xml">\n'
        '  <!ENTITY absent SYSTEM "no_such.xml">\n'
        ']>\n'
        '<root><!-- note --><a k="v">hello</a><!-- mid -->&inc;</root>\n',
        encoding="utf-8",
    )
    eng = ROOT.TXMLEngine()
    doc = eng.ParseFile(str(main_xml))
    assert doc is not None
    root = eng.DocGetRootElement(doc)
    first_any = eng.GetChild(root, False)
    first_xml = eng.GetChild(root, True)
    next_xml = eng.GetNext(first_xml, True)
    text_node = eng.GetChild(first_xml, False)
    out_cell = Cell("", "string")
    rendered = eng.SaveDocToString(doc, out_cell)
    assert (
        eng.IsCommentNode(first_any),
        eng.IsXmlNode(first_xml),
        eng.GetNodeName(next_xml),
        eng.IsContentNode(text_node),
        eng.GetChild(text_node, True),
        eng.GetNext(next_xml, True),
        "<?xml" in rendered and out_cell.value == rendered,
    ) == (True, True, "extra", True, None, None, True)
    assert (
        eng.ParseFile(str(tmp_path / "does_not_exist.xml")),
        eng.ParseString("<unclosed"),
        eng.ParseString("<ok/>") is not None,
        eng.SaveDocToString(doc) == rendered,
    ) == (None, None, True, True)


def test_tmatrix_sparse_operations_and_dense_elements_and_symmetry(capsys: object) -> None:
    dense = ROOT.TMatrixD(2, 2)
    dense.SetElement(0, 1, 5.0)
    dense.SetElement(1, 0, -2.0)
    from_dense = ROOT.TMatrixDSparse(dense)
    bounds = ROOT.TMatrixDSparse(1, 2, 1, 2)
    assert (
        dense.GetElement(0, 1),
        from_dense == dense,
        from_dense == object(),
        bounds.GetRowLwb(),
        bounds.GetRowUpb(),
        bounds.GetColLwb(),
        bounds.GetColUpb(),
    ) == (5.0, True, False, 1, 2, 1, 2)

    s1 = ROOT.TMatrixDSparse(0, 1, 0, 1, 2, [0, 1], [0, 1], [2.0, 0.0])
    s2 = ROOT.TMatrixDSparse(0, 1, 0, 1, 2, [0, 1], [0, 1], [3.0, 4.0])
    m_mult = ROOT.TMatrixDSparse(s1, ROOT.TMatrixDSparse.kMult, s2)
    m_mt = ROOT.TMatrixDSparse(s1, ROOT.TMatrixDSparse.kMultTranspose, s2)
    m_tm = ROOT.TMatrixDSparse(s1, ROOT.TMatrixDSparse.kTransposeMult, s2)
    m_plus = ROOT.TMatrixDSparse(s1, ROOT.TMatrixDSparse.kPlus, s2)
    m_minus = ROOT.TMatrixDSparse(s1, ROOT.TMatrixDSparse.kMinus, s2)
    m_t = ROOT.TMatrixDSparse(ROOT.TMatrixDSparse.kTransposed, from_dense)
    m_ata = ROOT.TMatrixDSparse(ROOT.TMatrixDSparse.kAtA, s1)
    assert (
        m_mult(0, 0),
        m_mt(0, 0),
        m_tm(0, 0),
        m_plus(0, 0),
        m_minus(0, 0),
        m_t(1, 0),
        m_ata(0, 0),
    ) == (6.0, 6.0, 6.0, 5.0, -1.0, 5.0, 4.0)

    target = ROOT.TMatrixDSparse(2, 2)
    target.Transpose(from_dense)
    assert target(1, 0) == 5.0
    assert matrixkinds._sparse_binary(s1, ROOT.TMatrixDSparse.kMult, dense)[0].shape == (2, 2)

    # Non-symmetric TMatrixDSym emits ROOT's SetMatrixArray error.
    ROOT.TMatrixDSym(2, np.array([1.0, 2.0, 3.0, 4.0]))
    err = capsys.readouterr().err  # type: ignore[attr-defined]
    assert "Matrix is not symmetric after Set" in err


def test_polynomial_analytical_and_numerical_roots_and_tf1_getx() -> None:
    # Linear, quadratic, cubic (numerical fallback), biquadratic, and general quartic.
    lin = ROOT.Math.Polynomial(2.0, -6.0).FindRoots()
    quad = ROOT.Math.Polynomial(1.0, -5.0, 6.0).FindRoots()
    cub = ROOT.Math.Polynomial(1.0, -6.0, 11.0, -6.0).FindRoots()
    biq = ROOT.Math.Polynomial(1.0, 0.0, 0.0, 0.0, -16.0).FindRoots()
    gen = ROOT.Math.Polynomial(5.0, 4.0, 3.0, 2.0, 1.0).FindRoots()
    disc_pos = ROOT.Math.Polynomial(1.0, 0.0, 0.0, 4.0, 1.0).FindRoots()
    real4 = ROOT.Math.Polynomial(1.0, -10.0, 35.0, -50.0, 24.0).FindRoots()
    assert (
        len(lin),
        round(lin[0].real(), 6),
        sorted(round(z.real(), 6) for z in quad),
        sorted(round(z.real(), 5) for z in cub),
        len(biq),
        len(gen),
        len(disc_pos),
        sorted(round(z.real(), 6) for z in real4),
    ) == (1, 3.0, [2.0, 3.0], [1.0, 2.0, 3.0], 4, 4, 4, [1.0, 2.0, 3.0, 4.0])

    # TF1.GetX across default range, logx=True, exact grid hits, no-sign-change fallback, and cap.
    f = ROOT.TF1("fp", "x*x - 4", 0.0, 10.0)
    fl = ROOT.TF1("flog", "log(x)*log(x) - 1", 1e-3, 1e3)
    assert (
        abs(f.GetX(0.0) - 2.0) < 1e-9,
        abs(f.GetX(-4.0, 0.0, 10.0) - 0.0) < 1e-9,
        abs(f.GetX(96.0, 0.0, 10.0) - 10.0) < 1e-9,
        abs(fl.GetX(0.0, 1.0, 1e3, 1e-12, 100, True) - np.e) < 1e-9,
        abs(f.GetX(-100.0, 0.0, 10.0) - 0.0) <= 10.0,
    ) == (True, True, True, True, True)
    assert funcs._bisect_root(lambda x: x - 0.5, 0.0, 1.0, -0.5, 0.0, 1) == 0.5
    assert funcs._bisect_root(lambda x: x - 0.1, 0.0, 1.0, -0.1, 1e-30, 2) > 0.0
    assert funcs._bisect_root(lambda x: x - 1.0, 1.0, 1.0 + 2e-16, -1.0, 0.0, 10) == 1.0
