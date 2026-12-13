// What ROOT 6.40 tells a page of calorimeter towers: of histograms and of towers given one by one.
#include <ROOT/REveManager.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveCalo.hxx>
#include <ROOT/REveCaloData.hxx>
#include <ROOT/REveRGBAPalette.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REveSelection.hxx>
#include <TH2F.h>
#include <TAxis.h>
#include <cstdio>
#include <set>
using namespace ROOT::Experimental;

TH2F *lego(const char *name, int every)
{
   double eta[11] = {-3, -2, -1.5, -1, -0.5, 0, 0.5, 1, 1.5, 2, 3};
   auto h = new TH2F(name, name, 10, eta, 12, -3.14159265, 3.14159265);
   for (int i = 1; i <= 10; i++)
      for (int j = 1; j <= 12; j++)
         if ((i * 7 + j * 3) % every == 0)
            h->SetBinContent(i, j, 1 + (i * j) % 17);
   return h;
}

void limits(const char *what, REveCaloData *d)
{
   Double_t a, b, c, e;
   d->GetEtaLimits(a, b);
   d->GetPhiLimits(c, e);
   printf("%s: eta %g %g phi %g %g max E %g Et %g, %d slices, empty %d\n", what, a, b, c, e, d->GetMaxVal(false),
          d->GetMaxVal(true), d->GetNSlices(), d->Empty());
}

void view(REveCaloViz *c, const char *what)
{
   printf("%s: eta %g to %g (%g) phi %g to %g (%g) transition %g %g theta %g %g scale %g max %g Et %d abs %d\n", what,
          c->GetEtaMin(), c->GetEtaMax(), c->GetEtaRng(), c->GetPhiMin(), c->GetPhiMax(), c->GetPhiRng(),
          c->GetTransitionEtaForward(), c->GetTransitionEtaBackward(), c->GetTransitionThetaForward(),
          c->GetTransitionThetaBackward(), c->GetValToHeight(), c->GetMaxVal(), c->GetPlotEt(), c->GetScaleAbs());
}

