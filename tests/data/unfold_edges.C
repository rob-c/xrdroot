// Writes the numbers and the messages of the unfolding classes' rarer paths, which
// tests/test_pyroot_unfold.py checks:
//     root -b -q -l unfold_edges.C > unfold-edges-6.40.txt
// with a ROOT 6.40.04 configured with unfold=ON. Every message goes to stdout, with its level.
#include "TDOMParser.h"
#include "TError.h"
#include "TFile.h"
#include "TGraph.h"
#include "TH2D.h"
#include "TMath.h"
#include "TObjString.h"
#include "TRandom3.h"
#include "TSpline.h"
#include "TSystem.h"
#include "TUnfoldBinningXML.h"
#include "TUnfoldDensity.h"
#include "TUnfoldIterativeEM.h"
#include "TVectorD.h"
#include "TXMLDocument.h"
#include <iostream>
#include <sstream>

void say(int level, bool, const char *where, const char *what)
{
   if (!strstr(where, "operator[]")) // which says where in memory the array is
      printf("[%d] %s: %s\n", level, where, what);
}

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


void schemes()
{
   printf("== schemes\n");
   TUnfoldBinning tree("tree"), *a = tree.AddBinning("a"), *flat = tree.AddBinning("flat", 3, "one;two");
   double edges[] = {0., 1., 4., 9.};
   a->AddAxis("p", 3, edges, kTRUE, kTRUE);
   a->AddAxis("q", 4, -1., 1., kFALSE, kTRUE);
   printf("%d\n", tree.AddBinning(a) == nullptr);
   printf("%d %s\n", tree.GetParentNode() == nullptr, tree.GetChildNode()->GetName());
   printf("%g %g\n", a->GetDistributionAverageBinSize(7, kTRUE, kTRUE), a->GetDistributionAverageBinSize(0, kTRUE, kTRUE));
   const TVectorD *bins = a->GetDistributionBinning(0);
   printf("%d %g %g\n", bins->GetNrows(), (*bins)[0], (*bins)[3]);
   printf("%s %d %d\n", flat->GetUnconnectedBinName(1)->GetString().Data(), flat->GetUnconnectedBinName(2) == nullptr, a->GetUnconnectedBinName(0) == nullptr);
   printf("%g %g %g\n", a->GetGlobalFactor(), tree.GetBinSize(flat->GetStartBin()), a->GetDistributionBinCenter(1, 2));
   double x[] = {2., 0.1};
   printf("%d\n", a->GetGlobalBinNumber(x));
   a->GetGlobalBinNumber(x, nullptr);
   int given[4];
   a->DecodeAxisSteering("p[CN];q[B];*[N];bad", "CNBU", given);
   printf("%d %d %d %d\n", given[0], given[1], given[2], given[3]);
   int *map = a->CreateEmptyBinMap();
   tree.SetBinMapEntry(map, 2, 5);
   tree.SetBinMapEntry(map, 99, 5);
   for (int i = 0; i < tree.GetEndBin(); i++) printf(" %d", map[i]);
   printf("\n");
   for (int i = 0; i < tree.GetEndBin(); i++) map[i] = -1;
   int next = a->FillBinMap1D(map, "q[C]", 10);
   printf("next %d:", next);
   for (int i = 0; i < tree.GetEndBin(); i++) printf(" %d", map[i]);
   printf("\n");
   printf("next %d\n", a->FillBinMap1D(map, "p[U]", 10));
   for (int i = a->GetStartBin(); i < a->GetEndBin(); i += 3) {
      int previous, following;
      double before, after;
      for (int axis = 0; axis < 3; axis++) {
         int found = a->GetBinNeighbours(i, axis, &previous, &before, &following, &after, kTRUE);
         printf(" %d/%d: %d %d %g %d %g", i, axis, found, previous, before, following, after);
      }
      printf("\n");
   }
   int under = -5, over = -5;
   flat->GetBinUnderflowOverflowStatus(flat->GetStartBin(), &under, &over);
   printf("%d %d\n", under, over);
   flat->SetBinFactorFunction(2., nullptr);
   printf("%g %g %d %d\n", flat->GetBinFactor(flat->GetStartBin()), flat->GetBinFactor(flat->GetStartBin() + 2), flat->IsBinFactorGlobal(), a->IsBinFactorGlobal());
   TH1 *h = tree.CreateHistogram("h", kTRUE, nullptr, nullptr, "p");
   printf("%s %d\n", h->ClassName(), h->GetNbinsX());
   TUnfoldBinning cube("cube");
   cube.AddAxis("x", 2, 0., 2., kTRUE, kTRUE);
   cube.AddAxis("y", 3, 0., 3., kFALSE, kTRUE);
   cube.AddAxis("z", 2, -1., 1., kTRUE, kFALSE);
   for (const char *steering : {(const char *)nullptr, "x[C]", "x[C];y[C]", "z[UO]", "x[C0]", "*[C]"}) {
      TH1 *made = cube.CreateHistogram("made", kTRUE, nullptr, nullptr, steering);
      printf("%s %d %d %d '%s' '%s' '%s'\n", made->ClassName(), made->GetNbinsX(), made->GetNbinsY(), made->GetNbinsZ(), made->GetXaxis()->GetTitle(), made->GetYaxis()->GetTitle(), made->GetZaxis()->GetTitle());
      TH2D *pair = cube.CreateErrorMatrixHistogram("pair", kTRUE, nullptr, nullptr, steering);
      printf("%d '%s' '%s'\n", pair->GetNbinsX(), pair->GetTitle(), pair->GetXaxis()->GetTitle());
      delete made;
      delete pair;
   }
   TH1D one("one", "one", 48, 0.5, 48.5);
   for (int i = 1; i <= 48; i++) { one.SetBinContent(i, i); one.SetBinError(i, 0.1 * i); }
   TH3 *space = (TH3 *)cube.ExtractHistogram("space", &one);
   printf("%g %g %g %g\n", space->GetBinContent(0, 1, 1), space->GetBinContent(3, 4, 2), space->GetBinError(1, 1, 1), space->GetSumOfWeights());
   TFile file("edges.root", "RECREATE");
   tree.Write();
   file.Close();
   TFile again("edges.root");
   TUnfoldBinning *read = nullptr;
   again.GetObject("tree", read);
   read->PrintStream(std::cout, 0, 1);
   printf("%d %s\n", read->GetEndBin(), read->FindNode("flat")->GetParentNode()->GetName());
}

