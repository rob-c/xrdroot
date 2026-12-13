#include <ROOT/REveManager.hxx>
#include <ROOT/REveTrack.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveTrackPropagator.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REveVSDStructs.hxx>
using namespace ROOT::Experimental;
REveTrack *trk(double p)
{
   auto m = new REveRecTrackD();
   m->fP.Set(p, p, p);
   m->fSign = 1;
   return new REveTrack(m);
}
void say(const char *w, REveTrackList *l)
{
   printf("%s: pt %g %g %g p %g %g %g\n", w, l->GetMinPt(), l->GetMaxPt(), l->GetLimPt(), l->GetMinP(), l->GetMaxP(),
          l->GetLimP());
}
void eve7_limits()
{
   auto m = REveManager::Create();
   auto l = new REveTrackList("l");
   say("new", l);
   l->MakeTracks();
   say("empty made", l);
   l->FindMomentumLimits();
   say("empty found", l);
   auto a = trk(1.234), b = trk(5.678);
   a->AddElement(b);
   l->AddElement(a);
   l->FindMomentumLimits();
   say("found", l);
   l->AddElement(trk(3));
   l->MakeTracks();
   say("made", l);
   l->SelectByPt(1, 2);
   say("by pt", l);
   l->MakeTracks();
   say("made", l);
   l->SelectByP(100, 200);
   say("by p", l);
   l->FindMomentumLimits();
   say("found", l);
   l->SelectByP(0, 3);
   for (auto c : l->RefChildren())
      printf("%d ", c->GetRnrSelf());
   printf("%d\n", b->GetRnrSelf());
   a = trk(1.234), b = trk(5.678);
   a->AddElement(b);
   auto k = new REveTrackList("k");
   k->SetRecurse(false);
   k->AddElement(a);
   k->MakeTracks(false);
   say("flat made", k);
   k->FindMomentumLimits(false);
   say("flat found", k);
   printf("%d %d\n", a->GetSize(), b->GetSize());
   k->SelectByPt(0, 2);
   printf("%d %d\n", a->GetRnrSelf(), b->GetRnrSelf());
   auto z = new REveTrackList("z");
   z->AddElement(trk(0));
   z->AddElement(trk(1e-5));
   z->MakeTracks();
   say("tiny", z);
   auto g = new REveProjectionManager(REveProjection::kPT_RPhi);
   auto sc = m->SpawnNewScene("s");
   sc->AddElement(g);
   auto o = g->ImportElements(k, sc);
   auto pr = dynamic_cast<REveTrack *>(o->FirstChild());
   k->SetLineWidth(4);
   k->SetLineStyle(3);
   k->SetMarkerStyle(22);
   k->SetMarkerSize(2.5);
   k->SetMarkerColor(5);
   k->SetRnrPoints(true);
   k->SetRnrLine(false);
   k->SetMainColor(7);
   for (REveTrack *t : {a, b, pr})
      printf("%d %d %d %g %d line %d points %d main %d\n", t->GetLineWidth(), t->GetLineStyle(), t->GetMarkerStyle(),
             t->GetMarkerSize(), t->GetMarkerColor(), t->GetRnrLine(), t->GetRnrPoints(), t->GetMainColor());
   auto q = dynamic_cast<REveTrackList *>(o);
   printf("%d %d %d %g %d line %d points %d main %d\n", q->GetLineWidth(), q->GetLineStyle(), q->GetMarkerStyle(),
          q->GetMarkerSize(), q->GetMarkerColor(), q->GetRnrLine(), q->GetRnrPoints(), q->GetMainColor());
   a->SetLineWidth(6);
   a->SetLineStyle(5);
   a->SetMarkerStyle(23);
   a->SetMarkerSize(3);
   a->SetMarkerColor(6);
   a->SetRnrPoints(false);
   a->SetRnrLine(true);
   a->SetSmooth(true);
   a->SetMainColor(8);
   for (REveTrack *t : {a, pr})
      printf("%d %d %d %g %d line %d points %d smooth %d main %d\n", t->GetLineWidth(), t->GetLineStyle(),
             t->GetMarkerStyle(), t->GetMarkerSize(), t->GetMarkerColor(), t->GetRnrLine(), t->GetRnrPoints(),
             t->GetSmooth(), t->GetMainColor());
}
