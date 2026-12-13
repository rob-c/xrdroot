// Tracks made of other tracks and particles, followed one by one and in lists.
#include <ROOT/REveManager.hxx>
#include <ROOT/REvePathMark.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveTrack.hxx>
#include <ROOT/REveTrackPropagator.hxx>
#include <ROOT/REveTrackProjected.hxx>
#include <ROOT/REveVSDStructs.hxx>
#include <TParticle.h>
#include <cstdio>

using namespace ROOT::Experimental;

void told(const char *what, REveTrack *of)
{
   auto v = of->GetVertex(), p = of->GetMomentum();
   printf("%s '%s' label %d index %d status %d pdg %d charge %d, %g %g %g, %g %g %g, %d marks\n", what, of->GetCName(),
          of->GetLabel(), of->GetIndex(), of->GetStatus(), of->GetPdg(), of->GetCharge(), v.fX, v.fY, v.fZ, p.fX, p.fY,
          p.fZ, (int)of->RefPathMarks().size());
   printf("%s\n", of->GetTitle().c_str());
}

void made(REveTrackPropagator *rule)
{
   auto particle = new TParticle(13, 0, 0, 0, 0, 0, 0.3, 0.4, 1.2, 1.31, 1, 2, 3, 0);
   auto track = new REveTrack(particle, 7, rule);
   track->SetStdTitle();
   told("particle", track);
   REveMCTrack simulated;
   simulated.fLabel = 5;
   simulated.fIndex = 6;
   simulated.SetPdgCode(211);
   simulated.SetMomentum(1, 0, 0.5, 1.2);
   simulated.SetProductionVertex(0, 0, 1, 0);
   auto other = new REveTrack(&simulated, rule);
   other->SetStdTitle();
   told("simulated", other);
   REveRecTrack measured;
   measured.fLabel = 8;
   measured.fSign = -1;
   measured.fStatus = 3;
   measured.fV.Set(1, 1, 1);
   measured.fP.Set(0.3, 0.4, 0);
   printf("pt %g\n", measured.Pt());
   auto third = new REveTrack(&measured, rule);
   third->SetName("third");
   third->AddPathMark(REvePathMark(REvePathMark::kReference, REveVector(10, 2, 1), REveVector(0.4, 0.2, 0), 2));
   third->AddPathMark(REvePathMark(REvePathMark::kDaughter, REveVector(5, 2, 1), REveVector(0.1, 0.1, 0), 1));
   third->SortPathMarksByTime();
   third->PrintPathMarks();
   third->SetLineColor(kRed);
   third->SetLineWidth(3);
   auto fourth = new REveTrack(*third);
   fourth->SetStdTitle();
   told("copied", fourth);
   printf("color %d width %d, one rule %d\n", fourth->GetLineColor(), fourth->GetLineWidth(),
          fourth->GetPropagator() == rule);
   fourth->SetPathMarks(*third);
   fourth->SetTrackParams(*track);
   fourth->SetStdTitle();
   told("as the first", fourth);
   fourth->SetIndex(2);
   fourth->SetDpDs(0.25);
   printf("%d %g %d\n", fourth->GetIndex(), fourth->GetDpDs(), fourth->GetLockPoints());
}

void said(REveTrack *track, const char *what)
{
   auto end = track->GetEndMomentum();
   printf("%s: %d points, mark %d, ends %.4f %.4f %.4f\n", what, track->GetSize(), track->GetLastPMIdx(), end.fX,
          end.fY, end.fZ);
}

REveTrack *simple(REveTrackPropagator *rule, const char *name, double px, double py, double pz, int charge = 1)
{
   REveRecTrackD from;
   from.fP.Set(px, py, pz);
   from.fSign = charge;
   auto track = new REveTrack(&from, rule);
   track->SetName(name);
   return track;
}

void fitted()
{
   for (int kind :
        {REvePathMarkD::kReference, REvePathMarkD::kDaughter, REvePathMarkD::kDecay, REvePathMarkD::kCluster2D})
      for (bool fit : {true, false})
         for (double far : {1., 1000.}) {
            auto rule = new REveTrackPropagator("rule");
            rule->SetMagField(2);
            rule->SetFitReferences(fit);
            rule->SetFitDaughters(fit);
            rule->SetFitDecay(fit);
            rule->SetFitCluster2Ds(fit);
            auto track = simple(rule, "marked", 1, 2, 0.5);
            track->AddPathMark(REvePathMarkD((REvePathMarkD::EType_e)kind, REveVectorD(20 * far, 30 * far, 8),
                                             REveVectorD(0, 1, 0), REveVectorD(0, 0, 1), 1));
            track->MakeTrack();
            said(track, Form("%d %d %g", kind, fit, far));
         }
   auto rule = new REveTrackPropagator("rule");
   auto track = simple(rule, "locked", 1, 2, 0.5), child = simple(rule, "child", 1, 0, 0),
        away = simple(rule, "away", 1, 0, 0);
   away->AddPathMark(REvePathMarkD(REvePathMarkD::kReference, REveVectorD(0, 0, 0), REveVectorD(1, 0, 0), 0));
   track->AddElement(child);
   track->SetNextPoint(1, 2, 3);
   track->SetLockPoints(true);
   track->MakeTrack(false);
   said(track, "locked");
   said(child, "not followed");
   track->MakeTrack();
   said(child, "followed");
   away->MakeTrack();
   said(away, "marked where it starts");
}