void documents()
{
   printf("== documents\n");
   const char *text = "<TUnfoldBinning>\n<BinningNode name=\"main\" firstbin=\"1\" factor=\"2\">\n"
      "<Binfactorlist length=\"5\">1 2 3</Binfactorlist>\n<Axis name=\"x\" lowEdge=\"-1\">\n"
      "<Bin repeat=\"0\" width=\"0.5\"/><Bin width=\"2\"/>\n</Axis>\n"
      "<BinningNode name=\"inner\" firstbin=\"3\">\n<Binfactorlist length=\"3\">1 2</Binfactorlist>\n"
      "<Bins nbin=\"3\"><BinLabel index=\"0\" name=\"p\"/><BinLabel index=\"9\" name=\"r\"/></Bins>\n</BinningNode>\n"
      "</BinningNode>\n</TUnfoldBinning>\n";
   TDOMParser parser;
   printf("parsed %d\n", parser.ParseBuffer(text, strlen(text)));
   TUnfoldBinningXML *found = TUnfoldBinningXML::ImportXML(parser.GetXMLDocument(), "main");
   found->PrintStream(std::cout, 0, 1);
   printf("%d\n", found->ExportXML("edges.xml"));
   TUnfoldBinningXML::WriteDTD("edges.dtd");
   Long_t id, flags, time;
   Long64_t size;
   for (const char *name : {"edges.xml", "edges.dtd"}) {
      gSystem->GetPathInfo(name, &id, &size, &flags, &time);
      printf("%s %lld\n", name, size);
   }
}

