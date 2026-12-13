#include <ROOT/REveManager.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REveProjections.hxx>
using namespace ROOT::Experimental;
void eve7_points_projected()
{
   REveManager::Create();
   for (int k = 1; k < 8; k++) {
      auto mng = new REveProjectionManager();
      mng->SetProjection((REveProjection::EPType_e)k);
      auto p = mng->GetProjection();
      for (double D : {0., .01}) {
         p->SetDistortion(D);
         for (auto q : {REveProjection::kPP_Plane, REveProjection::kPP_Distort, REveProjection::kPP_Full}) {
            float x = 10, y = 20, z = 30;
            p->ProjectPoint(x, y, z, 7, q);
            printf("%d %g %d: %.5g %.5g %.5g\n", k, D, q, x, y, z);
         }
      }
   }
}
