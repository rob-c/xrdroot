// Writes the numbers tests/test_pyroot_unfold.py checks xrdroot's TUnfold classes by:
//     root -b -q -l unfold_reference.C > unfold-6.40.txt
// with a ROOT 6.40.04 configured with unfold=ON. The same macro is what xrdroot runs.
#include "TDOMParser.h"
#include "TF1.h"
#include "TGraph.h"
#include "TH2D.h"
#include "TMath.h"
#include "TRandom3.h"
#include "TSortedList.h"
#include "TSpline.h"
#include "TUnfoldBinningXML.h"
#include "TUnfoldDensity.h"
#include "TUnfoldIterativeEM.h"
#include "TVectorD.h"
#include "TXMLDocument.h"
#include "TSVDUnfold.h"
#include <iostream>

// Every bin of a histogram, with what it is called.
void show(const char *what, const TH1 *h)
{
   if (!h) {
      printf("%s null\n", what);
      return;
   }
   printf("%s '%s' '%s' %d %d\n", what, h->GetName(), h->GetTitle(), h->GetNbinsX(), h->GetNbinsY());
   for (int j = 0; j <= (h->GetDimension() > 1 ? h->GetNbinsY() + 1 : 0); j++) {
      for (int i = 0; i <= h->GetNbinsX() + 1; i++)
         printf(" %.12g", h->GetBinContent(i, j));
      printf("\n");
   }
   if (h->GetDimension() == 1) {
      for (int i = 0; i <= h->GetNbinsX() + 1; i++)
         printf(" %.12g", h->GetBinError(i));
      printf("\n");
   }
}

void show(const char *what, const TGraph *g)
{
   printf("%s '%s' %d\n", what, g->GetTitle(), g->GetN());
   for (int i = 0; i < g->GetN(); i++)
      printf(" %.12g %.12g", g->GetX()[i], g->GetY()[i]);
   printf("\n");
}

// A detector of 14 bins smearing a truth of 8, with its data, background and a varied response.
struct Toy {
   TH2D *response, *shape;
   TH1D *data, *background;
   Toy()
   {
      TRandom3 r(7);
      response = new TH2D("response", "response;truth;seen", 8, 0, 8, 14, 0, 14);
      data = new TH1D("data", "data", 14, 0, 14);
      background = new TH1D("background", "background", 14, 0, 14);
      response->Sumw2();
      data->Sumw2();
      background->Sumw2();
      for (int i = 0; i < 4000; i++) {
         double t = r.Uniform(-0.3, 8.3);
         double m = t * 1.75 + r.Gaus(0, 0.9);
         response->Fill(t, r.Rndm() < 0.85 ? m : -1, 1. + 0.2 * (i % 3));
      }
      for (int i = 0; i < 2000; i++)
         data->Fill((8.6 * TMath::Power(r.Rndm(), 0.8) - 0.3) * 1.75 + r.Gaus(0, 0.9));
      for (int i = 0; i < 200; i++)
         background->Fill(r.Uniform(0, 14));
      shape = (TH2D *)response->Clone("shape");
      for (int i = 0; i <= 9; i++)
         for (int j = 0; j <= 15; j++)
            shape->SetBinContent(i, j, response->GetBinContent(i, j) * (1 + 0.02 * (i - j * 0.5)));
   }
};

