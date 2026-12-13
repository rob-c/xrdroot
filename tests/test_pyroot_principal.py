"""``TPrincipal`` and ``TMatrixDSymEigen`` against ROOT 6.40.04, which printed what is below."""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT

#: ``p.Print("msEV")`` of :func:`filled`, and then ``p.Print("m")``.
PRINTED = """\
 Variable #  | Mean Value |   Sigma    | Eigenvalue
-------------+------------+------------+------------
           0 |      5.952 |      3.186 |     0.3434 
           1 |        6.5 |      3.775 |     0.3333 
           2 |      8.667 |      4.657 |     0.3233 

Eigenvector # 0
Vector (3)  is as follows

     |        1  |
------------------
   0 |-0.707107 
   1 |-0.696341 
   2 |0.12292 

Eigenvector # 1
Vector (3)  is as follows

     |        1  |
------------------
   0 |-1.26971e-15 
   1 |-0.173836 
   2 |-0.984775 

Eigenvector # 2
Vector (3)  is as follows

     |        1  |
------------------
   0 |-0.707107 
   1 |0.696341 
   2 |-0.12292 

 Variable #  | Mean Value 
-------------+------------
           0 |      5.952 
           1 |        6.5 
           2 |      8.667 

"""  # noqa: W291 - ROOT ends its lines with a blank
#: Each histogram ``MakeHistograms`` makes of them: class, name, title, the axes' titles, bins,
#: ends, entries, and the contents added up with each one's bin number for a weight.
HISTOGRAMS = """\
TH1F;pca_e;Eigenvalues of Covariance matrix;Eigenvalue;;3;0;3;3;2.9799
TH1F;pca_s;E_{N};N;#sum_{i=1}^{M} (x_{i} - x'_{N,i})^{2};2;1;3;1890;102.634
TH1F;pca_x000;Pattern space, variable 0;x_{0};;2;-6.79132;18.6961;210;548
TH2F;pca_d000;Distance from pattern to feature space, variable 0;|x_{0} - x'_{0,N}|/#sigma_{0};N;2;0;20;630;6300
TH1F;pca_p000;Feature space, variable 0;p_{0};;100;-10.1497;10.1497;210;10818
TH1F;pca_x001;Pattern space, variable 1;x_{1};;2;-8.59967;21.5997;210;525
TH2F;pca_d001;Distance from pattern to feature space, variable 1;|x_{1} - x'_{1,N}|/#sigma_{1};N;2;0;20;630;6300
TH1F;pca_p001;Feature space, variable 1;p_{1};;100;-10;10;210;10821
TH1F;pca_x002;Pattern space, variable 2;x_{2};;2;-9.96187;27.2952;210;546
TH2F;pca_d002;Distance from pattern to feature space, variable 2;|x_{2} - x'_{2,N}|/#sigma_{2};N;2;0;20;630;6300
TH1F;pca_p002;Feature space, variable 2;p_{2};;100;-9.84807;9.84807;210;10819
"""  # noqa: E501 - ROOT's own lines
#: Those of twenty rows of two variables, without the ``N``: a bin for fewer than a hundred.
FEW = """\
TH1F;q_s;E_{N};N;#sum_{i=1}^{M} (x_{i} - x'_{N,i})^{2};1;1;2;80;20.2593
TH1F;q_x000;Pattern space, variable 0;x_{0};;1;-7.18994;18.8899;20;40
TH2F;q_d000;Distance from pattern to feature space, variable 0;|x_{0} - x'_{0,N}|/#sigma_{0};N;1;0;20;40;260
TH1F;q_x001;Pattern space, variable 1;x_{1};;1;-7.67725;20.8773;20;40
TH2F;q_d001;Distance from pattern to feature space, variable 1;|x_{1} - x'_{1,N}|/#sigma_{1};N;1;0;20;40;260
"""  # noqa: E501 - ROOT's own lines
#: The numbers ``MakeCode`` writes of :func:`filled`, in order.
WRITTEN = [
    -0.707107, -1.26971e-15, -0.707107, -0.696341, -0.173836, 0.696341, 0.12292, -0.984775,
    -0.12292, 0.343385, 0.333333, 0.323282, 5.95238, 6.5, 8.66667, 3.18592, 3.77492, 4.65713,
]  # fmt: skip
#: ``TMatrixDSym::EigenVectors`` of the matrix in the last test.
EIGENVALUES = [5.7320508075688785, 2.2679491924311224, 0.99999999999999978]
EIGENVECTORS = [
    -0.78867513459481309, 0.21132486540518725, -0.57735026918962595,
    -0.21132486540518711, 0.78867513459481264, 0.57735026918962595,
    0.57735026918962584, 0.57735026918962584, -0.57735026918962595,
]  # fmt: skip
_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?:e[-+]\d+)?(?![\w.])")


