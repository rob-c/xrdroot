// The geometry of a file drawn node by node, and a browser's list of it.
#include <ROOT/REveGeoTopNode.hxx>
#include <ROOT/REveManager.hxx>
#include <ROOT/REveScene.hxx>
#include <ROOT/REveSelection.hxx>
#include <TGeoManager.h>
#include <TGeoMatrix.h>
#include <cstdio>
#include <set>

using namespace ROOT::Experimental;

void written()
{
   auto made = new TGeoManager("small", "a small detector");
   auto air = new TGeoMedium("air", 1, new TGeoMaterial("air", 0, 0, 0));
   auto top = made->MakeBox("TOP", air, 100, 100, 100);
   auto barrel = made->MakeTube("BARREL", air, 10, 50, 80);
   auto layer = made->MakeTube("LAYER", air, 20, 22, 70);
   auto module = made->MakeBox("MODULE", air, 1, 4, 10);
   auto chip = made->MakeBox("CHIP", air, 0.5, 1, 1);
   barrel->SetLineColor(kRed);
   layer->SetLineColor(kBlue);
   module->SetLineColor(kGreen + 1);
   chip->SetLineColor(41);
   module->AddNode(chip, 1, new TGeoTranslation(0, 2, 5));
   module->AddNode(chip, 2, new TGeoTranslation(0, -2, -5));
   for (int i = 0; i < 3; ++i)
      layer->AddNode(
         module, i,
         new TGeoCombiTrans(21 * cos(i), 21 * sin(i), 10 * i, new TGeoRotation(Form("r%d", i), i * 57.29578, 0, 0)));
   barrel->AddNode(layer, 1);
   barrel->AddNode(layer, 2, new TGeoTranslation(0, 0, 5));
   top->AddNode(barrel, 1, new TGeoTranslation(1, 2, 3));
   made->SetTopVolume(top);
   made->CloseGeometry();
   made->Export("small.root");
}

void seen(REveGeomDescription &from, std::vector<int> way)
{
   printf("seen %d\n", from.GetVisiblityForStack(way));
}

void eve7_geotop()
{
   written();
   auto display = REveManager::Create();
   auto data = new REveGeoTopNodeData("small.root");
   data->SetNameTitle("data", "of the file");
   auto &from = data->RefDescription();
   data->InitPath("/BARREL_1");
   from.SetVisLevel(2);
   display->GetWorld()->AddElement(data);
   printf("%s %d in, %d to go\n", from.GetApexNode()->GetName(), (int)from.GetApexPath().size(),
          (int)from.GetIndexStack().size());
   printf("located %s\n", from.LocateNodeWithPath({"BARREL_1", "LAYER_2"})->GetName());
   try {
      from.LocateNodeWithPath({"BARREL_1", "nothing"});
   } catch (std::exception &why) {
      printf("%s\n", why.what());
   }
   for (int mode = 0; mode < 4; ++mode) {
      auto drawn = new REveGeoTopNodeViz(Form("mode %d", mode));
      drawn->SetVizMode((REveGeoTopNodeViz::EMode)mode);
      drawn->SetGeoData(data);
      data->AddNiece(drawn);
      display->GetEventScene()->AddElement(drawn);
      drawn->SetPickable(true);
      for (std::vector<int> way : {std::vector<int>{}, {0}, {0, 1}, {1, 2, 0}, {7}}) {
         std::set<int> parts;
         drawn->GetIndicesFromBrowserStack(way, parts);
         for (int part : parts)
            printf(" %d", part);
         puts("");
      }
      printf("[%s] [%s]\n", drawn->GetHighlightTooltip({3, 1}).c_str(), drawn->GetHighlightTooltip({}).c_str());
   }
   seen(from, {0});
   from.ChangeEveVisibility({0, 1}, REveGeomDescription::kRnrSelf, false);
   from.ChangeEveVisibility({1}, REveGeomDescription::kRnrChildren, false);
   for (auto way : {std::vector<int>{0}, {0, 1}, {0, 1, 0}, {1}, {1, 2}})
      seen(from, way);
   from.ChangeEveVisibility({1}, REveGeomDescription::kRnrSelf, false);
   from.ChangeEveVisibility({0, 0, 1}, REveGeomDescription::kRnrSelf, false);
   from.ChangeEveVisibility({0, 0, 2}, REveGeomDescription::kRnrChildren, false);
   data->InitPath("/BARREL_1/LAYER_1");
   for (std::vector<int> way : {std::vector<int>{1, 1, 1}, {0, 0, 0}, {0, 0, 1, 0}}) {
      auto which = dynamic_cast<REveGeoTopNodeViz *>(display->GetEventScene()->FirstChild());
      which->VisibilityChanged(false, REveGeomDescription::kRnrChildren, way);
      which->VisibilityChanged(true, REveGeomDescription::kRnrSelf, way);
      for (int mode = 1; mode < 3; ++mode) {
         which = dynamic_cast<REveGeoTopNodeViz *>(display->GetEventScene()->FindChild(Form("mode %d", mode)));
         which->VisibilityChanged(false, mode == 1 ? REveGeomDescription::kRnrSelf : REveGeomDescription::kRnrChildren,
                                  way);
      }
   }
   printf("%s: %d to go\n", from.GetApexNode()->GetName(), (int)from.GetIndexStack().size());
   const char *request = "{\"path\":[%s],\"first\":0,\"number\":9,\"sort\":\"\",\"reverse\":false,\"hidden\":false,"
                         "\"reload\":false,\"regex\":\"\",\"reqid\":1}";
   printf("%s\n", from.ProcessBrowserRequest(Form(request, "")).c_str());
   printf("%s\n", from.ProcessBrowserRequest(Form(request, "\"LAYER\"")).c_str());
   printf("%s\n", from.ProcessBrowserRequest(Form(request, "\"LAYER\",\"MODULE_1\"")).c_str());
}