void plain(Toy &toy)
{
   printf("== plain\n");
   TUnfoldSys u(toy.response, TUnfold::kHistMapOutputHoriz, TUnfold::kRegModeNone, TUnfold::kEConstraintNone);
   printf("version %s\n", TUnfold::GetTUnfoldVersion());
   printf("regularised %d %d %d\n", u.RegularizeSize(2, 1.5), u.RegularizeDerivative(2, 3), u.RegularizeCurvature(3, 4, 5, 1., 2.));
   printf("regularised %d %d\n", u.RegularizeBins(1, 1, 8, TUnfold::kRegModeCurvature), u.RegularizeBins2D(1, 1, 4, 4, 2, TUnfold::kRegModeDerivative));
   TH1D bias("bias", "bias", 8, 0, 8);
   for (int i = 1; i <= 8; i++)
      bias.SetBinContent(i, 100. + i);
   u.SetBias(&bias);
   u.SetConstraint(TUnfold::kEConstraintArea);
   u.SetEpsMatrix(1.E-12);
   printf("eps %g\n", u.GetEpsMatrix());
   u.SubtractBackground(toy.background, "bg", 0.9, 0.1);
   u.AddSysError(toy.shape, "shape", TUnfold::kHistMapOutputHoriz, TUnfoldSys::kSysErrModeMatrix);
   u.SetTauError(0.01);
   int code = u.SetInput(toy.data, 0.4);
   double rho = u.DoUnfold(0.05);
   printf("unfolded %d %.12g %d %d %d\n", code, rho, u.GetNdf(), u.GetNpar(), u.GetNr());
   printf("quality %.12g %.12g %.12g %.12g %.12g\n", u.GetTau(), u.GetChi2A(), u.GetChi2L(), u.GetRhoMax(), u.GetRhoAvg());
   printf("lcurve %.12g %.12g %.12g %.12g %.12g\n", u.GetLcurveX(), u.GetLcurveY(), u.GetDF(), u.GetSURE(), u.GetChi2Sys());
   TH1D x("x", "x", 8, 0, 8), y("y", "y", 14, 0, 14), four("four", "four", 4, 0, 4);
   TH2D xx("xx", "xx", 8, 0, 8, 8, 0, 8), yy("yy", "yy", 14, 0, 14, 14, 0, 14), xy("xy", "xy", 8, 0, 8, 14, 0, 14);
   TH2D l("l", "l", 8, 0, 8, u.GetNr(), 0, u.GetNr()), small("small", "small", 4, 0, 4, 4, 0, 4);
   int map[10] = {0, 1, 1, 2, 2, 3, 3, 4, 4, -1};
   u.GetOutput(&x); show("output", &x);
   u.GetOutput(&four, map); show("output joined", &four);
   u.GetNormalisationVector(&x); show("normalisation", &x);
   u.GetBias(&x); show("bias", &x);
   u.GetFoldedOutput(&y); show("folded", &y);
   u.GetInput(&y); show("input", &y);
   int same[16]; // which ROOT's GetBackground reads without asking whether it was given
   for (int i = 0; i < 16; i++)
      same[i] = i;
   u.GetBackground(&y, nullptr, same); show("background", &y);
   u.GetBackground(&y, "bg", same, 1, kFALSE); show("background added", &y);
   u.GetProbabilityMatrix(&xy, TUnfold::kHistMapOutputHoriz); show("probability", &xy);
   u.GetInputInverseEmatrix(&yy); show("inverse", &yy);
   u.GetL(&l); show("conditions", &l);
   u.GetLsquared(&xx); show("squared", &xx);
   u.GetEmatrix(&xx); show("errors", &xx);
   u.GetEmatrix(&small, map); show("errors joined", &small);
   u.GetRhoIJ(&xx); show("correlations", &xx);
   printf("largest %.12g\n", u.GetRhoI(&x, nullptr, &xx)); show("global", &x); show("global inverse", &xx);
   u.GetRhoI(&four, map); show("global joined", &four);
   u.GetEmatrixSysBackgroundUncorr(&xx, "bg"); show("background uncorrelated", &xx);
   u.GetEmatrixSysBackgroundScale(&xx, "bg"); show("background scale", &xx);
   printf("shift %d\n", u.GetDeltaSysBackgroundScale(&x, "bg")); show("background shift", &x);
   u.GetEmatrixSysUncorr(&xx); show("uncorrelated", &xx);
   u.GetEmatrixSysSource(&xx, "shape"); show("source", &xx);
   u.GetEmatrixSysTau(&xx, nullptr, kFALSE); show("source and tau", &xx);
   printf("shift %d\n", u.GetDeltaSysSource(&x, "shape")); show("source shift", &x);
   printf("shift %d\n", u.GetDeltaSysTau(&x)); show("tau shift", &x);
   u.GetEmatrixInput(&xx); show("input errors", &xx);
   u.GetEmatrixTotal(&xx); show("total errors", &xx);
   u.GetRhoItotal(&x, nullptr, &xx); show("total global", &x); show("total inverse", &xx);
   printf("sources %d %d\n", u.GetBgrSources()->GetEntries(), u.GetSysSources()->GetEntries());
   printf("again %.12g\n", u.DoUnfold(0.02, toy.data, 1.));
   u.GetOutput(&x); show("again", &x);
}

