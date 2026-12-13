// Solids cut off part of the way round or with hollows, jets that reach the ends, and elements
// placed before they are projected.
#include <ROOT/REveBoxSet.hxx>
#include <ROOT/REveCompound.hxx>
#include <ROOT/REveGeoShape.hxx>
#include <ROOT/REveJetCone.hxx>
#include <ROOT/REveLine.hxx>
#include <ROOT/REveManager.hxx>
#include <ROOT/REvePointSet.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REveRGBAPalette.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveStraightLineSet.hxx>
#include <ROOT/REveViewer.hxx>
#include <TGeoCone.h>
#include <TGeoManager.h>
#include <TGeoPcon.h>
#include <TGeoSphere.h>
#include <TGeoTube.h>
#include <TGeoXtru.h>

using namespace ROOT::Experimental;

void eve7_oddments()
{
   auto display = REveManager::Create();
   new TGeoManager("g", "g");
   auto scene = display->GetEventScene();
   auto flat = new REveProjectionManager(REveProjection::kPT_RPhi);
   auto along = new REveProjectionManager(REveProjection::kPT_RhoZ);
   scene->AddElement(flat);
   scene->AddElement(along);
   auto out = display->SpawnNewScene("projected");
   along->GetProjection()->SetDistortion(0.001);
   auto show = [&](REveElement *e) {
      scene->AddElement(e);
      flat->ImportElements(e, out);
      along->ImportElements(e, out);
   };
   auto solid = [&](const char *name, TGeoShape *shape, float x) {
      auto made = new REveGeoShape(name);
      made->SetShape(shape);
      made->RefMainTrans().SetPos(x, 0, 0);
      made->SetMainColor(3);
      show(made);
   };
   solid("cone part", new TGeoConeSeg(10, 1, 3, 2, 8, 300, 60), 5);
   solid("tube part", new TGeoTubeSeg(2, 6, 15, 90, 200), 50);
   auto pgon = new TGeoPgon("pgon", 0, 180, 5, 3);
   pgon->DefineSection(0, -10, 2, 5);
   pgon->DefineSection(1, 0, 3, 7);
   pgon->DefineSection(2, 8, 1, 4);
   solid("half polygon", pgon, 20);
   auto pcon = new TGeoPcon("pcon", 30, 100, 2);
   pcon->DefineSection(0, -10, 2, 5);
   pcon->DefineSection(1, 10, 3, 7);
   solid("part polycone", pcon, 80);
   auto jet = new REveJetCone("jet");
   jet->SetCylinder(100, 120);
   jet->AddEllipticCone(1.0, 0.5, 0.3, 0.2);
   show(jet);
   auto ahead = new REveJetCone("ahead");
   ahead->SetCylinder(100, 120);
   ahead->AddCone(2.5, -1.5, 0.2);
   show(ahead);
   auto points = new REvePointSet("points");
   points->SetNextPoint(1, 2, 3);
   points->SetNextPoint(4, -5, 6);
   points->RefMainTrans().SetPos(10, 20, 30);
   show(points);
   auto lines = new REveStraightLineSet("lines");
   lines->AddLine(1, 2, 3, 4, 5, 6);
   lines->AddLine(-5, -3, 2, 3, 7, 4);
   lines->RefMainTrans().SetPos(-10, 2, 3);
   show(lines);
   auto line = new REveLine("line");
   line->SetNextPoint(1, 2, 3);
   line->SetNextPoint(4, 5, 7);
   line->RefMainTrans().SetPos(10, 20, 30);
   show(line);
   auto whole = new REveCompound("whole");
   whole->AddElement(new REvePointSet("part"));
   whole->SetMainColor(4);
   show(whole);
   whole->SetMainColor(6);
   auto gone = display->SpawnNewScene("gone");
   display->GetDefaultViewer()->AddScene(gone);
   auto boxes = new REveBoxSet("values");
   boxes->Reset(REveBoxSet::kBT_FreeBox, false, 8);
   boxes->SetMainColorPtr(new Color_t(2));
   scene->AddElement(boxes);
}
