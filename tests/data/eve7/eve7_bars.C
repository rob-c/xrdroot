#include <ROOT/REveManager.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveCalo.hxx>
#include <ROOT/REveCaloData.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REveSelection.hxx>
#include <TH2F.h>
#include <set>
using namespace ROOT::Experimental;
void one(double before, double after, bool changed, bool et)
{
   auto m = ROOT::Experimental::gEve;
   auto h = new TH2F("h", "h", 2, -1, 1, 3, -3, 3);
   auto g = new TH2F("g", "g", 2, -1, 1, 3, -3, 3);
   int n = 1;
   for (int i = 1; i < 3; i++)
      for (int j = 1; j < 4; j++) {
         h->SetBinContent(i, j, n);
         g->SetBinContent(i, j, 10 * n);
         n++;
      }
   auto d = new REveCaloDataHist();
   d->AddHistogram(h);
   d->RefSliceInfo(0).Setup("H", before, 2);
   d->AddHistogram(g);
   d->RefSliceInfo(1).Setup("G", 0, 2);
   auto s = m->SpawnNewScene("s");
   s->AddElement(d);
   auto c = new REveCalo3D(d);
   c->SetBarrelRadius(100);
   c->SetEndCapPos(200);
   c->SetPlotEt(et);
   s->AddElement(c);
   std::vector<REveCalo2D *> flat;
   for (auto kind : {REveProjection::kPT_RPhi, REveProjection::kPT_RhoZ}) {
      auto p = new REveProjectionManager(kind);
      s->AddElement(p);
      flat.push_back((REveCalo2D *)p->ImportElements(c, s));
      flat.back()->SetPlotEt(et);
   }
   for (auto f : flat)
      f->AssertCellIdCache();
   printf("== before %g after %g changed %d et %d: 3D %d RPhi %d RhoZ %d\n", before, after, changed, et,
          c->GetElementId(), flat[0]->GetElementId(), flat[1]->GetElementId());
   std::set<int> all, few;
   for (int j = 1; j < 4; j++)
      for (int i = 1; i < 3; i++) {
         all.insert(i + 4 * j);
         all.insert(i + 4 * j + (1 << 24));
      }
   few.insert(5);
   few.insert(6);
   few.insert(14);
   m->GetSelection()->NewElementPicked(d->GetElementId(), false, true, all);
   chosen("all");
   m->GetSelection()->NewElementPicked(d->GetElementId(), false, true, few);
   chosen("few");
   d->SetSliceThreshold(0, after);
   if (changed)
      d->DataChanged();
   if (changed < 2)
      for (auto f : flat)
         f->AssertCellIdCache();
   m->GetSelection()->NewElementPicked(d->GetElementId(), false, true, all);
   chosen("all after");
   m->GetSelection()->NewElementPicked(d->GetElementId(), false, true, few);
   chosen("few after");
}
void eve7_bars()
{
   REveManager::Create();
   one(0, 0, 0, 1);
   one(2.5, 2.5, 0, 1);
   one(10, 10, 0, 1);
   one(0, 2.5, 0, 1);
   one(0, 2.5, 1, 1);
   one(0, 10, 1, 1);
   one(0, 10, 2, 1);
   one(0, 0, 0, 0);
}
