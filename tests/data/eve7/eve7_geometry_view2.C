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
void eve7_geometry_view2()
{
   mkgeo();
   ROOT::RGeomViewer v(gGeoManager, "B");
   auto &d = v.Description();
   d.SetJsonComp(3);
   printf("B %s\n", d.ProduceJson().c_str());
   printf("sel %d\n", (int)d.GetSelectedStack().size());
   v.SelectVolume("C");
   d.SetJsonComp(3);
   printf("C %s\n", d.ProduceJson().c_str());
   v.SelectVolume("P");
   printf("P %s\n", d.ProduceJson().c_str());
   v.SelectVolume("U");
   printf("U %s\n", d.ProduceJson().c_str());
   v.SelectVolume("I");
   printf("I %s\n", d.ProduceJson().c_str());
   v.Show();
   printf("win %d [%s] [%s]\n", v.GetWindow() != nullptr, v.GetWindowAddr().c_str(), v.GetWindowUrl(false).c_str());
   auto w = ROOT::RWebWindow::Create();
   printf("w %d [%s] [%s]\n", w != nullptr, w->GetUrl(false) == "" ? "" : "a url",
          w->GetAddr() == "" ? "" : "an address");
   d.SetVisLevel(1);
   d.Build(gGeoManager);
   d.SetVisLevel(1);
   printf("L1 %s\n", d.ProduceJson().c_str());
   d.SetVisLevel(2);
   printf("L2 %s\n", d.ProduceJson().c_str());
   d.SetMaxVisNodes(3);
   d.SetVisLevel(4);
   printf("N3 %s\n", d.ProduceJson().c_str());
   d.SetMaxVisNodes(1);
   printf("N1 %s\n", d.ProduceJson().c_str());
   for (int i = 0; i < 9; i++)
      printf("%d", d.IsPrincipalEndNode(i));
   printf("\n");
   std::string hj, j;
   int n = d.SearchVisibles("P", hj, j);
   printf("S %d %s\n%s\n", n, hj.c_str(), j.c_str());
   gGeoManager->GetVolume("B")->VisibleDaughters(false);
   d.Build(gGeoManager);
   printf("ND %s\n", d.ProduceJson().c_str());
   gGeoManager->GetVolume("B")->VisibleDaughters(true);
   gGeoManager->GetVolume("T")->InvisibleAll();
   d.Build(gGeoManager);
   printf("IA %s\n", d.ProduceJson().c_str());
}