void scans(Toy &toy)
{
   printf("== scans\n");
   TUnfoldSys u(toy.response, TUnfold::kHistMapOutputHoriz, TUnfold::kRegModeSize);
   printf("input %d\n", u.SetInput(toy.data));
   TGraph *curve = nullptr, *g1 = nullptr, *g2 = nullptr, *g3 = nullptr;
   TSpline *x = nullptr, *y = nullptr, *c = nullptr;
   printf("best %d", u.ScanLcurve(12, 0., 0., &curve, &x, &y, &c));
   printf(" %.10g\n", u.GetTau());
   show("curve", curve);
   printf("splines %.10g %.10g\n", x->Eval(-3.), y->Eval(-3.));
   printf("best %d", u.ScanLcurve(6, 1.E-4, 1.E-1, &curve));
   printf(" %.10g\n", u.GetTau());
   show("curve", curve);
   printf("best %d", u.ScanSURE(8, 0., 0., &g1, &g2, &g3));
   printf(" %.10g\n", u.GetTau());
   show("sure", g1); show("freedom", g2); show("deviance", g3);
   printf("best %d", u.ScanSURE(5, 1.E-3, 1.E-1, &g1));
   printf(" %.10g\n", u.GetTau());
   show("sure", g1);
}

void density(Toy &toy)
{
   printf("== density\n");
   TUnfoldBinning truth("truth"), seen("seen");
   TUnfoldBinning *signal = truth.AddBinning("signal");
   signal->AddAxis("t", 3, 0., 3., kTRUE, kFALSE);
   double edges[] = {0., 1., 3.};
   signal->AddAxis("u", 2, edges, kFALSE, kFALSE);
   TUnfoldBinning *rest = seen.AddBinning("main");
   rest->AddAxis("m", 14, 0., 14., kFALSE, kFALSE);
   for (int mode = 0; mode < 4; mode++) {
      TUnfoldDensity u(toy.response, TUnfold::kHistMapOutputHoriz, TUnfold::kRegModeCurvature, TUnfold::kEConstraintArea,
                       (TUnfoldDensity::EDensityMode)mode, &truth, &seen, "signal", "*[ub]");
      printf("mode %d rows %d\n", mode, u.GetNr());
      show("conditions", u.GetL("L"));
      if (mode != 3) continue;
      u.RegularizeDistribution(TUnfold::kRegModeDerivative, TUnfoldDensity::kDensityModeBinWidth, "signal", "t[U]");
      printf("with more rows %d\n", u.GetNr());
      printf("input %d\n", u.SetInput(toy.data, 1.));
      u.SubtractBackground(toy.background, "bg", 0.9, 0.1);
      u.AddSysError(toy.shape, "shape", TUnfold::kHistMapOutputHoriz, TUnfoldSys::kSysErrModeMatrix);
      u.SetTauError(0.01);
      TSpline *scan = nullptr, *lx = nullptr, *ly = nullptr;
      TGraph *curve = nullptr;
      int modes[] = {TUnfoldDensity::kEScanTauRhoAvg, TUnfoldDensity::kEScanTauRhoMax, TUnfoldDensity::kEScanTauRhoAvgSys,
                     TUnfoldDensity::kEScanTauRhoMaxSys, TUnfoldDensity::kEScanTauRhoSquareAvg, TUnfoldDensity::kEScanTauRhoSquareAvgSys};
      for (int m : modes) {
         printf("scan %d best %d", m, u.ScanTau(8, 0., 0., &scan, m, "signal", "*[UO]", &curve, &lx, &ly));
         printf(" %.9g %.9g\n", u.GetTau(), scan->Eval(-2.));
      }
      u.DoUnfold(0.02);
      for (int m : modes) printf("variable %.12g\n", u.GetScanVariable(m, "signal", nullptr));
      show("output", u.GetOutput("o", "title"));
      show("output own", u.GetOutput("o2", nullptr, "signal", "u[C]", kTRUE));
      show("output plain", u.GetOutput("o3", nullptr, "signal", nullptr, kFALSE));
      show("bias", u.GetBias("b"));
      show("folded", u.GetFoldedOutput("f", nullptr, nullptr, nullptr, kTRUE, kTRUE));
      show("background", u.GetBackground("bb"));
      show("input", u.GetInput("i"));
      TH2 *inverse = nullptr;
      show("total global", u.GetRhoItotal("r", nullptr, nullptr, nullptr, kTRUE, &inverse));
      show("total inverse", inverse);
      show("global", u.GetRhoIstatbgr("rs"));
      show("source", u.GetDeltaSysSource("shape", "ds"));
      show("scale", u.GetDeltaSysBackgroundScale("bg", "dbs"));
      show("tau", u.GetDeltaSysTau("dt"));
      show("nowhere", u.GetDeltaSysSource("nobody", "dn"));
      show("uncorrelated", u.GetEmatrixSysUncorr("eu"));
      show("background errors", u.GetEmatrixSysBackgroundUncorr("bg", "eb"));
      show("input errors", u.GetEmatrixInput("ei"));
      show("total errors", u.GetEmatrixTotal("et"));
      show("correlations", u.GetRhoIJtotal("rij"));
      show("probability", u.GetProbabilityMatrix("p"));
      show("dxdy", u.GetDXDY("dxdy"));
      show("rows", u.GetLxMinusBias("lx"));
      printf("%s %s %s\n", u.GetInputBinning()->GetName(), u.GetOutputBinning("signal")->GetName(), u.GetLBinning()->GetName());
   }
   TUnfoldDensity own(toy.response, TUnfold::kHistMapOutputHoriz);
   own.SetInput(toy.data);
   own.DoUnfold(0.01);
   show("own axes", own.GetOutput("own"));
   show("own folded", own.GetFoldedOutput("ownf"));
}

