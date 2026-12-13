#include <ROOT/REveManager.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveStraightLineSet.hxx>
#include <ROOT/REvePointSet.hxx>
#include <ROOT/REveLine.hxx>
#include <ROOT/REveBox.hxx>
#include <ROOT/REveJetCone.hxx>
#include <ROOT/REveEllipsoid.hxx>
#include <ROOT/REveGeoShape.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <TGeoTube.h>
using namespace ROOT::Experimental;
template <class T>
T *on(REveProjectionManager *g, REveElement *e)
{
   return dynamic_cast<T *>(g->ImportElements(e, g->GetScene()));
}
void shape(REveShape *s)
{
   printf("fill %d line %d main %d alpha %d %d tr %d width %.1f frame %d high %d\n", s->GetFillColor(),
          s->GetLineColor(), s->GetMainColor(), s->GetFillAlpha(), s->GetLineAlpha(), s->GetMainTransparency(),
          s->GetLineWidth(), s->GetDrawFrame(), s->GetHighlightFrame());
}
void setall(REveShape *s)
{
   s->SetLineColor(3);
   s->SetLineWidth(4.5);
   s->SetFillAlpha(44);
   s->SetLineAlpha(33);
   s->SetDrawFrame(!s->GetDrawFrame());
   s->SetHighlightFrame(!s->GetHighlightFrame());
   s->SetFillColor(6);
}
void eve7_setters()
{
   auto m = REveManager::Create();
   auto sc = m->SpawnNewScene("s");
   auto g = new REveProjectionManager(REveProjection::kPT_RPhi);
   sc->AddElement(g);
   auto w = m->GetEventScene();
   auto l = new REveStraightLineSet("l");
   l->AddLine(1, 2, 3, 4, 5, 6);
   w->AddElement(l);
   auto lp = on<REveStraightLineSet>(g, l);
   l->SetLineWidth(4);
   l->SetLineStyle(3);
   l->SetMarkerStyle(22);
   l->SetMarkerSize(2.5);
   l->SetMarkerColor(5);
   l->SetRnrMarkers(false);
   l->SetRnrLines(false);
   l->SetDepthTest(false);
   l->SetLineColor(7);
   for (auto t : {l, lp})
      printf("%d %d %d %g %d markers %d lines %d depth %d main %d line %d\n", t->GetLineWidth(), t->GetLineStyle(),
             t->GetMarkerStyle(), t->GetMarkerSize(), t->GetMarkerColor(), t->GetRnrMarkers(), t->GetRnrLines(),
             t->GetDepthTest(), t->GetMainColor(), t->GetLineColor());
   auto p = new REvePointSet("p");
   p->SetNextPoint(1, 2, 3);
   w->AddElement(p);
   auto pp = on<REvePointSet>(g, p);
   p->SetMarkerStyle(22);
   p->SetMarkerSize(2.5);
   for (auto t : {p, pp})
      printf("%d %g %d %d\n", t->GetMarkerStyle(), t->GetMarkerSize(), t->GetMarkerColor(), t->GetMainColor());
   p->SetMarkerColor(5);
   for (auto t : {p, pp})
      printf("%d %g %d %d\n", t->GetMarkerStyle(), t->GetMarkerSize(), t->GetMarkerColor(), t->GetMainColor());
   auto n = new REveLine("n");
   n->SetNextPoint(1, 2, 3);
   w->AddElement(n);
   auto np = on<REveLine>(g, n);
   n->SetMarkerStyle(22);
   n->SetMarkerSize(2.5);
   n->SetLineWidth(4);
   n->SetLineStyle(3);
   n->SetRnrPoints(true);
   n->SetRnrLine(false);
   n->SetSmooth(true);
   n->SetMarkerColor(5);
   n->SetLineColor(7);
   for (auto t : {n, np})
      printf("%d %g %d main %d width %d style %d line %d points %d smooth %d color %d\n", t->GetMarkerStyle(),
             t->GetMarkerSize(), t->GetMarkerColor(), t->GetMainColor(), t->GetLineWidth(), t->GetLineStyle(),
             t->GetRnrLine(), t->GetRnrPoints(), t->GetSmooth(), t->GetLineColor());
   auto b = new REveBox("b");
   b->SetVertex(0, 1, 1, 1);
   b->SetVertex(1, 1, 2, 1);
   b->SetVertex(2, 2, 2, 1);
   b->SetVertex(3, 2, 1, 1);
   b->SetVertex(4, 1, 1, 2);
   b->SetVertex(5, 1, 2, 2);
   b->SetVertex(6, 2, 2, 2);
   b->SetVertex(7, 2, 1, 2);
   w->AddElement(b);
   auto bp = on<REveShape>(g, b);
   shape(b);
   shape(bp);
   setall(b);
   shape(b);
   shape(bp);
   auto j = new REveJetCone("j");
   j->AddEllipticCone(1, 1, .1, .1);
   w->AddElement(j);
   auto jp = on<REveShape>(g, j);
   shape(j);
   shape(jp);
   setall(j);
   shape(j);
   shape(jp);
   auto e = new REveGeoShape("e");
   e->SetShape(new TGeoTube(1, 2, 3));
   e->SetMainColor(2);
   w->AddElement(e);
   auto ep = on<REveShape>(g, e);
   shape(e);
   shape(ep);
   setall(e);
   shape(e);
   shape(ep);
   e->SetMainTransparency(50);
   shape(e);
   shape(ep);
   e->SetMainColor(9);
   shape(e);
   shape(ep);
}