void refused(Toy &toy)
{
   printf("== refused\n");
   TUnfoldSys u(toy.response, TUnfold::kHistMapOutputHoriz, TUnfold::kRegModeCurvature, TUnfold::kEConstraintNone);
   printf("%d\n", u.RegularizeBins(1, 1, 8, TUnfold::kRegModeMixed));
   printf("%d %d %d\n", u.RegularizeSize(77), u.RegularizeDerivative(1, 99), u.RegularizeCurvature(1, 2, 99));
   printf("%d %d\n", u.RegularizeBins(5, 1, 6, TUnfold::kRegModeDerivative), u.RegularizeBins2D(5, 1, 5, 3, 3, TUnfold::kRegModeSize));
   u.SetEpsMatrix(7.);
   printf("%g\n", u.GetEpsMatrix());
   u.AddSysError(toy.shape, "twice", TUnfold::kHistMapOutputHoriz, TUnfoldSys::kSysErrModeShift);
   u.AddSysError(toy.shape, "twice", TUnfold::kHistMapOutputHoriz, TUnfoldSys::kSysErrModeRelative);
   TH2D *same = (TH2D *)toy.response->Clone("same"), *none = (TH2D *)toy.response->Clone("none");
   none->Reset();
   u.AddSysError(same, "same", TUnfold::kHistMapOutputHoriz, TUnfoldSys::kSysErrModeMatrix);
   u.AddSysError(none, "relative", TUnfold::kHistMapOutputHoriz, TUnfoldSys::kSysErrModeRelative);
   u.SubtractBackground(toy.background, "bg", 1., 0.05);
   u.SubtractBackground(toy.background, "bg", 1., 0.05);
   printf("%d\n", u.SetInput(toy.data));
   printf("%.10g %d\n", u.DoUnfold(0.), u.GetNdf());
   u.DoUnfold(0.1);
   TH1D x("x", "x", 8, 0, 8);
   u.GetDeltaSysSource(&x, "twice"); show("twice", &x);
   printf("%d %d\n", u.GetDeltaSysTau(&x), u.GetDeltaSysBackgroundScale(&x, "nobody"));
   TH2D xx("xx", "xx", 8, 0, 8, 8, 0, 8);
   u.GetEmatrixSysTau(&xx); printf("%g\n", xx.GetSumOfWeights());
   u.GetEmatrixSysSource(&xx, "nobody"); printf("%g\n", xx.GetSumOfWeights());
   int half[10] = {-1, 1, 1, 2, 2, 3, 3, 4, 4, -1};
   TH1D four("four", "four", 4, 0, 4);
   u.GetRhoItotal(&four, half); show("joined", &four);
}