void schemes()
{
   printf("== schemes\n");
   TF1 weight("weight", "1+[0]*x", 0., 9.);
   TUnfoldBinning tree("tree");
   TUnfoldBinning *a = tree.AddBinning("a"), *b = tree.AddBinning("b", 3, "one;two;three");
   TUnfoldBinning *c = a->AddBinning("c", 2);
   double edges[] = {0., 1., 4., 9.};
   a->AddAxis("p", 3, edges, kTRUE, kTRUE);
   a->AddAxis("q", 2, -1., 1., kFALSE, kTRUE);
   weight.SetParameter(0, 0.5);
   TUnfoldBinning *d = tree.AddBinning("d");
   d->AddAxis("r", 3, edges, kFALSE, kFALSE);
   d->SetBinFactorFunction(2., &weight);
   tree.PrintStream(std::cout, 0, 1);
   printf("%d %d %d %d\n", tree.GetStartBin(), tree.GetEndBin(), a->GetDistributionNumberOfBins(), a->GetDistributionDimension());
   printf("%s %s %s\n", a->GetNextNode()->GetName(), b->GetPrevNode()->GetName(), c->GetParentNode()->GetName());
   printf("%s %d %d\n", tree.FindNode("c")->GetName(), tree.FindNode("z") == nullptr, a->GetChildNode() == c);
   printf("%s %g %g\n", a->GetDistributionAxisLabel(1).Data(), a->GetDistributionUnderflowBinWidth(0), a->GetDistributionOverflowBinWidth(0));
   printf("%g %g %g\n", a->GetDistributionAverageBinSize(0, kTRUE, kFALSE), a->GetDistributionBinCenter(0, -1), a->GetDistributionBinCenter(0, 3));
   printf("%d %d %d %d\n", a->HasUnderflow(1), a->HasOverflow(1), b->HasUnconnectedBins(), d->IsBinFactorGlobal());
   for (int i = tree.GetStartBin(); i < tree.GetEndBin(); i++) {
      int under = 0, over = 0;
      printf("%d %s %g %g", i, tree.GetBinName(i).Data(), tree.GetBinSize(i), tree.GetBinFactor(i));
      if (i >= a->GetStartBin() && i < a->GetStartBin() + a->GetDistributionNumberOfBins()) {
         a->GetBinUnderflowOverflowStatus(i, &under, &over);
         int prev, next;
         double before, after;
         int found = a->GetBinNeighbours(i, 0, &prev, &before, &next, &after);
         printf(" %d %d: %d %d %g %d %g", under, over, found, prev, before, next, after);
      }
      printf("\n");
   }
   printf("%d %d %d %d\n", a->GetGlobalBinNumber(2., 0.5), a->GetGlobalBinNumber(-2., 5.), a->GetGlobalBinNumber(2., -5.), d->GetGlobalBinNumber(5.));
   printf("%d %d\n", d->GetGlobalBinNumber(0.), d->GetGlobalBinNumber(99.));
   const char *steerings[] = {nullptr, "p[UO]", "p[C]", "q[C];p[U]", "*[UOC]", "q[0]", "p[C0]"};
   for (const char *steering : steerings) {
      int *map = nullptr;
      TH1 *h = a->CreateHistogram("h", kTRUE, &map, nullptr, steering);
      printf("steering %s: %s '%s' %d %d\n", steering ? steering : "-", h->ClassName(), h->GetTitle(), h->GetNbinsX(), h->GetNbinsY());
      for (int i = tree.GetStartBin(); i < tree.GetEndBin(); i++) printf(" %d", map[i]);
      printf("\n");
      TH2D *e = a->CreateErrorMatrixHistogram("e", kTRUE, &map, "errors", steering);
      printf(" errors %d '%s' '%s'\n", e->GetNbinsX(), e->GetTitle(), e->GetXaxis()->GetTitle());
      delete h;
      delete e;
   }
   TH1 *flat = tree.CreateHistogram("flat");
   show("flat", flat);
   printf("%s\n", tree.CreateHistogram("titled", kFALSE, nullptr, "a title")->GetTitle());
   TH2D *migrations = TUnfoldBinning::CreateHistogramOfMigrations(&tree, d, "migrations");
   printf("%s '%s' %d %d\n", migrations->GetName(), migrations->GetTitle(), migrations->GetNbinsX(), migrations->GetNbinsY());
   TH1D global("global", "global", 21, 0.5, 21.5);
   TH2D errors("errors", "errors", 21, 0.5, 21.5, 21, 0.5, 21.5);
   for (int i = 1; i <= 21; i++) {
      global.SetBinContent(i, i * i);
      global.SetBinError(i, i);
      for (int j = 1; j <= 21; j++) errors.SetBinContent(i, j, i == j ? i * i : 0.1 * i * j);
   }
   show("extracted", a->ExtractHistogram("x1", &global));
   show("extracted errors", a->ExtractHistogram("x2", &global, &errors, kTRUE, "q[C]"));
   TAxis axis(3, edges);
   axis.SetName("from");
   axis.SetTitle("axis");
   TUnfoldBinning alone(axis, kTRUE, kFALSE);
   alone.PrintStream(std::cout);
   TUnfoldBinningXML::ExportXML(tree, std::cout, kTRUE, kTRUE, 2);
}

