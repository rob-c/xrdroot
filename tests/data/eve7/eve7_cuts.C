// Solids cut out of others, in space and on planes, and shapes as polygons.
#include <ROOT/REveGeoShape.hxx>
#include <ROOT/REveManager.hxx>
#include <ROOT/REveProjectionManager.hxx>
#include <ROOT/REveScene.hxx>
#include <TGeoBBox.h>
#include <TGeoCompositeShape.h>
#include <TGeoCone.h>
#include <TGeoManager.h>
#include <TGeoMatrix.h>
#include <TGeoSphere.h>
#include <TGeoTube.h>
#include <cstdio>

using namespace ROOT::Experimental;

void eve7_cuts()
{
   auto display = REveManager::Create();
   new TGeoManager("g", "g");
   new TGeoBBox("b1", 10, 10, 10);
   new TGeoBBox("b2", 5, 5, 20);
   new TGeoBBox("b3", 10, 10, 10);
   new TGeoBBox("b4", 2, 2, 2);
   new TGeoTube("t1", 2, 6, 15);
   new TGeoTube("t2", 0, 4, 12);
   new TGeoSphere("s1", 5, 12);
   new TGeoCone("c1", 10, 1, 3, 2, 8);
   (new TGeoCombiTrans("ct", 3, 4, 5, new TGeoRotation("r", 0, 40, 0)))->RegisterYourself();
   (new TGeoTranslation("sh", 10, 0, 0))->RegisterYourself();
   (new TGeoTranslation("far", 40, 0, 0))->RegisterYourself();
   (new TGeoRotation("rx", 0, 90, 0))->RegisterYourself();
   int at = 0;
   auto flat = new REveProjectionManager(REveProjection::kPT_RPhi);
   display->GetEventScene()->AddElement(flat);
   for (auto what : {"b1+b2", "b1-b2", "b1*b2", "b1-b2:ct", "b1-b3:sh", "b1+b3:sh", "b1-t1:ct", "t1+t2:rx", "s1*b1",
                     "c1-t2:ct", "(b1-t1)-t2:rx", "b1-b4", "b1+b4:far", "b1*b4:far", "b1-b4:far"}) {
      auto shape = new REveGeoShape(Form("k%d", at), what);
      shape->SetNSegments(at % 2 ? 20 : 12);
      shape->SetShape(new TGeoCompositeShape(Form("c%d", at), what));
      shape->SetNSegments(7);
      shape->SetMainColor(at + 2);
      shape->RefMainTrans().SetPos(0, 30 * at++, 0);
      display->GetEventScene()->AddElement(shape);
      flat->ImportElements(shape, display->GetEventScene());
   }
}
