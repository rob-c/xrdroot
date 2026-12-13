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
void eve7_paths()
{
   REveManager::Create();

   for (int rk = 0; rk < 2; rk++)
      for (int duo = 0; duo < 2; duo++) {
         printf("=== rk %d duo %d\n", rk, duo);
         auto a = trk(1, 2, 1, .5, rule(rk, duo), "free");
         say(a);
         a = trk(-1, .2, .1, .05, rule(rk, duo), "soft");
         say(a);
         a = trk(0, 2, 1, .5, rule(rk, duo), "neutral");
         a->AddPathMark(REvePathMarkD(REvePathMarkD::kReference, REveVectorD(20, 10, 6), REveVectorD(1, 2, 0), 1));
         say(a);
         a = trk(1, 2, 1, .5, rule(rk, duo), "ref");
         a->AddPathMark(REvePathMarkD(REvePathMarkD::kReference, REveVectorD(50, 18, 10), REveVectorD(2, .5, .5), 1));
         say(a);
         a = trk(1, 2, 1, .5, rule(rk, duo), "cluster");
         a->AddPathMark(REvePathMarkD(REvePathMarkD::kCluster2D, REveVectorD(40, 21, 10), REveVectorD(1, 0, 0),
                                      REveVectorD(0, 0, 1), 1));
         say(a);
         a = trk(1, 2, 1, .5, rule(rk, duo), "cluster missed");
         a->AddPathMark(REvePathMarkD(REvePathMarkD::kCluster2D, REveVectorD(-40, 21, 10), REveVectorD(1, 0, 0),
                                      REveVectorD(0, 0, 1), 1));
         say(a);
         auto r = rule(rk, duo);
         trk(1, 2, 1, .5, r, "before")->MakeTrack();
         a = trk(1, 2, 1, .5, r, "cluster after");
         a->AddPathMark(REvePathMarkD(REvePathMarkD::kCluster2D, REveVectorD(40, 21, 10), REveVectorD(1, 0, 0),
                                      REveVectorD(0, 0, 1), 1));
         say(a);
         a = trk(1, 2, 1, .5, rule(rk, duo), "segment");
         a->AddPathMark(REvePathMarkD(REvePathMarkD::kLineSegment, REveVectorD(50, 18, 0), REveVectorD(0, 0, 30),
                                      REveVectorD(0, 0, 30), 1));
         say(a);
         a = trk(1, 2, 1, .5, rule(rk, duo), "segment short");
         a->AddPathMark(REvePathMarkD(REvePathMarkD::kLineSegment, REveVectorD(50, 18, 0), REveVectorD(0, 0, 1),
                                      REveVectorD(0, 0, 3), 1));
         say(a);
         a = trk(1, 2, 1, .5, rule(rk, duo), "segment slanted");
         a->AddPathMark(REvePathMarkD(REvePathMarkD::kLineSegment, REveVectorD(50, 18, 0), REveVectorD(0, 0, 1),
                                      REveVectorD(5, 20, 30), 1));
         say(a);
         a = trk(0, 2, 1, .5, rule(rk, duo), "neutral segment");
         a->AddPathMark(REvePathMarkD(REvePathMarkD::kLineSegment, REveVectorD(50, 18, 0), REveVectorD(0, 0, 1),
                                      REveVectorD(0, 0, 3), 1));
         say(a);
         a = trk(0, 2, 1, .5, rule(rk, duo), "neutral segment 2");
         a->AddPathMark(REvePathMarkD(REvePathMarkD::kLineSegment, REveVectorD(50, 18, 0), REveVectorD(0, 0, 1),
                                      REveVectorD(0, 0, 30), 1));
         say(a);
         a = trk(0, 2, 1, .5, rule(rk, duo), "neutral cluster");
         a->AddPathMark(REvePathMarkD(REvePathMarkD::kCluster2D, REveVectorD(40, 21, 10), REveVectorD(1, 0, 0),
                                      REveVectorD(0, 0, 1), 1));
         say(a);
         a = trk(0, 2, 1, .5, rule(rk, duo), "neutral cluster behind");
         a->AddPathMark(REvePathMarkD(REvePathMarkD::kCluster2D, REveVectorD(-40, 21, 10), REveVectorD(1, 0, 0),
                                      REveVectorD(0, 0, 1), 1));
         say(a);
         a = trk(1, 2, 1, .5, rule(rk, duo), "decay");
         a->AddPathMark(REvePathMarkD(REvePathMarkD::kDecay, REveVectorD(50, 18, 10), REveVectorD(0, 0, 0), 1));
         say(a);
         a = trk(1, 2, 1, .5, rule(rk, duo), "beyond");
         a->AddPathMark(REvePathMarkD(REvePathMarkD::kReference, REveVectorD(500, 18, 0), REveVectorD(2, .5, 0), 1));
         say(a);
         a = trk(1, 2, 1, .5, rule(rk, duo), "odd");
         a->AddPathMark(REvePathMarkD(REvePathMarkD::kReference, REveVectorD(0.0001, 0, 0), REveVectorD(2, .5, 0), 1));
         say(a);
      }
   auto a = trk(1, 1, 1, 1, rule(0, 0), "p");
   a->AddPathMark(REvePathMarkD(REvePathMarkD::kCluster2D, REveVectorD(1.23456789, 2, 1e-7), REveVectorD(4, 5, 6),
                                REveVectorD(7.25, 8, 9), 10));
   a->PrintPathMarks();
}