def filled(variables: int = 3, rows: int = 210, option: str = "ND") -> Any:
    """Rows of small whole numbers, one whose pattern takes a while to come round."""
    principal = ROOT.TPrincipal(variables, option)
    for k in range(rows):
        row = [float((k * k * (j + 2) + 5 * j) % (13 + j)) for j in range(variables)]
        principal.AddRow(row)
    principal.MakePrincipals()
    return principal


def assert_as_root_printed(ours: str, roots: str) -> None:
    """The same text but for the numbers, and those the same to the digits printed: a nothing
    of 1e-15 is another nothing where the machine does not fuse."""
    assert _NUMBER.sub("N", ours) == _NUMBER.sub("N", roots)
    found, expected = (np.array(_NUMBER.findall(text), dtype=float) for text in (ours, roots))
    np.testing.assert_allclose(found, expected, rtol=2e-5, atol=1e-12)


def described(histograms: Any) -> str:
    lines = []
    for each in histograms:
        axis = each.GetXaxis()
        total = sum(each.GetBinContent(at) * (at + 1.0) for at in range(each.GetNcells()))
        said = (
            each.ClassName(), each.GetName(), each.GetTitle(), axis.GetTitle(),
            each.GetYaxis().GetTitle(), each.GetNbinsX(), f"{axis.GetXmin():g}",
            f"{axis.GetXmax():g}", f"{each.GetEntries():g}", f"{total:g}",
        )  # fmt: skip
        lines.append(";".join(map(str, said)) + "\n")
    return "".join(lines)


def test_the_tables_and_the_eigenvectors_are_printed_as_root_prints_them(capsys: Any) -> None:
    principal = filled()
    principal.Print("msEV")
    principal.Print("m")
    assert_as_root_printed(capsys.readouterr().out, PRINTED)


def test_the_histograms_are_roots_and_are_made_once(capsys: Any) -> None:
    principal = filled()
    assert principal.GetHistograms() is None
    principal.MakeHistograms()
    assert_as_root_printed(described(principal.GetHistograms()), HISTOGRAMS)
    principal.MakeHistograms("pca", "sz")
    assert len(principal.GetHistograms()) == 11
    assert "Warning in <TPrincipal::MakeHistograms>: Unknown option: z" in capsys.readouterr().err
    few = filled(2, 20, "D")
    few.MakeHistograms("q", "xds")
    assert_as_root_printed(described(few.GetHistograms()), FEW)
    few.Clear()
    few.Clear()  # with no histograms left
    assert len(few.GetHistograms()) == 0 and not ROOT.gDirectory.FindObject("q_s")


def test_only_the_eigenvalues_can_be_drawn_of_rows_that_were_not_kept() -> None:
    principal = filled(option="N")
    principal.MakeHistograms("none", "xps")
    assert principal.GetHistograms() is None
    principal.Test()
    principal.MakeHistograms("only")
    assert [each.GetName() for each in principal.GetHistograms()] == ["only_e"]
    assert principal.GetRow(0) is None and principal.GetUserData().GetNrows() == 0


def test_the_test_draws_what_fewer_components_miss(capsys: Any) -> None:
    canvas = ROOT.TCanvas("principal_test")
    principal = filled()
    principal.Test()
    assert canvas.GetListOfPrimitives().FindObject("pca_s")
    principal.GetHistograms().FindObject("pca_s").SetName("another")
    principal.MakeHistograms = lambda *given: None
    principal.Test()
    said = "Warning in <TPrincipal::Test>: Couldn't get histogram of square residuals"
    assert said in capsys.readouterr().err
    canvas.Close()


def test_a_row_goes_to_its_components_and_back() -> None:
    """ROOT's ``X2P``, ``P2X`` with two components, and ``SumOfSquareResiduals``, which adds."""
    principal = filled()
    row, components, again = principal.GetRow(5), np.zeros(3), np.zeros(3)
    residuals = np.array([0.0, 0.0, 1.0])
    principal.X2P(row, components)
    principal.P2X(components, again, 2)
    principal.SumOfSquareResiduals(row, residuals)
    assert components == pytest.approx([-1.86271087, 0.614159655, -0.377898364], rel=1e-8)
    assert again == pytest.approx([10.1486749, 10.9933546, 4.78366944], rel=1e-8)
    assert residuals == pytest.approx([51.1729025, 9.43641314, 2.75830678], rel=1e-8)


def test_what_it_found_is_handed_out_as_matrices_and_vectors() -> None:
    principal = filled()
    vectors, values = principal.GetEigenVectors(), principal.GetEigenValues()
    covariance = np.array([[principal.GetCovarianceMatrix()(i, j) for j in range(3)]
                           for i in range(3)])  # fmt: skip
    assert np.trace(covariance) == pytest.approx(1.0)
    first = np.array([vectors(i, 0) for i in range(3)])
    assert covariance @ first == pytest.approx(values(0) * first)
    assert principal.GetMeanValues()(1) == pytest.approx(6.5)
    assert principal.GetSigmas()(0) == pytest.approx(3.18592, rel=1e-5)
    assert (principal.GetName(), principal.GetTitle(), principal.IsFolder()) == (
        "principal", "", True,
    )  # fmt: skip


