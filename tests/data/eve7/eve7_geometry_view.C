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
void eve7_geometry_view()
{
   mkgeo();
   ROOT::RGeomViewer v(gGeoManager, "B");
   auto &d = v.Description();
   auto p = [&](const char *w) {
      printf("%s: %d %d %d %d %d %d %d %d [%s] off=%d draw=%d search=[%s] title=[%s] h%d c%d\n", w, d.GetNumNodes(),
             d.GetMaxVisNodes(), d.GetMaxVisFaces(), d.GetVisLevel(), d.IsBuildShapes(), d.GetNSegments(),
             d.GetJsonComp(), d.GetTopVisible(), d.GetDrawOptions().c_str(), d.IsPreferredOffline(), d.HasDrawData(),
             d.GetSearch().c_str(), v.GetTitle().c_str(), v.GetShowHierarchy(), v.GetShowColumns());
   };
   p("made");
   v.SetLimits();
   v.SetVisLevel();
   v.SetTopVisible();
   v.SetDrawOptions("clip");
   p("set");
   v.SelectVolume("T");
   p("T");
   v.SelectVolume("nosuch");
   p("nosuch");
   v.SelectVolume("");
   p("all");
   v.SetOnlyVolume(gGeoManager->GetVolume("C"));
   p("C");
   printf("win %d addr[%s] url[%s]\n", v.GetWindow() != nullptr, v.GetWindowAddr().c_str(),
          v.GetWindowUrl(false).c_str());
   if (v.GetWindow())
      printf("%d %d %d\n", v.GetWindow()->GetWidth(), v.GetWindow()->GetHeight(), v.GetWindow()->GetConnLimit());
   v.Show();
   v.Update();
   p("shown");
   v.SetTitle("a title");
   v.SetGeometry(gGeoManager, "B");
   p("geo");
   d.SetNSegments(33);
   d.SetBuildShapes(2);
   d.SetMaxVisNodes(0);
   d.SetMaxVisFaces(0);
   d.SetVisLevel(0);
   v.SetShowHierarchy(false);
   v.SetShowColumns(false);
   d.SetDrawOptions("");
   d.SetTopVisible(false);
   v.SetGeometry(nullptr);
   p("none");
   ROOT::RGeomDescription e;
   e.Build(gGeoManager->GetVolume("B"));
   printf("%d %d %d %d %d\n", e.GetNumNodes(), e.GetVisLevel(), e.GetNSegments(), e.GetMaxVisNodes(),
          e.GetMaxVisFaces());
   printf("ONLY %s\n", e.ProduceJson().c_str());
   e.AddSignalHandler(&e, [](const std::string &k) { printf("sig A %s\n", k.c_str()); });
   e.AddSignalHandler(&v, [](const std::string &k) { printf("sig B %s\n", k.c_str()); });
   e.IssueSignal(&e, "x");
   e.IssueSignal(nullptr, "y");
   e.RemoveSignalHandler(&e);
   e.IssueSignal(nullptr, "z");
   ROOT::RGeomHierarchy h(e);
   h.Show();
   h.Update();
   h.BrowseTo("zz");
   printf("act %s\n", e.GetActiveItem().c_str());
   printf("same %d %d %d %d\n", e.SetActiveItem("zz"), e.SetHighlightedItem({0}), e.SetHighlightedItem({0}),
          e.SetClickedItem({1}));
   e.SetJsonComp(103);
   printf("J103 %s\n", e.ProduceJson().c_str());
   std::string j;
   bool r = e.ProduceDrawingFor(2, j);
   printf("FOR2 %d %s\n", r, j.c_str());
   j = "";
   e.SetVisLevel(4);
   r = e.ProduceDrawingFor(2, j, true);
   printf("FOR2 %d %s\n", r, j.c_str());
   j = "";
   r = e.ProduceDrawingFor(0, j);
   printf("FOR0 %d %s\n", r, j.c_str());
   std::string hj;
   e.SetSearch("P", "{}");
   printf("%s|%s\n", e.GetSearch().c_str(), e.GetSearchJson().c_str());
   e.ProduceSearchData();
   printf("PS %s\n", e.GetSearchJson().c_str());
   int n = e.SearchVisibles("", hj, j);
   printf("SV %d [%s] [%s]\n", n, hj.c_str(), j.c_str());
   e.SetBuildShapes(3);
   printf("J3 %s\n", e.ProduceJson().c_str());
}
