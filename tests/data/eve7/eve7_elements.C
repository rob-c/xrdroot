// What ROOT 6.40 tells a page of one of each element of the event display, and of its projections.
#include <ROOT/REveManager.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveViewer.hxx>
#include <ROOT/REveCompound.hxx>
#include <ROOT/REvePointSet.hxx>
#include <ROOT/REveLine.hxx>
#include <ROOT/REveStraightLineSet.hxx>
#include <ROOT/REveScalableStraightLineSet.hxx>
#include <ROOT/REveEllipsoid.hxx>
#include <ROOT/REveBox.hxx>
#include <ROOT/REveJetCone.hxx>
#include <ROOT/REveGeoShape.hxx>
#include <ROOT/REveGeoPolyShape.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REveSelection.hxx>
#include <ROOT/REveTrans.hxx>
#include <TGeoTube.h>
#include <TGeoCone.h>
#include <TGeoSphere.h>
#include <TGeoPcon.h>
#include <TGeoPgon.h>
#include <TGeoManager.h>
#include <TGeoCompositeShape.h>
using namespace ROOT::Experimental;

void shape(REveElement *into, TGeoShape *solid, double x, int color, int parts = 12)
{
   auto g = new REveGeoShape(solid->GetName(), "a solid");
   g->SetNSegments(parts);
   g->SetShape(solid);
   g->RefMainTrans().SetPos(x, 20, 30);
   g->RefMainTrans().RotateLF(1, 2, 0.3);
   g->SetMainColor(color);
   g->SetMainTransparency(40);
   into->AddElement(g);
}

void eve7_elements()
{
   auto m = REveManager::Create();
   auto s = m->GetEventScene();

   auto c = new REveCompound("compound", "of two lines");
   c->OpenCompound();
   c->SetMainColor(kRed);
   s->AddElement(c);
   auto l = new REveLine("line");
   l->SetMainColor(kBlue);
   for (int i = 0; i < 5; ++i)
      l->SetNextPoint(10 * i, 5 * i * i - 20, 20 - 9 * i);
   l->SetLineWidth(3);
   l->SetLineStyle(2);
   c->AddElement(l);
   auto k = new REveLine("tube");
   k->SetMainColor(kRed);
   k->SetNextPoint(-3, 2, 1);
   k->SetNextPoint(30, 40, 50);
   k->SetAlwaysSecSelect(true);
   c->AddElement(k);
   c->CloseCompound();
   c->SetMainColor(kGreen + 2);
   c->SetMainTransparency(30);

   auto p = new REvePointSet("points", "three", 2);
   p->SetNextPoint(1, 2, 3);
   p->SetNextPoint(-40, 5, 60);
   p->SetNextPoint(7, -80, -9);
   p->SetMarkerColor(kViolet);
   p->SetMarkerStyle(4);
   p->SetMarkerSize(3);
   s->AddElement(p);

   auto t = new REveStraightLineSet("segments");
   t->SetMainColor(kCyan);
   t->AddLine(-10, -20, -30, 40, 50, 60);
   t->AddLine(0, 5, 10, 3, -90, 2);
   t->AddMarker(1, 0.25);
   t->AddMarker(0, 0.75);
   t->AddMarker(1, 2, 3);
   t->SetMarkerSize(2);
   s->AddElement(t);

   auto u = new REveScalableStraightLineSet("scaled");
   u->SetScaleCenter(1, 2, 3);
   u->AddLine(1, 2, 3, 10, 20, 30);
   u->AddMarker(0, 0.5);
   u->SetScale(2);
   s->AddElement(u);

   auto e = new REveEllipsoid("ellipsoid");
   e->InitMainTrans();
   e->RefMainTrans().SetPos(5, 6, 7);
   REveVector x(3, 0, 0), y(0, 2, 1), z(0, -1, 2);
   e->SetBaseVectors(x, y, z);
   e->SetPhiStep(30);
   e->Outline();
   s->AddElement(e);

   auto b = new REveBox("box", "eight corners");
   float corners[24] = {-10, -10, -10, -10, 10, -10, 10, 10, -10, 10, -10, -10,
                        -10, -10, 10,  -10, 10, 10,  10, 10, 10,  10, -10, 14};
   b->SetVertices(corners);
   b->SetVertex(0, -12, -11, -9);
   b->SetMainColor(kOrange);
   b->SetMainTransparency(20);
   s->AddElement(b);

   auto j = new REveJetCone("jet");
   j->SetCylinder(129, 268);
   j->AddEllipticCone(0.7, 1, 0.3, 0.2);
   j->SetMainColor(kRed);
   s->AddElement(j);
   auto o = new REveJetCone("round");
   o->SetRadius(100);
   o->SetApex(REveVector(1, 2, 3));
   o->SetNDiv(12);
   o->AddCone(-1.2, -2, 0.2);
   s->AddElement(o);

   new TGeoManager("g", "g");
   auto solids = new REveElement("solids");
   s->AddElement(solids);
   shape(solids, new TGeoTube("tube", 3, 7, 11), -60, kRed);
   shape(solids, new TGeoTubeSeg("part", 3, 7, 11, 20, 110), -40, kBlue);
   shape(solids, new TGeoCone("cone", 9, 1, 4, 2, 8), -20, kGreen);
   shape(solids, new TGeoSphere("ball", 0, 8), 0, kYellow, 8);
   auto rings = new TGeoPcon("rings", 0, 360, 4);
   rings->DefineSection(0, -9, 1, 5);
   rings->DefineSection(1, -2, 1, 5);
   rings->DefineSection(2, -2, 3, 8);
   rings->DefineSection(3, 9, 3, 6);
   shape(solids, rings, 20, kMagenta);
   auto six = new TGeoPgon("six", 0, 180, 3, 2);
   six->DefineSection(0, -9, 1, 5);
   six->DefineSection(1, 9, 2, 8);
   shape(solids, six, 40, kTeal);
   new TGeoBBox("bb", 5, 5, 5);
   new TGeoTube("tt", 0, 3, 9);
   shape(solids, new TGeoCompositeShape("cut", "bb-tt"), 60, kAzure);
   shape(solids, new TGeoCtub("slanted", 0, 5, 8, 0, 360, 0, -0.6, -0.8, 0.6, 0, 0.8), 80, kPink);

   for (auto kind : {REveProjection::kPT_RPhi, REveProjection::kPT_RhoZ, REveProjection::kPT_XZ}) {
      auto into = m->SpawnNewScene(Form("projected %d", kind));
      auto mng = new REveProjectionManager(kind);
      if (kind == REveProjection::kPT_RhoZ)
         mng->GetProjection()->SetDistortion(0.002);
      into->AddElement(mng);
      mng->SetCurrentDepth(kind);
      mng->ImportElements(s->FindChild("compound"), into);
      for (auto name : {"points", "segments", "ellipsoid", "box", "jet", "round", "solids"})
         mng->ImportElements(s->FindChild(name), into);
      auto view = m->SpawnNewViewer(Form("view %d", kind));
      view->SetCameraType(REveViewer::kCameraOrthoXOY);
      view->AddScene(into);
   }
   b->SetVertex(6, 13, 12, 11);
   l->SetMainColor(kGray);
   p->SetRnrSelf(false);

   auto chosen = m->GetSelection();
   chosen->NewElementPicked(l->GetElementId(), false, false);
   chosen->NewElementPicked(p->GetElementId(), true, false);
   m->GetHighlight()->NewElementPicked(k->GetElementId(), false, true, std::set<int>{0});
   m->Show();
}
