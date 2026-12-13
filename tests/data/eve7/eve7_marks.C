#include <ROOT/REveManager.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveTrack.hxx>
#include <ROOT/REveTrackPropagator.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REvePathMark.hxx>
#include <ROOT/REveVSDStructs.hxx>
using namespace ROOT::Experimental;
REveTrack *trk(int charge, double px, double py, double pz, REveTrackPropagator *rule, const char *name)
{
   auto r = new REveRecTrackD();
   r->fP.Set(px, py, pz);
   r->fSign = charge;
   auto t = new REveTrack(r, rule);
   t->SetName(name);
   return t;
}
REveTrackPropagator *rule(bool rk, bool duo, double b = -2)
{
   auto p = new REveTrackPropagator("r");
   if (duo)
      p->SetMagFieldObj(new REveMagFieldDuo(60, 3.5, -2.0));
   else
      p->SetMagField(0.1, 0, b);
   p->SetMaxR(200);
   p->SetMaxZ(250);
   if (rk)
      p->SetStepper(REveTrackPropagator::kRungeKutta);
   return p;
}
void say(REveTrack *t)
{
   t->MakeTrack();
   auto e = t->GetEndMomentum();
   printf("%s: %d points mark %d end %.5f %.5f %.5f len %.4f\n", t->GetCName(), t->GetSize(), t->GetLastPMIdx(), e.fX,
          e.fY, e.fZ, t->CalculateLineLength());
   for (int i = 0; i < t->GetSize(); i++) {
      auto v = t->RefPoint(i);
      printf("   %.4f %.4f %.4f\n", v.fX, v.fY, v.fZ);
   }
}
void eve7_marks()
{
   REveManager::Create();
   for (int c : {1, -1})
      for (int k = 0; k < 4; k++) {
         auto r = rule(0, 0);
         auto b = trk(1, 2, 1, .5, r, "first");
         if (k)
            b->AddPathMark(REvePathMarkD(k == 1 ? REvePathMarkD::kDecay : REvePathMarkD::kReference,
                                         REveVectorD(90, 70, 25), REveVectorD(2, 1, .5), 4));
         if (k < 3)
            say(b);
         auto h = trk(c, 2, 1, .5, r, "hits");
         h->AddPathMark(REvePathMarkD(REvePathMarkD::kCluster2D, REveVectorD(40, 21, 10), REveVectorD(1, 0, 0),
                                      REveVectorD(0, 0, 1), 1));
         say(h);
         h = trk(c, 2, 1, .5, r, "hits2");
         h->AddPathMark(REvePathMarkD(REvePathMarkD::kCluster2D, REveVectorD(40, 21, 10), REveVectorD(1, 0, 0),
                                      REveVectorD(0, 0, 1), 1));
         h->AddPathMark(REvePathMarkD(REvePathMarkD::kLineSegment, REveVectorD(80, 30, 5), REveVectorD(0, 0, 1),
                                      REveVectorD(0, 0, 30), 2));
         say(h);
      }
}