void documents()
{
   printf("== documents\n");
   const char *text = "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"no\"?>\n<!DOCTYPE TUnfoldBinning SYSTEM \"tunfoldbinning.dtd\">\n"
      "<TUnfoldBinning>\n<BinningNode name=\"fine\" firstbin=\"1\" factor=\"2\">\n<Axis name=\"x\" lowEdge=\"-1\">\n"
      "<Bin repeat=\"3\" width=\"0.5\"/><Bin width=\"2\"/><Bin location=\"underflow\" width=\"1\"/><Bin location=\"overflow\" width=\"2\"/>\n</Axis>\n"
      "</BinningNode>\n<BinningNode name=\"coarse\" firstbin=\"7\">\n<Binfactorlist length=\"3\">1 2 3</Binfactorlist>\n"
      "<Bins nbin=\"3\"><BinLabel index=\"0\" name=\"p\"/><BinLabel index=\"2\" name=\"r\"/></Bins>\n</BinningNode>\n</TUnfoldBinning>\n";
   TDOMParser parser;
   printf("parsed %d\n", parser.ParseBuffer(text, strlen(text)));
   TXMLDocument const *document = parser.GetXMLDocument();
   for (const char *name : {"fine", "coarse"}) {
      TUnfoldBinningXML *found = TUnfoldBinningXML::ImportXML(document, name);
      found->PrintStream(std::cout, 0, 1);
      TUnfoldBinningXML::ExportXML(*found, std::cout, kTRUE, kTRUE);
   }
   printf("%d\n", TUnfoldBinningXML::ImportXML(document, "nobody") == nullptr);
   TUnfoldBinningXML::WriteDTD(std::cout);
}

