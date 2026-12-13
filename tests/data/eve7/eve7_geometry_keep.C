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
void eve7_geometry_keep()
{
   mkgeo();
   ROOT::RGeomDescription d;
   auto q = [&](const char *w) {
      printf("%s %d lev %d n %d f %d seg %d top %d stack %d\n", w, d.GetNumNodes(), d.GetVisLevel(), d.GetMaxVisNodes(),
             d.GetMaxVisFaces(), d.GetNSegments(), (int)d.GetTopVisible(), (int)d.GetSelectedStack().size());
   };
   d.SetVisLevel(7);
   d.SetMaxVisNodes(70);
   d.SetMaxVisFaces(77);
   d.SetNSegments(9);
   q("set");
   d.Build(gGeoManager->GetVolume("B"));
   q("vol");
   d.Build((TGeoVolume *)nullptr);
   q("novol");
   d.Build((TGeoManager *)nullptr);
   q("nomgr");
   d.SetVisLevel(7);
   d.Build(gGeoManager, "B");
   q("mgr");
   d.Build(gGeoManager->GetVolume("B"));
   q("vol2");
   auto h = gGeoManager->MakeBox("H", gGeoManager->GetMedium("m"), 1, 1, 1);
   auto t = gGeoManager->MakeBox("TT", gGeoManager->GetMedium("m"), 10, 10, 10);
   for (int i = 0; i < 1100; i++)
      t->AddNode(h, i, new TGeoTranslation(i, 0, 0));
   d.Build(t);
   d.SetJsonComp(23);
   q("many");
   const char *r = "{\"_typename\":\"ROOT::RBrowserRequest\",\"path\":[%s],\"first\":0,\"number\":5,\"sort\":\"\","
                   "\"reverse\":false,\"hidden\":false,\"reload\":false,\"regex\":\"\"}";
   printf("%s\n", d.ProcessBrowserRequest(Form(r, "")).c_str());
   d.SelectTop({"TT", "H_2"});
   printf("%s\n", d.ProcessBrowserRequest(Form(r, "")).c_str());
   printf("%s\n", d.ProcessBrowserRequest(Form(r, "")).c_str());
   printf("%s\n", d.ProcessBrowserRequest(Form(r, "\"TT\"")).c_str());
}
