// What ROOT 6.40 tells a page of tracks followed through several fields, and of their projections.
#include <ROOT/REveManager.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveTrack.hxx>
#include <ROOT/REveTrackPropagator.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REvePathMark.hxx>
#include <ROOT/REveVSDStructs.hxx>
#include <TParticle.h>
#include <cstdio>
using namespace ROOT::Experimental;

REveTrack *track(int charge, double px, double py, double pz, double vx, double vy, double vz,
                 REveTrackPropagator *rule, const char *name)
{
   auto measured = new REveRecTrackD();
   measured->fV.Set(vx, vy, vz);
   measured->fP.Set(px, py, pz);
   measured->fSign = charge;
   measured->fLabel = 7;
   measured->fIndex = 3;
   measured->fBeta = 0.9;
   auto t = new REveTrack(measured, rule);
   t->SetName(name);
   t->SetLineColor(kRed);
   return t;
}

void say(REveTrack *t)
{
   auto p = t->GetMomentum(), e = t->GetEndMomentum();
   auto v = t->GetVertex();
   printf("%s: charge %d from %.4f %.4f %.4f with %.4f %.4f %.4f ends with %.4f %.4f %.4f, %d points, mark %d, length "
          "%.3f\n",
          t->GetCName(), t->GetCharge(), v.fX, v.fY, v.fZ, p.fX, p.fY, p.fZ, e.fX, e.fY, e.fZ, t->GetSize(),
          t->GetLastPMIdx(), t->CalculateLineLength());
}

void eve7_tracks()
{
   auto m = REveManager::Create();
   auto s = m->GetEventScene();

   auto helix = new REveTrackPropagator("helix");
   helix->SetMagField(0, 0, -3.8);
   helix->SetMaxR(123);
   helix->SetMaxZ(300);
   helix->SetMaxOrbs(2);
   auto list = new REveTrackList("tracks", helix);
   list->SetMainColor(kMagenta);
   s->AddElement(list);
   list->AddElement(track(1, 1.5, 0.5, 0.3, 0, 0, 0, helix, "plus"));
   list->AddElement(track(-1, 1.5, 0.5, 0.3, 1, 2, 3, helix, "minus"));
   list->AddElement(track(0, 1, -2, 3, 0, 0, 0, helix, "neutral"));
   list->AddElement(track(1, 0.3, 0.1, 0.02, 0, 0, 0, helix, "looper"));
   list->AddElement(track(1, 0.00001, 0, 2, 0, 0, 0, helix, "along"));
   list->AddElement(track(-1, 5, 5, -9, 0, 0, 0, helix, "stiff"));
   list->AddElement(track(1, 1, 0, 0, 500, 0, 0, helix, "outside"));
   list->MakeTracks();
   for (auto &c : list->RefChildren())
      say(dynamic_cast<REveTrack *>(c));
   printf("limits %g %g\n", list->GetLimPt(), list->GetLimP());

   auto marks = new REveTrackPropagator("marks");
   marks->SetMagField(0, 0, -2);
   marks->SetMaxR(200);
   marks->SetMaxZ(250);
   marks->SetFitReferences(true);
   marks->SetFitDaughters(true);
   marks->SetFitDecay(true);
   marks->SetFitCluster2Ds(true);
   marks->SetFitLineSegments(true);
   marks->SetRnrDaughters(true);
   marks->SetRnrReferences(true);
   marks->SetRnrDecay(true);
   marks->SetRnrCluster2Ds(true);
   marks->SetRnrFV(true);
   auto kinked = track(1, 2, 1, 0.5, 0, 0, 0, marks, "kinked");
   kinked->AddPathMark(REvePathMarkD(REvePathMarkD::kReference, REveVectorD(30, 18, 8), REveVectorD(1.9, 1.2, 0.5), 2));
   kinked->AddPathMark(REvePathMarkD(REvePathMarkD::kDaughter, REveVectorD(60, 40, 16), REveVectorD(0.3, 0.1, 0.1), 3));
   kinked->AddPathMark(REvePathMarkD(REvePathMarkD::kDecay, REveVectorD(90, 70, 25), REveVectorD(0, 0, 0), 4));
   kinked->AddPathMark(REvePathMarkD(REvePathMarkD::kDaughter, REveVectorD(5, 3, 1), REveVectorD(0.1, 0, 0), 1));
   kinked->SortPathMarksByTime();
   s->AddElement(kinked);
   kinked->MakeTrack();
   say(kinked);
   kinked->PrintPathMarks();
   auto hits = track(-1, 2, 1, 0.5, 0, 0, 0, marks, "hits");
   hits->AddPathMark(
      REvePathMarkD(REvePathMarkD::kCluster2D, REveVectorD(40, 21, 10), REveVectorD(1, 0, 0), REveVectorD(0, 0, 1), 1));
   hits->AddPathMark(REvePathMarkD(REvePathMarkD::kLineSegment, REveVectorD(80, 30, 5), REveVectorD(0, 0, 1),
                                   REveVectorD(0, 0, 30), 2));
   s->AddElement(hits);
   hits->MakeTrack();
   say(hits);

   auto steps = new REveTrackPropagator("steps");
   steps->SetMagFieldObj(new REveMagFieldDuo(150, 3.5, -2.0));
   steps->SetStepper(REveTrackPropagator::kRungeKutta);
   steps->SetMaxR(300);
   steps->SetMaxZ(600);
   auto r = track(1, 3, 1, 1, 0, 0, 0, steps, "stepped");
   r->SetRnrPoints(true);
   s->AddElement(r);
   r->MakeTrack();
   say(r);

   auto duo = new REveTrackPropagator("duo");
   duo->SetMagFieldObj(new REveMagFieldDuo(150, 3.5, -2.0));
   duo->SetMaxR(300);
   duo->SetMaxZ(600);
   duo->SetMaxAng(30);
   duo->SetDelta(0.5);
   TParticle born(211, 1, 0, 0, 0, 0, 2.5, -1, 1.5, 4, 0.1, 0.2, 0.3, 0);
   auto simulated = new REveTrack(&born, 5, duo);
   simulated->SetStdTitle();
   s->AddElement(simulated);
   simulated->MakeTrack();
   say(simulated);

   for (int mode : {REveTrackPropagator::kPTB_Break, REveTrackPropagator::kPTB_UseFirstPointPos,
                    REveTrackPropagator::kPTB_UseLastPointPos}) {
      helix->SetProjTrackBreaking(mode);
      helix->SetRnrPTBMarkers(mode == REveTrackPropagator::kPTB_Break);
      for (auto kind : {REveProjection::kPT_RhoZ, REveProjection::kPT_RPhi}) {
         auto into = m->SpawnNewScene(Form("projected %d %d", mode, kind));
         auto mng = new REveProjectionManager(kind);
         into->AddElement(mng);
         if (mode)
            mng->GetProjection()->SetDistortion(0.001);
         mng->ImportElements(list, into);
         if (mode)
            continue;
         mng->ImportElements(kinked, into);
         mng->ImportElements(simulated, into);
      }
   }
   list->SelectByPt(0.5, 4);
   list->SetLineWidth(3);
   list->SetLineStyle(2);
   m->Show();
}