void lists(REveTrackPropagator *rule)
{
   auto list = new REveTrackList("a list", rule), other = new REveTrackList(rule), bare = new REveTrackList();
   printf("'%s' '%s' '%s' %d %d\n", list->GetCName(), other->GetCName(), bare->GetCName(),
          list->GetPropagator() == rule, bare->GetPropagator() != nullptr);
   for (int i = 1; i < 5; ++i) {
      auto track = simple(rule, Form("t%d", i), 0.5 * i, 0, 2);
      track->SetLabel(10 * i);
      track->SetIndex(i);
      list->AddElement(track);
   }
   try {
      list->AddElement(new REveElement("no track"));
   } catch (std::exception &why) {
      printf("%s\n", why.what());
   }
   list->SetLineColor(kGreen);
   list->SetLineWidth(2);
   list->MakeTracks();
   printf("pt %g to %g of %g, p %g to %g of %g, recurse %d\n", list->GetMinPt(), list->GetMaxPt(), list->GetLimPt(),
          list->GetMinP(), list->GetMaxP(), list->GetLimP(), list->GetRecurse());
   printf("%s %s, %d %d\n", list->FindTrackByLabel(30)->GetCName(), list->FindTrackByIndex(2)->GetCName(),
          list->FindTrackByLabel(31) == nullptr, list->FindTrackByIndex(9) == nullptr);
   list->SelectByPt(0.8, 1.7);
   for (auto one : list->RefChildren())
      printf("%s %d ", one->GetCName(), one->GetRnrSelf());
   list->SelectByP(2.1, 2.3);
   for (auto one : list->RefChildren())
      printf("%s %d ", one->GetCName(), one->GetRnrSelf());
   puts("");
   auto track = simple(rule, "looks", 1, 1, 1);
   track->SetAttLineAttMarker(list);
   printf("color %d width %d\n", track->GetLineColor(), track->GetLineWidth());
   list->SetRecurse(false);
   list->FindMomentumLimits(false);
   printf("%d\n", list->GetRecurse());
}

void asked()
{
   auto rule = new REveTrackPropagator("asked", "a title");
   auto duo = new REveMagFieldDuo(60, 3.5, -2);
   printf("strength %g\n", duo->GetMaxFieldMag());
   duo->PrintField(1, 2, 3);
   duo->PrintField(61, 2, 3);
   printf("constant %g\n", REveMagFieldConst(0, 3, 4).GetMaxFieldMag());
   rule->SetMagFieldObj(duo);
   rule->PrintMagField(0, 0, 0);
   printf("%g\n", rule->GetMagField(100, 0, 0).fZ);
   rule->RefPMAtt().SetMarkerStyle(22);
   rule->RefFVAtt().SetMarkerColor(5);
   rule->RefPTBAtt().SetMarkerSize(3);
   printf("%d %d %g\n", rule->RefPMAtt().GetMarkerStyle(), rule->RefFVAtt().GetMarkerColor(),
          rule->RefPTBAtt().GetMarkerSize());
   rule->SetStepper(REveTrackPropagator::kRungeKutta);
   printf("%d", rule->GetStepper());
   rule->SetStepper(REveTrackPropagator::kHelix);
   printf(" %d\n", rule->GetStepper());
   rule->SetMagField(1);
   rule->InitTrack(REveVectorD(0, 0, 0), 1);
   printf("at %d, %g gone\n", rule->GetCurrentPoint(), rule->GetTrackLength());
   REveVectorD way(1, 2, 0.5);
   rule->GoToBounds(way);
   auto last = rule->GetCurrentPoint();
   printf("%d points, %.4f of %.4f gone\n", last, rule->GetTrackLength(0, 2), rule->GetTrackLength());
   printf("left %.4f\n", rule->GetTrackLength(last / 2));
   rule->ResetTrack();
   auto track = simple(rule, "one", 1, 2, 0.5);
   track->MakeTrack();
   rule->StampAllTracks();
   printf("%d points held\n", (int)rule->GetLastPoints().size());
   rule->SetMaxR(50);
   said(track, "rebuilt");
}

void flat()
{
   auto rule = new REveTrackPropagator("flat");
   rule->SetMagField(2);
   rule->SetMaxR(100);
   rule->SetMaxZ(100);
   auto plane = new REveProjectionManager(REveProjection::kPT_RhoZ);
   auto scene = ROOT::Experimental::gEve->GetEventScene();
   scene->AddElement(plane);
   auto list = new REveTrackList("flat ones", rule);
   scene->AddElement(list);
   list->AddElement(simple(rule, "flat one", 0.05, 0.1, 0.03));
   list->MakeTracks();
   auto of = plane->ImportElements(list, scene);
   dynamic_cast<REveTrackProjected *>(of->FirstChild())->PrintLineSegments();
   dynamic_cast<REveTrackListProjected *>(of)->SetDepth(3);
   printf("%g\n", dynamic_cast<REveProjected *>(of->FirstChild())->GetDepth());
}

void eve7_tracks_made()
{
   REveManager::Create();
   auto rule = new REveTrackPropagator("rule");
   rule->SetMagField(2);
   made(rule);
   fitted();
   lists(rule);
   asked();
   flat();
}
