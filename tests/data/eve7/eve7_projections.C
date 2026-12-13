#include <ROOT/REveManager.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REveProjections.hxx>
using namespace ROOT::Experimental;
void eve7_projections()
{
   REveManager::Create();
   float pts[][3] = {{100, 50, 200}, {-400, 20, 30}, {10, -500, -600}, {0, -3, 700}, {-5, -1, -2}, {0, 0, 0}};
   for (int k = 1; k < 8; k++) {
      auto mng = new REveProjectionManager();
      mng->SetProjection((REveProjection::EPType_e)k);
      auto p = mng->GetProjection();
      printf("KIND %d %s mgr [%s] geo %d step %g sub %d 2d %d disp %d dist %g fixr %g fixz %g past %g %g pre %d\n", k,
             p->GetName(), mng->GetCName(), p->GetGeoMode(), p->GetMaxTrackStep(), p->HasSeveralSubSpaces(), p->Is2D(),
             p->GetDisplaceOrigin(), p->GetDistortion(), p->GetFixR(), p->GetFixZ(), p->GetPastFixRFac(),
             p->GetPastFixZFac(), p->GetUsePreScale());
      auto show = [&](const char *w) {
         printf("%s", w);
         for (auto &q : pts) {
            REveVector v(q[0], q[1], q[2]);
            p->ProjectVector(v, 7);
            printf(" %.6g,%.6g,%.6g", v.fX, v.fY, v.fZ);
         }
         puts("");
      };
      show("plain");
      p->SetDistortion(0.002);
      show("dist");
      p->SetPastFixRFac(0.5);
      p->SetPastFixZFac(-0.5);
      show("past");
      REveVector c(10, 20, 30);
      p->SetCenter(c);
      show("center");
      p->SetDisplaceOrigin(true);
      show("displ");
      p->SetDisplaceOrigin(false);
      REveVector c0;
      p->SetCenter(c0);
      p->AddPreScaleEntry(0, 0, 4);
      p->AddPreScaleEntry(0, 45, 1);
      p->AddPreScaleEntry(0, 310, .5);
      p->AddPreScaleEntry(1, 100, 3);
      p->AddPreScaleEntry(1, 300, 1);
      if (k != 7 || 1)
         p->AddPreScaleEntry(2, 20, 2);
      p->SetUsePreScale(true);
      show("pre");
      p->ChangePreScaleEntry(0, 1, 2);
      show("pre2");
      p->SetDistortion(0);
      show("preonly");
   }
}
