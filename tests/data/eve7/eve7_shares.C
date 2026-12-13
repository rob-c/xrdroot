#include <ROOT/REveManager.hxx>
#include <ROOT/REveCalo.hxx>
#include <ROOT/REveCaloData.hxx>
using namespace ROOT::Experimental;
void cel(REveCaloData *d, double e, double er, double p, double pr)
{
   REveCaloData::vCellId_t f;
   d->GetCellList(e, er, p, pr, f);
   printf("eta %g %g phi %g %g:", e, er, p, pr);
   for (auto &c : f)
      printf(" (%d %d %.5f)", c.fTower, c.fSlice, c.fFraction);
   puts("");
}
void eve7_shares()
{
   REveManager::Create();
   auto v = new REveCaloDataVec(1);
   v->RefSliceInfo(0).Setup("a", 0.1, 2);
   v->AddTower(0, 1, 0, 1);
   v->FillSlice(0, 5);
   v->DataChanged();
   for (double w : {2., 1., .5})
      for (double e : {-1., -.5, 0., .25, .5, .75, 1., 1.5})
         cel(v, e, w, .5, 2);
   for (double w : {2., 1., .5})
      for (double e : {-1., -.5, 0., .25, .5, .75, 1., 1.5})
         cel(v, .5, 2, e, w);
   cel(v, .25, .5, .25, .5);
   cel(v, .5, 1, .5, 1);
   cel(v, .5, 1.0001, .5, .9999);
   cel(v, .5, 1, .5 + 2 * TMath::Pi(), 1);
   cel(v, .5, 1, .5 - 2 * TMath::Pi(), 1);
   cel(v, .5, 1, 0, 2 * TMath::Pi());
   cel(v, .5, 1, 3, 2 * TMath::Pi());
   for (double p : {-6.5, -6., -3.3, 3., 4., 6., 7.}) {
      auto u = new REveCaloDataVec(1);
      u->RefSliceInfo(0).Setup("a", 0.1, 2);
      u->AddTower(0, 1, p, p + .5);
      u->FillSlice(0, 5);
      u->DataChanged();
      printf("tower %g ", p);
      cel(u, .5, 1, 0, 2 * TMath::Pi());
      printf("   ");
      cel(u, .5, 1, 3, 1);
      printf("   ");
      cel(u, .5, 1, -3, 1);
      u->SetWrapTwoPi(false);
      printf("   no wrap ");
      cel(u, .5, 1, 0, 2 * TMath::Pi());
      printf("   no wrap ");
      cel(u, .5, 1, 3, 1);
   }
}