void inputs(Toy &toy)
{
   printf("== inputs\n");
   TUnfoldSys u(toy.response, TUnfold::kHistMapOutputHoriz, TUnfold::kRegModeSize);
   TH1D *empty = (TH1D *)toy.data->Clone("empty");
   empty->Reset();
   printf("%d\n", u.SetInput(empty));
   TH1D *holes = (TH1D *)toy.data->Clone("holes");
   for (int i = 1; i <= 14; i++)
      if (i % 3 == 0 || i < 4) holes->SetBinError(i, 0.);
   printf("%d\n", u.SetInput(holes, 1.));
   printf("%.10g %.10g\n", u.DoUnfold(0.01), u.GetChi2A());
   printf("%d\n", u.SetInput(holes, 1., 0.3));
   printf("%.10g %.10g %d\n", u.DoUnfold(0.01), u.GetChi2A(), u.GetNdf());
   TH2D given("given", "given", 14, 0, 14, 14, 0, 14), weights("weights", "weights", 14, 0, 14, 14, 0, 14);
   for (int i = 1; i <= 14; i++)
      for (int j = 1; j <= 14; j++) {
         double here = toy.data->GetBinError(i) * toy.data->GetBinError(j);
         given.SetBinContent(i, j, i == j ? here : abs(i - j) == 1 ? 0.2 * here : 0.);
         weights.SetBinContent(i, j, i == j ? 1. / here : 0.);
      }
   printf("%d\n", u.SetInput(toy.data, 1., 0., &given));
   printf("%.10g %.10g\n", u.DoUnfold(0.01), u.GetChi2A());
   printf("%d\n", u.SetInput(toy.data, 1., 0., &given, &weights));
   printf("%.10g %.10g\n", u.DoUnfold(0.01), u.GetChi2A());
   for (int i = 1; i <= 14; i++)
      for (int j = 1; j <= 14; j++)
         given.SetBinContent(i, j, toy.data->GetBinError(i) * toy.data->GetBinError(j) * (i == j ? 1. : (i + j) % 2 ? 0. : 1.));
   printf("%d\n", u.SetInput(toy.data, 1., 0., &given));
   printf("%d\n", u.DoUnfold(0.01) > -2.);
   TH1D x("x", "x", 8, 0, 8);
   TH2D xx("xx", "xx", 8, 0, 8, 8, 0, 8);
   u.GetEmatrix(&xx);
   u.GetRhoI(&x, nullptr, &xx);
}

void shapes(Toy &toy)
{
   printf("== shapes\n");
   TH2D *turned = new TH2D("turned", "turned", 14, 0, 14, 8, 0, 8), *bare = new TH2D("bare", "bare", 8, 0, 8, 14, 0, 14);
   TH2D *wide = new TH2D("wide", "wide", 8, 0, 8, 5, 0, 14);
   for (int i = 0; i <= 9; i++)
      for (int j = 0; j <= 15; j++) {
         turned->SetBinContent(j, i, toy.response->GetBinContent(i, j));
         if (i != 0 && i != 9 && i != 3) bare->SetBinContent(i, j, toy.response->GetBinContent(i, j));
         wide->Fill(i - 0.5, j - 0.5, toy.response->GetBinContent(i, j));
      }
   TUnfold a(turned, TUnfold::kHistMapOutputVert), b(bare, TUnfold::kHistMapOutputHoriz), c(wide, TUnfold::kHistMapOutputHoriz);
   printf("%d %d %d\n", a.GetNpar(), b.GetNpar(), c.GetNpar());
   a.SetInput(toy.data);
   printf("%.10g\n", a.DoUnfold(0.02));
   b.SetInput(toy.data);
   printf("%.10g\n", b.DoUnfold(0.02));
   TUnfoldDensity d(bare, TUnfold::kHistMapOutputHoriz);
   d.SetInput(toy.data);
   d.DoUnfold(0.01);
   show("without bins", d.GetOutput("without"));
   TUnfoldIterativeEM e(turned, TUnfold::kHistMapOutputVert);
   e.SetInput(toy.data, 1.);
   e.DoUnfold(4);
   printf("%.10g\n", e.GetDeviance());
   e.DoUnfold(2);
   printf("%.10g\n", e.GetDeviance());
}