void eve7_towers()
{
   auto m = REveManager::Create();
   auto s = m->GetEventScene();

   auto hist = new REveCaloDataHist();
   hist->AddHistogram(lego("ecal", 4));
   hist->RefSliceInfo(0).Setup("ECAL", 2.5, kBlue);
   hist->AddHistogram(lego("hcal", 5));
   hist->RefSliceInfo(1).Setup("HCAL", 0.1, kRed, 30);
   hist->GetEtaBins()->SetTitleFont(120);
   s->AddElement(hist);
   limits("histograms", hist);

   auto all = new REveCalo3D(hist, "all");
   all->SetBarrelRadius(130);
   all->SetEndCapPos(270);
   all->SetMaxTowerH(300);
   s->AddElement(all);
   view(all, "all");

   auto some = new REveCalo3D(hist, "some");
   some->SetBarrelRadius(100);
   some->SetForwardEndCapPos(200);
   some->SetBackwardEndCapPos(-150);
   some->SetEta(-1.2, 1.8);
   some->SetPhiWithRng(0.5, 1.2);
   some->SetPlotEt(false);
   some->SetMaxValAbs(20);
   some->SetScaleAbs(true);
   some->SetRnrFrame(true, false);
   some->SetFrameTransparency(40);
   s->AddElement(some);
   view(some, "some");

   auto vec = new REveCaloDataVec(2);
   vec->RefSliceInfo(0).Setup("first", 0.3, kGreen);
   vec->RefSliceInfo(1).Setup("second", 0.1, kOrange);
   float towers[5][6] = {{0, 0.2, 0, 0.3, 5, 2},
                         {-2.2, -2, 1, 1.3, 3, 4},
                         {2.1, 2.4, -2, -1.8, 0.2, 7},
                         {1.4, 1.6, 3, 3.2, 6, 0.05},
                         {-0.3, 0, -0.3, 0, 1, 1}};
   for (auto &t : towers) {
      vec->AddTower(t[0], t[1], t[2], t[3]);
      vec->FillSlice(0, t[4]);
      vec->FillSlice(1, t[5]);
   }
   vec->SetEtaBins(std::make_unique<TAxis>(10, -3, 3));
   vec->SetPhiBins(std::make_unique<TAxis>(8, -3.2, 3.2));
   vec->DataChanged();
   s->AddElement(vec);
   limits("towers", vec);
   auto given = new REveCalo3D(vec, "given");
   given->SetBarrelRadius(50);
   given->SetEndCapPos(120);
   s->AddElement(given);
   view(given, "given");

   auto coloured = new REveCalo3D(vec, "coloured");
   auto palette = new REveRGBAPalette(0, 10);
   coloured->SetPalette(palette);
   coloured->SetValueIsColor(true);
   coloured->SetBarrelRadius(50);
   coloured->SetEndCapPos(120);
   s->AddElement(coloured);

   std::vector<REveCalo2D *> flat;
   for (auto kind : {REveProjection::kPT_RPhi, REveProjection::kPT_RhoZ})
      for (REveCaloViz *c : {(REveCaloViz *)all, (REveCaloViz *)some, (REveCaloViz *)given}) {
         auto into = m->SpawnNewScene(Form("%s %d", c->GetCName(), kind));
         auto mng = new REveProjectionManager(kind);
         into->AddElement(mng);
         flat.push_back((REveCalo2D *)mng->ImportElements(c, into));
         view(flat.back(), flat.back()->GetCName());
      }
   m->Show();

   int id = m->GetSelection()->GetElementId();
   all->NewTowerPicked(30, 0, id, false);
   chosen("a tower");
   given->NewTowerPicked(2, 1, id, true);
   chosen("another");
   flat[0]->NewBinPicked(3, 0, id, false);
   chosen("a bin around");
   flat[3]->NewBinPicked(3, 0, id, false);
   chosen("a bin along");
   flat[3]->NewBinPicked(-3, 1, id, false);
   chosen("a bin along, below");
   std::set<int> parts{30, 31 + (1 << 24)};
   printf("%s|\n", hist->GetHighlightTooltip(parts).c_str());
   std::set<int> none, many;
   for (int i : {30, 31, 37, 41, 45, 66, 70, 74, 78, 111, 114})
      for (int slice : {0, 1})
         many.insert(i + (slice << 24));
   m->GetSelection()->NewElementPicked(hist->GetElementId(), false, true, many);
   chosen("many");
   std::set<int> rest{0, 1, 2, 3, 4, (1 << 24) + 3, (1 << 24) + 4};
   m->GetSelection()->NewElementPicked(vec->GetElementId(), false, true, rest);
   chosen("of the towers");
   m->GetSelection()->NewElementPicked(hist->GetElementId(), false, true, none);
   chosen("none");
   printf("%s|\n", hist->GetHighlightTooltip(none).c_str());

   hist->SetSliceThreshold(0, 8);
   hist->SetSliceColor(1, kCyan);
   hist->SetSliceTransparency(1, 60);
   printf("%g %d %d\n", hist->GetSliceThreshold(0), hist->GetSliceColor(1), hist->GetSliceTransparency(1));
   hist->DataChanged();
   for (auto f : flat)
      f->AssertCellIdCache();
   view(all, "all");
   m->GetSelection()->NewElementPicked(hist->GetElementId(), false, true, many);
   chosen("many over a threshold");
   REveCaloData::CellData_t cell;
   REveCaloData::CellId_t which(2, 1, 0.5);
   vec->GetCellData(which, cell);
   printf("%g %g %g %g %g %g | %g %g %g %g %d\n", cell.EtaMin(), cell.EtaMax(), cell.PhiMin(), cell.PhiMax(),
          cell.Value(false), cell.Value(true), cell.Eta(), cell.Phi(), cell.Theta(), cell.ThetaDelta(),
          cell.IsUpperRho());
   REveCaloData::vCellId_t found;
   vec->GetCellList(0, 6, 0, 6.3, found);
   for (auto &c : found)
      printf("(%d %d %g)", c.fTower, c.fSlice, c.fFraction);
   printf("\n");
}