void iterative(Toy &toy)
{
   printf("== iterative\n");
   TUnfoldIterativeEM u(toy.response, TUnfold::kHistMapOutputHoriz);
   printf("input %d\n", u.SetInput(toy.data, 1.));
   u.SubtractBackground(toy.background, "bg", 0.9);
   u.DoUnfold(3);
   printf("%.12g %.12g %.12g\n", u.GetDeviance(), u.GetDF(), u.GetSURE());
   show("output", u.GetOutput("em"));
   show("folded", u.GetFoldedOutput("emf"));
   TGraph *risk = nullptr, *other = nullptr;
   printf("best %d\n", u.ScanSURE(10, &risk, &other));
   show("risk", risk); show("other", other);
}

void svd()
{
   printf("== svd\n");
   TRandom3 r(3);
   TH1D data("sdata", "data", 10, -5, 5), seen("sseen", "seen", 10, -5, 5), truth("struth", "truth", 10, -5, 5);
   TH2D adet("sadet", "response", 10, -5, 5, 10, -5, 5), bcov("sbcov", "cov", 10, -5, 5, 10, -5, 5);
   for (int i = 0; i < 4000; i++) {
      double t = r.Gaus(0.3, 2.), m = t + r.Gaus(-0.2, 0.5);
      adet.Fill(m, t); seen.Fill(m); truth.Fill(t);
   }
   for (int i = 0; i < 1500; i++) data.Fill(r.Gaus(0., 2.1));
   for (int i = 1; i <= 10; i++) bcov.SetBinContent(i, i, data.GetBinError(i) * data.GetBinError(i));
   TSVDUnfold u(&data, &bcov, &seen, &truth, &adet);
   u.SetNormalize(kFALSE);
   TH1D *found = u.Unfold(4);
   show("unfolded", found);
   printf("k %d chi2 %.10g\n", u.GetKReg(), u.ComputeChiSquared(truth, *found));
   show("d", u.GetD()); show("sv", u.GetSV());
   show("xtau", u.GetXtau()); show("xinv", u.GetXinv()); show("bcov", u.GetBCov());
   show("toys", u.GetUnfoldCovMatrix(&bcov, 20, 5));
   show("adet toys", u.GetAdetCovMatrix(20, 5));
   u.SetNormalize(kTRUE);
   show("normalised", u.Unfold(3));
   TSVDUnfold simple(&data, &seen, &truth, &adet);
   show("without covariance", simple.Unfold(5));
}

void unfold_reference()
{
   Toy toy;
   plain(toy);
   scans(toy);
   density(toy);
   schemes();
   documents();
   iterative(toy);
   svd();
}