void steered(Toy &toy)
{
   printf("== steered\n");
   TUnfoldBinning truth("truth"), seen("seen"), small("small", 2);
   TUnfoldBinning *signal = truth.AddBinning("signal");
   signal->AddAxis("t", 6, 0., 6., kTRUE, kFALSE);
   TUnfoldBinning *other = truth.AddBinning("other", 3);
   seen.AddBinning("main")->AddAxis("m", 14, 0., 14., kFALSE, kFALSE);
   const TUnfold::ERegMode modes[] = {TUnfold::kRegModeSize, TUnfold::kRegModeDerivative, TUnfold::kRegModeCurvature};
   for (TUnfold::ERegMode mode : modes)
      for (const char *steering : {(const char *)nullptr, "*[UOB]", "t[B]", "t[N]", "t[p]", "t[b]", "t"}) {
         TUnfoldDensity u(toy.response, TUnfold::kHistMapOutputHoriz, mode, TUnfold::kEConstraintNone,
                          TUnfoldDensity::kDensityModeBinWidth, &truth, &seen, nullptr, steering);
         show("conditions", u.GetL("L"));
      }
   TUnfoldDensity u(toy.response, TUnfold::kHistMapOutputHoriz, TUnfold::kRegModeNone, TUnfold::kEConstraintNone,
                    TUnfoldDensity::kDensityModeNone, &truth, &seen);
   u.RegularizeSize(1);
   u.RegularizeDerivative(2, 3);
   show("flat", u.GetL("flat"));
   u.SetInput(toy.data);
   u.DoUnfold(0.);
   TH1D x("x", "x", 8, 0, 8);
   TH1D y("y", "y", 14, 0, 14);
   TH2D xx("xx", "xx", 8, 0, 8, 8, 0, 8);
   TUnfoldDensity(toy.response, TUnfold::kHistMapOutputHoriz, TUnfold::kRegModeNone, TUnfold::kEConstraintNone,
                  TUnfoldDensity::kDensityModeNone, signal, &small);
   TGraph *curve = nullptr;
   TSpline *lx = nullptr;
   u.RegularizeDistribution(TUnfold::kRegModeSize, TUnfoldDensity::kDensityModeNone, "signal", nullptr);
   printf("%d", u.ScanTau(5, 1.E-3, 1.E-1, nullptr, TUnfoldDensity::kEScanTauRhoAvg, nullptr, nullptr, &curve, &lx));
   printf(" %.9g\n", u.GetTau());
   printf("%d", u.ScanLcurve(9, 1.E-3, 1.E-1, nullptr, &lx));
   printf(" %.9g\n", u.GetTau());
}

