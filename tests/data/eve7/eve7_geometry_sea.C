void mkgeo()
{
   auto g = new TGeoManager("g", "t");
   auto m = new TGeoMedium("m", 1, new TGeoMaterial("vac", 0, 0, 0));
   auto al = new TGeoMedium("al", 2, new TGeoMaterial("Alu", 26.98, 13, 2.7));
   auto t = g->MakeBox("T", m, 100, 100, 100);
   auto b = g->MakeBox("B", al, 10, 20, 30);
   b->SetLineColor(kRed);
   auto u = g->MakeTube("U", al, 1, 5, 20);
   u->SetLineColor(kBlue);
   u->SetTransparency(40);
   auto c = g->MakeSphere("C", m, 0, 4);
   auto p = g->MakeBox("P", m, 1, 1, 1);
   t->AddNode(b, 1, new TGeoTranslation(1, 2, 3));
   t->AddNode(b, 2, new TGeoCombiTrans(50, 0, 0, new TGeoRotation("r", 30, 40, 50)));
   t->AddNode(u, 1, new TGeoRotation("r2", 90, 0, 0));
   b->AddNode(c, 1);
   b->AddNode(p, 3, new TGeoTranslation(5, 5, 5));
   c->AddNode(p, 1);
   auto inv = g->MakeBox("I", m, 3, 3, 3);
   inv->SetVisibility(kFALSE);
   inv->AddNode(p, 7);
   t->AddNode(inv, 1, new TGeoTranslation(-40, 0, 0));
   g->SetTopVolume(t);
   g->CloseGeometry();
   g->SetVisLevel(4);
}
#include <ROOT/RGeomHierarchy.hxx>
#include <ROOT/RWebWindow.hxx>
void eve7_geometry_sea()
{
   mkgeo();
   ROOT::RGeomDescription d;
   d.Build(gGeoManager);
   d.ProduceJson();
   std::string h, j;
   for (const char *q :
        {"P",    "_1",    "*_1", "P_?", "P_1", "c:#ff", "c:#ff0000", "c:ff", "m:A*u", "m:Al", "m:lu", "n:B",
         "[BP]", "[BP]*", "p",   "^P",  "P$",  "P*3",   "T",         "x",    "c:",    "m:",   "."}) {
      int n = d.SearchVisibles(q, h, j);
      printf("%s -> %d\n", q, n);
   }
   d.SetJsonComp(3);
   d.SetMaxVisNodes(1);
   d.ProduceJson();
   d.SearchVisibles("B", h, j);
   printf("%s\n%s\n", h.c_str(), j.c_str());
   d.SetMaxVisNodes(100);
   d.SetMaxVisFaces(1);
   d.ProduceJson();
   d.SearchVisibles("P", h, j);
   printf("%s\n", j.c_str());
   d.SearchVisibles("U", h, j);
   printf("%s\n", j.c_str());
}
