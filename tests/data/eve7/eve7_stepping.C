#include <ROOT/REveManager.hxx>
#include <ROOT/REveTrack.hxx>
#include <ROOT/REveTrackPropagator.hxx>
#include <ROOT/REveVSDStructs.hxx>
using namespace ROOT::Experimental;
void one(double p, double b, double step, double ang, double delta)
{
   auto r = new REveTrackPropagator("r");
   r->SetMagField(0, 0, b);
   r->SetMaxR(400);
   r->SetMaxZ(400);
   r->SetMaxStep(step);
   r->SetMaxAng(ang);
   r->SetDelta(delta);
   r->SetStepper(REveTrackPropagator::kRungeKutta);
   auto m = new REveRecTrackD();
   m->fP.Set(p, 0, 0);
   m->fSign = 1;
   auto t = new REveTrack(m, r);
   t->MakeTrack();
   auto e = t->GetEndMomentum();
   printf("p %g b %g step %g ang %g delta %g: n %d", p, b, step, ang, delta, t->GetSize());
   for (int i = 1; i < 5 && i < t->GetSize(); i++) {
      auto v = t->RefPoint(i);
      printf(" (%.5f %.5f)", v.fX, v.fY);
   }
   puts("");
}
void eve7_stepping()
{
   REveManager::Create();
   for (double p : {.02, .05, .1, .15, .2, .22, .25, .3, .35, .4, .5, .6, .8, 1., 2.})
      one(p, -2, 20, 45, .1);
   one(.2, -2, 10, 45, .1);
   one(.2, -2, 20, 10, .1);
   one(.2, -2, 20, 45, 1);
   one(.2, -2, 40, 45, .1);
   one(.2, -1, 20, 45, .1);
   one(1, -1, 40, 45, .1);
   one(1, -2, 5, 45, .1);
   one(.2, -2, 20, 5, .1);
   one(.02, -2, 20, 5, .1);
   one(.2, -2, 20, 45, 50);
   one(.2, 0.003, 20, 45, .1);
   one(1, -.0000000001, 20, 45, .1);
}