// Uneven bins round a circle, with the rarer overloads and arguments.
void others(Toy &toy)
{
   printf("== others\n");
   double edges[] = {0., 1., 1.5, 3., 5., 8.};
   TUnfoldBinning truth("truth"), seen("seen"), empty("empty");
   TUnfoldBinning *ring = truth.AddBinning("ring");
   ring->AddAxis("phi", 5, edges, kFALSE, kFALSE);
   truth.AddBinning("rest", 3);
   seen.AddAxis("m", 14, 0., 14., kFALSE, kFALSE);
   for (TUnfold::ERegMode mode : {TUnfold::kRegModeDerivative, TUnfold::kRegModeCurvature})
      for (const char *steering : {"phi[p]", "phi[pU]", "phi[B]", "phi[pB]"}) {
         TUnfoldDensity d(toy.response, TUnfold::kHistMapOutputHoriz, mode, TUnfold::kEConstraintNone,
                          TUnfoldDensity::kDensityModeBinWidth, &truth, &seen, nullptr, steering);
         show("ring", d.GetL("L", "conditions", kFALSE));
      }
   TUnfoldDensity u(toy.response, TUnfold::kHistMapOutputHoriz, TUnfold::kRegModeMixed, TUnfold::kEConstraintArea,
                    TUnfoldDensity::kDensityModeNone, &truth, &seen);
   u.RegularizeSize(1);
   u.RegularizeSize(2);
   u.AddSysError(toy.response, "same", TUnfold::kHistMapOutputHoriz, TUnfoldSys::kSysErrModeMatrix);
   u.AddSysError(toy.shape, "shape", TUnfold::kHistMapOutputHoriz, TUnfoldSys::kSysErrModeMatrix);
   TH2D still("still", "still", 8, 0, 8, 14, 0, 14);
   u.AddSysError(&still, "still", TUnfold::kHistMapOutputHoriz, TUnfoldSys::kSysErrModeShift);
   u.SetInput(toy.data);
   u.SubtractBackground(toy.background, "first", 0.5, 0.1);
   u.SubtractBackground(toy.background, "second", 0.25, 0.2);
   u.DoUnfold(0.02);
   TH1D x("x", "x", 10, 0, 10), y("y", "y", 14, 0, 14);
   TH2D xx("xx", "xx", 10, 0, 10, 10, 0, 10), yy("yy", "yy", 14, 0, 14, 14, 0, 14);
   TH2D yx("yx", "yx", 14, 0, 14, 10, 0, 10), xy("xy", "xy", 10, 0, 10, 14, 0, 14), lx("lx", "lx", 10, 0, 10, 2, 0, 2);
   TUnfoldSys &sys = u;
   TUnfold &base = u;
   base.GetOutput(&x);
   show("output", &x);
   base.GetBias(&x);
   show("bias", &x);
   base.GetFoldedOutput(&y);
   show("folded", &y);
   base.GetInput(&y);
   show("input", &y);
   sys.GetRhoItotal(&x);
   show("rho", &x);
   sys.GetDeltaSysSource(&x, "shape");
   show("shift", &x);
   sys.GetDeltaSysBackgroundScale(&x, "first");
   show("scale", &x);
   sys.GetDeltaSysTau(&x);
   show("tau", &x);
   sys.GetEmatrixTotal(&xx);
   show("total", &xx);
   sys.GetEmatrixSysUncorr(&xx);
   show("uncorrelated", &xx);
   base.GetRhoIJ(&xx);
   show("rhoij", &xx);
   base.GetProbabilityMatrix(&xy, TUnfold::kHistMapOutputHoriz);
   show("horizontal", &xy);
   base.GetProbabilityMatrix(&yx, TUnfold::kHistMapOutputVert);
   show("vertical", &yx);
   base.GetL(&lx);
   show("conditions", &lx);
   base.GetInputInverseEmatrix(nullptr);
   base.GetInputInverseEmatrix(&yy);
   show("weight", &yy);
   int bins[] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15};
   sys.GetBackground(&y, "second", bins);
   show("second", &y);
   show("with", u.GetFoldedOutput("with", nullptr, nullptr, nullptr, kTRUE, kTRUE));
   show("migrations", TUnfoldBinning::CreateHistogramOfMigrations(&truth, &seen, "m", kTRUE, kTRUE, "a title"));
   show("nothing", empty.ExtractHistogram("nothing", &y));
   TGraph *risk = nullptr;
   printf("%d %d\n", u.ScanSURE(1, 0., 0., &risk), risk == nullptr);

   TH2 *inverse = nullptr;
   show("correlated", u.GetRhoItotal("correlated", nullptr, "ring", nullptr, kTRUE, &inverse));
   show("inverse", inverse);

   TUnfoldIterativeEM e(toy.response, TUnfold::kHistMapOutputHoriz, &truth, &seen);
   e.SetInput(toy.data);
   e.SubtractBackground(toy.background, "first", 0.5);
   e.DoUnfold(2, toy.data, 1.1);
   show("em", e.GetOutput("em"));
   show("em folded", e.GetFoldedOutput("emf", nullptr, nullptr, nullptr, kTRUE, kTRUE));

   std::stringstream bare;
   printf("%d\n", TUnfoldBinningXML::ExportXML(truth, bare, kFALSE, kFALSE, 2));
   printf("%s", bare.str().c_str());
   const char *other = "<?xml version='1.0'?><Other/>";
   TDOMParser parser;
   parser.SetValidate(kFALSE);
   parser.ParseBuffer(other, strlen(other));
   printf("%d\n", TUnfoldBinningXML::ImportXML(parser.GetXMLDocument(), nullptr) == nullptr);
}

void unfold_edges()
{
   SetErrorHandler(say);
   TH1::AddDirectory(kFALSE);
   Toy toy;
   schemes();
   documents();
   refused(toy);
   inputs(toy);
   shapes(toy);
   steered(toy);
   others(toy);
}
