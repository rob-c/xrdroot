// A geometry asked for what is not there, told what it knows already, and looked at whole.
#include <ROOT/RGeomData.hxx>
#include <ROOT/RGeomViewer.hxx>
#include <TGeoCompositeShape.h>
#include <TGeoManager.h>
#include <TGeoScaledShape.h>
#include <cstdio>
#include <stdexcept>

using namespace ROOT;

void way_of(const char *what, const std::vector<int> &way)
{
   printf("%s:", what);
   for (auto at : way)
      printf(" %d", at);
   printf("\n");
}

void eve7_geometry_asked()
{
   RGeomDescription desc;
   printf("build %d nodes %d\n", desc.IsBuild(), desc.GetNumNodes());
   auto made = new TGeoManager("g", "g");
   auto vacuum = new TGeoMedium("v", 1, new TGeoMaterial("v", 0, 0, 0));
   auto top = made->MakeBox("top", vacuum, 50, 50, 50);
   auto box = made->MakeBox("box", vacuum, 1, 2, 3);
   auto group = new TGeoVolumeAssembly("group");
   auto round = made->MakeTube("round", vacuum, 1, 2, 3);
   made->SetTopVolume(top);
   top->AddNode(group, 1, new TGeoTranslation(10, 0, 0));
   group->AddNode(box, 1, new TGeoCombiTrans(1, 2, 3, new TGeoRotation("r", 10, 0, 0)));
   group->AddNode(round, 1, new TGeoScale("s", 1, 2, 3));
   top->AddNode(
      new TGeoVolume("cut", new TGeoCompositeShape("c", new TGeoUnion(new TGeoBBox(1, 1, 1), new TGeoBBox(2, 1, .5))),
                     vacuum),
      1);
   made->CloseGeometry();
   desc.Build(made);
   printf("build %d nodes %d\n", desc.IsBuild(), desc.GetNumNodes());
   way_of("ids", desc.MakeIdsByStack({0, 1}));
   way_of("path", desc.MakeStackByPath({"top_1", "group_1", "round_1"}));
   way_of("no path", desc.MakeStackByPath({"top_1", "nobody"}));
   printf("wrong\n");
   way_of("wrong", desc.MakeStackByIds({0, 3}));
   way_of("wrong way", desc.MakeIdsByStack({7}));
   way_of("right", desc.MakeStackByIds({0, 1, 2}));
   printf("hide %d", desc.ChangeNodeVisibility({"top_1", "group_1", "box_1"}, false));
   printf(" %d", desc.ChangeNodeVisibility({"top_1", "group_1", "box_1"}, false));
   printf(" %d\n", desc.ChangeNodeVisibility({"top_1", "nobody"}, false));
   desc.SetBuildShapes(2);
   desc.ProduceDrawData();
   printf("%s\n", desc.GetDrawJson().c_str());
   std::string out;
   printf("draw %d\n", desc.ProduceDrawingFor(2, out));
   printf("search %d\n", desc.SetSearch("round", ""));
   desc.ProduceSearchData();
   printf("%s\n", desc.GetSearchJson().c_str());
   printf("node %d\n", desc.FindNodeId({0, 1}));
   printf("none %d\n", desc.FindNodeId({7}));
   printf("search %d\n", desc.SetSearch("(", ""));
   std::string found, drawn;
   printf("bad %d", desc.SearchVisibles("(", found, drawn));
   printf(" [%s] [%s]\n", found.c_str(), drawn.c_str());
}