def test_the_rows_kept_have_room_for_a_thousand_and_half_as_many_again() -> None:
    principal = ROOT.TPrincipal(2)
    assert principal.GetUserData().GetNrows() == 2000
    for _ in range(1001):
        principal.AddRow([1.0, 2.0, 99.0])
    assert principal.GetUserData().GetNrows() == 3000
    assert [principal.GetUserData()(at) for at in (2000, 2001, 2002)] == [1.0, 2.0, 0.0]
    assert principal.GetRow(1001) is None
    principal.Clear()
    assert repr(principal) == "<TPrincipal 2 variables, 0 rows>"


def test_the_code_is_written_as_functions_or_as_methods(tmp_path: Any, monkeypatch: Any,
                                                        capsys: Any) -> None:  # fmt: skip
    monkeypatch.chdir(tmp_path)
    principal = filled()
    principal.MakeCode()
    principal.MakeMethods("My")
    assert capsys.readouterr().out == (
        'Writing on file "pca.C" ... done\nWriting on file "MyPCA.cxx" ... done\n'
    )
    functions, methods = (tmp_path / "pca.C").read_text(), (tmp_path / "MyPCA.cxx").read_text()
    numbers = re.findall(r"^  (-?[\d.e-]+)[,}\n]", functions, flags=re.MULTILINE)
    np.testing.assert_allclose(np.array(numbers, dtype=float), WRITTEN, rtol=2e-5, atol=1e-12)
    assert functions.endswith("}\n\n// EOF for pca.C\n")
    for said in (
        "//    void  X2P(Double_t *x, Double_t *p); \n", "#include <Rtypes.h> // needed for",
        "\nstatic Int_t    gNVariables = 3;\n\n", "\nstatic Double_t gSigmaValues[] = {\n",
        "  -0.12292};\n\n// Assignment to eigen", "// The function   void X2P(Double_t *x",
        "\nvoid P2X(Double_t *p, Double_t *x, Int_t nTest) {\n",
    ):  # fmt: skip
        assert said in functions
    for said in (
        "//    void  My::X2P(Double_t *x, Double_t *p); \n", '#include "My.h"\n',
        "\nInt_t    My::gNVariables = 3;\n\n", "\nDouble_t My::gSigmaValues[] = {\n",
        "// The method   void My::X2P(Double_t *x",
        "\nvoid My::P2X(Double_t *p, Double_t *x, Int_t nTest) {\n",
    ):  # fmt: skip
        assert said in methods


def test_the_code_of_unnormalised_components_has_sigmas_of_one(tmp_path: Any) -> None:
    filled(2, 20, "D").MakeCode(tmp_path / "plain.cxx")
    text = (tmp_path / "plain.cxx").read_text()
    assert "gSigmaValues[] = {\n  1,\n  1\n};" in text
    assert "gEigenValues[] = {\n  0.566507,\n  0.433493\n};" in text


def test_a_file_that_cannot_be_written_is_an_error_message(tmp_path: Any, capsys: Any) -> None:
    filled().MakeCode(tmp_path / "missing" / "pca.C")
    said = capsys.readouterr()
    assert "Error in <TPrincipal::MakeRealCode>: couldn't open output file" in said.err
    assert said.out == ""


def test_mistakes_are_said_as_root_says_them(capsys: Any) -> None:
    assert ROOT.TPrincipal().GetName() == ""
    assert capsys.readouterr().err == ""
    assert repr(ROOT.TPrincipal(1)) == "<TPrincipal 1 variables, 0 rows>"
    assert "You can't be serious - nVariables <= 1!!!" in capsys.readouterr().err
    principal = filled()
    principal.Print("q")
    said = capsys.readouterr()
    assert (said.out, said.err) == ("", "Warning in <TPrincipal::Print>: Unknown option 'q'\n")
    with pytest.raises(ValueError, match=r"has 3 variables, and AddRow was given 2"):
        principal.AddRow([1.0, 2.0])


def test_a_symmetric_matrix_s_eigenvectors_point_as_roots_do() -> None:
    """``TMatrixDSymEigen`` of ``{4, 1, -2; 1, 2, 0; -2, 0, 3}``, and the matrix's own method."""
    matrix = ROOT.TMatrixDSym(3)
    for i, row in enumerate(([4.0, 1.0, -2.0], [1.0, 2.0, 0.0], [-2.0, 0.0, 3.0])):
        for j, value in enumerate(row):
            matrix[i, j] = value
    eigen = ROOT.TMatrixDSymEigen(matrix)
    values = ROOT.TVectorD(1)
    vectors = matrix.EigenVectors(values)
    assert [values(at) for at in range(3)] == pytest.approx(EIGENVALUES, abs=1e-14)
    for found in (vectors, eigen.GetEigenVectors()):
        said = [found(i, j) for i in range(3) for j in range(3)]
        assert said == pytest.approx(EIGENVECTORS, abs=1e-14)
    assert eigen.GetEigenValues()(0) == values(0)
