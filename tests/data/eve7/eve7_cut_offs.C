#include <ROOT/REveManager.hxx>
#include <ROOT/REveBoxSet.hxx>
#include <ROOT/REveRGBAPalette.hxx>
#include <ROOT/REveRenderData.hxx>
#include <ROOT/REveScene.hxx>
using namespace ROOT::Experimental;
void eve7_cut_offs()
{
   auto m = REveManager::Create();
   for (int lo : {0, 80})
      for (int cols = 0; cols < 2; cols++)
         for (int u = 0; u < 4; u++)
            for (int o = 0; o < 4; o++) {
               auto p = new REveRGBAPalette(0, 130);
               p->SetMin(lo);
               p->SetMax(100);
               p->SetUnderflowAction(u);
               p->SetOverflowAction(o);
               printf("%d %d u%d o%d:", lo, cols, u, o);
               for (int v : {-1, 0, 1, 79, 80, 81, 99, 100, 101, 130, 131}) {
                  auto a = new REveBoxSet("a");
                  a->SetPalette(p);
                  a->Reset(REveBoxSet::kBT_FreeBox, cols, 64);
                  float c[24] = {0};
                  a->AddFreeBox(c);
                  a->DigitValue(v);
                  a->BuildRenderData();
                  auto r = a->GetRenderData();
                  printf(" %d:%d%d", v, r ? r->SizeV() / 24 : -1, (int)p->WithinVisibleRange(v));
               }
               puts("");
            }
}
