"""Tests for XML/archive/merger/streamer I/O and TUnfold, GSLMultiFit, TMultiDimFit, VecOps."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any

import numpy as np

import xrdroot.pyroot as ROOT
from xrdroot.pyroot import unfold
from xrdroot.pyroot.core import archive, fitters, mathsmore, reflection, xmlbuffer


def test_tbuffer_xml_round_trips_objects_and_primitives() -> None:
    named = ROOT.TNamed("xml_obj", "xml_title")
    xml_text = xmlbuffer.TBufferXML.ToXML(named)
    restored = xmlbuffer.TBufferXML.FromXML(xml_text)
    restored_any = xmlbuffer.TBufferXML.ConvertFromXMLAny(xml_text)
    assert (restored.GetName(), restored.GetTitle(), restored_any.GetName()) == (
        "xml_obj",
        "xml_title",
        "xml_obj",
    )

    sample = {"n": None, "b": True, "f": False, "i": 7, "x": 2.5, "s": "hi", "v": [1, 2]}
    elem = xmlbuffer._json_to_xml(sample, "Object")
    decoded = xmlbuffer._xml_to_json(elem)
    assert decoded == sample
    assert (
        xmlbuffer.TBufferXML.ConvertFromXML(""),
        xmlbuffer.TBufferXML.ConvertFromXML("<root/>"),
        xmlbuffer.TBufferXML.ConvertFromXML('<Item type="str">abc</Item>'),
    ) == (None, None, "abc")


def test_txml_file_writes_reads_and_handles_missing_paths(tmp_path: Path) -> None:
    xml_path = tmp_path / "out.xml"
    with xmlbuffer.TXMLFile.Open(xml_path, "RECREATE", "demo", 1) as fout:
        fout.SetXmlLayout(3)
        fout.WriteObject(ROOT.TNamed("first", "t1"), "first")
        fout.WriteObjectAny(ROOT.TNamed("second", "t2"), "TNamed", "second")
        assert (fout.IsOpen(), fout.IsZombie(), fout.GetXmlLayout()) == (True, False, 3)

    with xmlbuffer.TXMLFile.Open(xml_path, "READ") as fin:
        keys = [k.GetName() for k in fin.GetListOfKeys()]
        got = fin.Get("first;1")
        assert (keys, got.GetName(), got.GetTitle(), fin.Write()) == (
            ["first", "second"],
            "first",
            "t1",
            0,
        )

    assert (
        xmlbuffer.TXMLFile("", "READ").IsZombie(),
        xmlbuffer.TXMLFile(tmp_path / "missing.xml", "READ").IsZombie(),
    ) == (True, True)
    bare_xml = tmp_path / "bare.xml"
    bare_xml.write_text("<root><XmlKey name=\"empty\"/></root>", encoding="utf-8")
    with xmlbuffer.TXMLFile.Open(bare_xml, "READ") as fbare:
        assert fbare.Get("empty") is None


def test_tarchive_tzipfile_and_tfile_open_hash_member(tmp_path: Path) -> None:
    inner = tmp_path / "inner.root"
    f_inner = ROOT.TFile.Open(str(inner), "RECREATE")
    h = ROOT.TH1D("hzip", "from zip", 4, 0.0, 4.0)
    h.Fill(1.5)
    h.Write()
    f_inner.Close()

    zpath = tmp_path / "bundle.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("sub/", "")
        zf.write(inner, arcname="inner.root")

    ar = archive.TArchiveFile.Open(f"{zpath}#inner.root")
    assert ar is not None
    cur = ar.GetCurrentMember()
    assert cur is not None
    assert (
        ar.GetArchiveName(),
        ar.GetMemberName(),
        ar.GetNumberOfMembers(),
        ar.GetMembers().GetEntries(),
        ar.GetMemberIndex("inner.root"),
        ar.GetMemberIndex("absent"),
        ar.GetMember("absent"),
    ) == (str(zpath), "inner.root", 2, 2, 1, -1, None)
    assert (
        cur.GetName(),
        cur.GetComment(),
        cur.GetPosition() >= 0,
        cur.GetCompressedSize() > 0,
        cur.GetDecompressedSize() > 0,
        cur.GetModTime() > 0,
        cur.IsDirectory(),
    ) == ("inner.root", "", True, True, True, True, False)
    assert (
        ar.GetMemberPosition() == cur.GetFilePosition(),
        ar.GetMemberSize() == cur.GetDecompressedSize(),
        ar.SetCurrentMember("0"),
        ar.SetCurrentMember("999"),
        ar.SetCurrentMember("nope"),
    ) == (True, True, 0, -1, -1)
    ar.Close()

    opened = ROOT.TFile.Open(f"{zpath}#inner.root")
    assert (opened is not None, opened.Get("hzip").GetEntries()) == (True, 1.0)
    opened.Close()


def test_tzipfile_edge_cases_and_invalid_archive_urls(tmp_path: Path) -> None:
    empty_ar = archive.TArchiveFile("none.zip")
    assert (empty_ar.GetMemberPosition(), empty_ar.GetMemberSize()) == (0, 0)
    assert archive.TArchiveFile.Open(str(tmp_path / "missing.zip#a.root")) is None
    assert ROOT.TFile.Open(str(tmp_path / "missing.zip#a.root")) is None

    z_bad = archive.TZIPFile(str(tmp_path / "nope.zip"))
    assert (z_bad.ParseDirectory(), z_bad.OpenArchive(), z_bad.ReadMember()) == (-1, -1, b"")

    zpath = tmp_path / "single.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("note.txt", b"hello")
    with archive.TZIPFile(str(zpath)) as zf_ok:
        assert (zf_ok.GetMemberName(), zf_ok.ReadMember(), zf_ok.ReadMember("note.txt")) == (
            "note.txt",
            b"hello",
            b"hello",
        )
    zf_lazy = archive.TZIPFile(str(zpath))
    assert zf_lazy.ReadMember("note.txt") == b"hello"
    with zf_lazy:
        assert zf_lazy.GetMemberName() == "note.txt"
    zf_lazy.Close()

    z_empty = tmp_path / "empty.zip"
    with zipfile.ZipFile(z_empty, "w"):
        pass
    with archive.TZIPFile(str(z_empty)) as zf_empty:
        assert zf_empty.GetNumberOfMembers() == 0
    assert ROOT.TFile.Open(f"{z_empty}#missing.root") is None


def test_tmemfile_tfilemerger_and_tstreamerinfo_parity(tmp_path: Path) -> None:
    mem = ROOT.TMemFile("mem.root", "RECREATE")
    h = ROOT.TH1D("hm", "hm", 2, 0.0, 2.0)
    h.Fill(0.5)
    h.Write()
    mem.Write()
    written = mem.GetBytesWritten()
    mem.ResetAfterMerge()
    assert (written > 0, mem.GetBytesWritten()) == (True, 0)

    src_path = tmp_path / "src.root"
    dst_path = tmp_path / "dst.root"
    out_path = tmp_path / "merged.root"
    f = ROOT.TFile.Open(str(src_path), "RECREATE")
    ROOT.TH1D("h1", "h1", 2, 0.0, 2.0).Write()
    f.Close()

    merger = ROOT.TFileMerger()
    merger.SetFastMethod(False)
    merger.SetNotrees(True)
    merger.SetMaxOpenedFiles(64)
    copied = merger.Cp(str(src_path), str(dst_path))
    merger.OutputFile(str(out_path))
    merger.AddAdoptFile(str(src_path))
    merged = merger.Merge()
    assert (
        merger.GetFastMethod(),
        merger.GetNotrees(),
        merger.GetMaxOpenedFiles(),
        copied,
        merged,
    ) == (False, True, 64, True, True)

    info1 = reflection.TStreamerInfo("TNamed", (1, 1, ()))
    info2 = reflection.TStreamerInfo("TNamed", (1, 1, ()))
    elem = ("TStreamerBasicType", "x", "", 3, 4, 0, 0, (0,) * 5, "int", ())
    info3 = reflection.TStreamerInfo("TNamed", (1, 1, (elem,)))
    assert (
        info1.BuildCheck(),
        info1.IsBuilt(),
        info1.CompareContent(None, info2),
        info1.CompareContent(None, info3),
        info1.CompareContent(None, object()),
    ) == (True, True, True, False, False)


def test_tunfold_and_tunfold_density_recover_truth_spectrum() -> None:
    response = ROOT.TH2D("resp", "resp", 3, 0.0, 3.0, 3, 0.0, 3.0)
    mat = np.array([[0.8, 0.2, 0.0], [0.1, 0.8, 0.1], [0.0, 0.2, 0.8]])
    for ix in range(3):
        for iy in range(3):
            response.SetBinContent(ix + 1, iy + 1, float(mat[iy, ix]))

    truth = np.array([100.0, 200.0, 50.0])
    measured_vals = mat @ truth
    measured = ROOT.TH1D("meas", "meas", 3, 0.0, 3.0)
    for i, val in enumerate(measured_vals, start=1):
        measured.SetBinContent(i, float(val))
        measured.SetBinError(i, float(np.sqrt(val)))

    unf = unfold.TUnfold(
        response,
        unfold.TUnfold.kHistMapOutputHoriz,
        unfold.TUnfold.kRegModeCurvature,
        unfold.TUnfold.kEConstraintNone,
    )
    unf.SetInput(measured)
    most = unf.DoUnfold(0.0)
    out = ROOT.TH1D("out", "out", 3, 0.0, 3.0)
    unf.GetOutput(out)
    got = np.array([out.GetBinContent(i) for i in range(1, 4)])
    # ROOT 6.40.04 answers 90, 240 and 45: a response's column is what its truth bin's events
    # became, so TUnfold divides by its sum - 0.9, 1.2 and 0.9 here - before it unfolds.
    assert np.allclose(got, truth * mat.sum(axis=0), rtol=1e-4)
    assert most == unf.GetRhoMax() > 0.0  # and DoUnfold returns that, not the chi-squared
    assert (unf.GetNdf(), unf.GetTau(), unf.GetChi2A() < 1e-6) == (0, 0.0, True)

    lcurve = ROOT.TGraph()
    best_idx = unf.ScanLcurve(5, 1e-5, 1e-1, lcurve)
    assert unf.ScanLcurve(3, 1e-4, 1e-2) == 1
    emat = ROOT.TH2D("emat", "emat", 3, 0.0, 3.0, 3, 0.0, 3.0)
    rho = ROOT.TH2D("rho", "rho", 3, 0.0, 3.0, 3, 0.0, 3.0)
    unf.GetEmatrix(emat)  # the totals are TUnfoldSys's, which has systematic errors
    unf.GetRhoIJ(rho)
    assert (
        0 <= best_idx < 5,
        lcurve.GetN(),
        emat.GetBinContent(1, 1) > 0,
        abs(rho.GetBinContent(1, 1) - 1.0) < 1e-9,
        unf.GetChi2L() >= 0.0,
        np.isfinite(unf.GetLcurveX()),
        np.isfinite(unf.GetLcurveY()),
    ) == (True, 5, True, True, True, True, True)


def test_tunfold_binning_regmodes_and_density_helpers() -> None:
    b_empty = unfold.TUnfoldBinning("flat", 4)
    h_flat = b_empty.CreateHistogram("hflat")
    b_axes = unfold.TUnfoldBinning("binned")
    b_axes.AddAxis("pt", 3, 0.0, 30.0)
    h_axes = b_axes.CreateHistogram("haxes")
    assert (
        b_empty.GetDistributionNumberOfBins(),
        b_empty.GetStartBin(),
        b_empty.GetEndBin(),
        h_flat.GetNbinsX(),
        b_axes.GetDistributionNumberOfBins(),
        h_axes.GetNbinsX(),
    ) == (4, 1, 5, 4, 3, 3)

    resp = ROOT.TH2D("r2", "r2", 3, 0.0, 3.0, 3, 0.0, 3.0)
    for i in range(1, 4):
        resp.SetBinContent(i, i, 1.0)
    modes = (
        unfold.TUnfold.kRegModeNone,
        unfold.TUnfold.kRegModeSize,
        unfold.TUnfold.kRegModeDerivative,
        unfold.TUnfold.kRegModeCurvature,
    )
    # How many conditions each puts, as ROOT counts them: none at all are one empty row.
    assert [
        unfold.TUnfold(resp, unfold.TUnfold.kHistMapOutputHoriz, mode).GetNr() for mode in modes
    ] == [1, 3, 2, 1]
    meas = ROOT.TH1D("m2", "m2", 3, 0.0, 3.0)
    for i, v in enumerate((10.0, 20.0, 30.0), start=1):
        meas.SetBinContent(i, v)
    dens = unfold.TUnfoldDensity(
        resp,
        unfold.TUnfold.kHistMapOutputVert,
        unfold.TUnfold.kRegModeSize,
        unfold.TUnfold.kEConstraintArea,
        outputBins=b_axes,
    )
    dens.SetInput(meas, 0.0, 1.0)
    dens.DoUnfold(1e-3)
    h_out = dens.GetOutput("unfolded_name", "title")
    h_em = dens.GetEmatrixTotal("emat_name", "title")
    dens2 = unfold.TUnfoldDensity(resp)
    dens2.SetInput(meas)
    dens2.DoUnfold(0.0)
    h_out2 = dens2.GetOutput("u2")
    h_fill = ROOT.TH1D("hfill", "hfill", 3, 0.0, 3.0)
    e_fill = ROOT.TH2D("efill", "efill", 3, 0.0, 3.0, 3, 0.0, 3.0)
    dens2.GetOutput(h_fill)
    dens2.GetEmatrixTotal(e_fill)
    assert (h_out.GetNbinsX(), h_em.GetNbinsX(), h_out2.GetNbinsX(), h_fill.GetNbinsX()) == (
        3,
        3,
        3,
        3,
    )


def test_gsl_multifit_solves_nonlinear_least_squares() -> None:
    mf = mathsmore.GSLMultiFit("lmsder")
    assert (mf.Iterate(), mf.Type(), mf.Name(), mf.Edm()) == (-1, "lmsder", "lmsder", 0.0)

    xs = np.array([0.0, 1.0, 2.0, 3.0])
    ys = 2.0 * xs + 1.0

    def resid(p: Any) -> np.ndarray[Any, Any]:
        return p[0] * xs + p[1] - ys

    mf.SetFunction(resid, [0.5, 0.5])
    for _ in range(8):
        mf.Iterate()
    assert np.allclose(mf.X(), [2.0, 1.0], atol=1e-5)
    assert (
        mf.TestDelta(1e-3, 1e-3),
        mf.TestGradient(1e-3),
        mf.NCalls() > 0,
        mf.Covar().shape,
        mf.Gradient().shape,
        mf.Edm() < 1e-6,
    ) == (0, 0, True, (2, 2), (2,), True)

    # Rejected downhill step increases damping cleanly.
    mf_bad = mathsmore.GSLMultiFit()
    mf_bad.SetFunction(lambda p: np.array([1.0 + 10.0 * abs(p[0])]), [0.0])
    mf_bad._lam = 1e-12
    assert mf_bad.Iterate() == 0


def test_tmultidimfit_bases_getters_and_virtual_fitter(tmp_path: Path) -> None:
    bases = (
        ROOT.TMultiDimFit.kMonomials,
        ROOT.TMultiDimFit.kChebyshev,
        ROOT.TMultiDimFit.kLegendre,
    )
    for kind in bases:
        mdf = ROOT.TMultiDimFit(2, kind, "v")
        mdf.SetMaxPowers([2, 2])
        mdf.SetMaxFunctions(50)
        mdf.SetMaxStudy(50)
        mdf.SetMaxTerms(5)
        mdf.SetPowerLimit(1.0)
        mdf.SetMinAngle(10.0)
        mdf.SetMaxAngle(10.0)
        mdf.SetMinRelativeError(0.01)
        mdf.MakeHistograms()
        for a in (-1.0, 0.0, 1.0):
            for b in (-1.0, 0.0, 1.0):
                mdf.AddRow([a, b], 1.0 + 2.0 * a + 3.0 * b)
        mdf.AddTestRow([0.5, 0.5], 3.5)
        mdf.FindParameterization()
        mdf.Fit("M")
        mdf.Print("p")
        assert abs(mdf.Eval([0.5, 0.5]) - 3.5) < 1e-6
    assert (
        mdf.GetNVariables(),
        mdf.GetNCoefficients(),
        mdf.GetChi2() < 1e-9,
        mdf.GetRMS() < 1e-9,
        abs(mdf.GetMeanQuantity() - 1.0) < 1e-9,
        float(mdf.GetMaxVariables()[0]),
        float(mdf.GetMinVariables()[0]),
    ) == (2, 5, True, True, True, 1.0, -1.0)
    assert len(mdf.GetPowers()) == 10 and mdf.GetPowerIndex() == [0, 1, 2, 3, 4]
    mdf.MakeMethod(str(tmp_path / "GeneratedMDF"))
    assert (tmp_path / "GeneratedMDF.C").exists()
    empty_mdf = ROOT.TMultiDimFit(2)
    assert (empty_mdf.GetChi2(), empty_mdf.GetRMS(), empty_mdf.GetMeanQuantity()) == (0.0, 0.0, 0.0)


def test_tvirtualfitter_standalone_minuit_and_vecops_helpers() -> None:
    prev_result = fitters.LATEST["result"]
    prev_active = fitters.TVirtualFitter._active
    try:
        fitters.LATEST["result"] = None
        fitters.TVirtualFitter._active = None
        vf = fitters.TVirtualFitter.Fitter(None, 2)
        vf.SetParameter(0, "a", 0.0, 0.2, 0.0, 0.0)
        vf.SetParameter(1, "b", 0.0, 0.2, 0.0, 0.0)
        assert (vf.GetParError(0) > 0, vf.GetCovarianceMatrixElement(0, 0)) == (True, 0.0)

        def fcn(npar: Any, gin: Any, f: Any, par: Any, iflag: Any) -> None:
            del npar, gin, iflag
            f.value = (par[0] - 3.0) ** 2 + (par[1] + 2.0) ** 2

        vf.SetFCN(fcn)
        vf.ExecuteCommand("MIGRAD", [500.0, 0.01], 2)
        fitters.LATEST["result"] = object()
        backcomp = fitters.TVirtualFitter.Fitter(object(), 2)
        fitters.LATEST["result"] = None
        assert (
            fitters.TVirtualFitter.GetFitter() is vf,
            isinstance(backcomp, fitters.TBackCompFitter),
            vf.GetNumberTotalParameters(),
            abs(vf.GetParameter(0) - 3.0) < 1e-3,
            abs(vf.GetParameter(1) + 2.0) < 1e-3,
            vf.GetParError(0) > 0,
            vf.GetCovarianceMatrixElement(0, 0) > 0,
        ) == (True, True, 2, True, True, True, True)
    finally:
        fitters.LATEST["result"] = prev_result
        fitters.TVirtualFitter._active = prev_active

    vec = ROOT.VecOps.RVec["double"]([3.0, 1.0, 2.0, 1.0])
    assert (
        list(ROOT.VecOps.StableSort(vec)),
        list(ROOT.VecOps.Unique(vec)),
        list(ROOT.VecOps.FromRVec(vec)),
        list(ROOT.VecOps.FromRVec([4, 5])),
    ) == ([1.0, 1.0, 2.0, 3.0], [1.0, 2.0, 3.0], [3.0, 1.0, 2.0, 1.0], [4, 5])
