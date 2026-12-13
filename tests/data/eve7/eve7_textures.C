#include <ROOT/REveBoxSet.hxx>
#include <ROOT/REveRenderData.hxx>
#include <ROOT/REveManager.hxx>
#include <ROOT/REveScene.hxx>
using namespace ROOT::Experimental;
void eve7_textures()
{
   REveManager::Create();
   for (auto k : {REveBoxSet::kBT_Instanced, REveBoxSet::kBT_InstancedScaled, REveBoxSet::kBT_InstancedScaledRotated})
      for (int n = 1; n < 14; n++)
         for (int extra : {0, 5}) {
            auto b = new REveBoxSet(Form("k%d n%d+%d", k, n, extra));
            b->Reset(k, true, n + extra);
            float m[16];
            for (int j = 0; j < 16; j++)
               m[j] = j % 5 == 0;
            float v[24];
            for (int j = 0; j < 24; j++)
               v[j] = j;
            for (int i = 0; i < n; i++) {
               if (k == REveBoxSet::kBT_FreeBox)
                  b->AddBox(v);
               else if (k == REveBoxSet::kBT_Instanced)
                  b->AddInstance(1, 2, 3);
               else if (k == REveBoxSet::kBT_InstancedScaled)
                  b->AddInstanceScaled(1, 2, 3, 4, 5, 6);
               else
                  b->AddInstanceMat4(m);
               b->DigitValue(1);
               b->DigitColor(2);
            }
            ROOT::Experimental::gEve->GetEventScene()->AddElement(b);
            b->BuildRenderData();
         }
}
