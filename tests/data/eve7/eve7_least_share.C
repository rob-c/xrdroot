#include <ROOT/REveManager.hxx>
#include <ROOT/REveCaloData.hxx>
using namespace ROOT::Experimental;
void eve7_least_share()
{
   REveManager::Create();
   auto v = new REveCaloDataVec(1);
   v->RefSliceInfo(0).Setup("a", 0.1, 2);
   v->AddTower(0, 1, 0, 1);
   v->FillSlice(0, 5);
   v->DataChanged();
   printf("eps %g\n", v->GetEps());
   for (int k = 0; k < 3; k++) {
      v->SetEps(k == 0 ? 1e-5 : k == 1 ? 0.01 : 0);
      for (double d : {.1, .01, 2e-3, 1e-3, 1e-4, 2e-5, 5e-6, 1e-6, 5e-7}) {
         REveCaloData::vCellId_t f, g, h;
         v->GetCellList(2 - d, 2, .5, 2, f);
         v->GetCellList(.5, 2, 2 - d, 2, g);
         v->GetCellList(.5, 2, 2 - d + 2 * TMath::Pi(), 2, h);
         printf("%g %g: %d %d %d %g\n", v->GetEps(), d, (int)f.size(), (int)g.size(), (int)h.size(),
                f.size() ? f[0].fFraction : 0);
      }
   }
}
