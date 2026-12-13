#include <ROOT/RGeomData.hxx>
#include <ROOT/RGeomViewer.hxx>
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
std::string sv(const std::vector<int> &v)
{
   std::string s = "{";
   for (int i : v)
      s += std::to_string(i) + ",";
   return s + "}";
}
std::string ss(const std::vector<std::string> &v)
{
   std::string s = "{";
   for (auto &i : v)
      s += i + ",";
   return s + "}";
}
void eve7_geometry()
{
   mkgeo();
   ROOT::RGeomDescription d;
   printf("before %d %d %d %d %d %d %d\n", d.GetNumNodes(), d.GetMaxVisNodes(), d.GetMaxVisFaces(), d.GetVisLevel(),
          d.IsBuildShapes(), d.GetNSegments(), d.GetJsonComp());
   d.Build(gGeoManager);
   printf("after %d %d %d %d %d %d %d %d\n", d.GetNumNodes(), d.GetMaxVisNodes(), d.GetMaxVisFaces(), d.GetVisLevel(),
          d.IsBuildShapes(), d.GetNSegments(), d.GetJsonComp(), d.GetTopVisible());
   printf("JSON %s\n", d.ProduceJson().c_str());
   printf("JSONALL %s\n", d.ProduceJson(true).c_str());
   d.SetJsonComp(3);
   printf("JSON3 %s\n", d.ProduceJson().c_str());
   d.SetJsonComp(23);
   printf("JSON23 %s\n", d.ProduceJson().c_str());
   d.SetJsonComp(0);
   d.SetBuildShapes(2);
   printf("JSONB2 %s\n", d.ProduceJson().c_str());
   d.SetBuildShapes(3);
   printf("JSONB3 %s\n", d.ProduceJson().c_str());
   d.SetBuildShapes(0);
   d.ClearCache();
   printf("JSONB0 %s\n", d.ProduceJson().c_str());
   d.SetBuildShapes(1);
   d.ClearCache();
   printf("has %d\n", d.HasDrawData());
   d.ProduceDrawData();
   printf("has %d\nDRAW %s\n", d.HasDrawData(), d.GetDrawJson().c_str());
   std::string hj, js;
   int n = d.SearchVisibles("P", hj, js);
   printf("SEARCH %d %s\nSJ %s\n", n, hj.c_str(), js.c_str());
   n = d.SearchVisibles("c:", hj, js);
   printf("SEARCH2 %d %s\n", n, hj.c_str());
   n = d.SearchVisibles("m:Alu", hj, js);
   printf("SEARCH3 %d %s\n", n, hj.c_str());
   for (int i = 0; i < d.GetNumNodes(); i++)
      printf("end %d %d\n", i, d.IsPrincipalEndNode(i));
   printf("%s %s\n", sv(d.MakeStackByPath({"T_1", "B_2", "C_1", "P_1"})).c_str(),
          sv(d.MakeStackByPath({"T", "B_2"})).c_str());
   printf("%s\n", ss(d.MakePathByStack({1, 0, 0})).c_str());
   printf("%s %s\n", sv(d.MakeIdsByStack({1, 0, 0})).c_str(), sv(d.MakeStackByIds({0, 2, 3})).c_str());
   printf("%d\n", d.FindNodeId({1, 0, 0}));
   printf("BR1 %s\n",
          d.ProcessBrowserRequest("{\"_typename\":\"ROOT::RBrowserRequest\",\"path\":[],\"first\":0,\"number\":10,"
                                  "\"sort\":\"\",\"reverse\":false,\"hidden\":false,\"reload\":false,\"regex\":\"\"}")
             .c_str());
   printf("BR2 %s\n", d.ProcessBrowserRequest(
                          "{\"_typename\":\"ROOT::RBrowserRequest\",\"path\":[\"T_1\"],\"first\":0,\"number\":10,"
                          "\"sort\":\"\",\"reverse\":false,\"hidden\":false,\"reload\":false,\"regex\":\"\"}")
                         .c_str());
   printf("BR3 %s\n", d.ProcessBrowserRequest(
                          "{\"_typename\":\"ROOT::RBrowserRequest\",\"path\":[\"T_1\",\"B_1\"],\"first\":1,\"number\":"
                          "10,\"sort\":\"\",\"reverse\":false,\"hidden\":false,\"reload\":false,\"regex\":\"\"}")
                         .c_str());
   printf("BR4 %s\n",
          d.ProcessBrowserRequest(
              "{\"_typename\":\"ROOT::RBrowserRequest\",\"path\":[\"T_1\"],\"first\":0,\"number\":2,\"sort\":"
              "\"alphabetical\",\"reverse\":true,\"hidden\":false,\"reload\":false,\"regex\":\"\"}")
             .c_str());
   printf("VIS %d %d\n", d.ChangeNodeVisibility({"T_1", "B_1"}, false), d.ChangeNodeVisibility({"T_1", "zz"}, false));
   printf("MOD %s\n", d.ProduceModifyReply(1).c_str());
   printf("DRAW2 %s\n", d.ProduceJson().c_str());
   printf("PHYS %d %d\n", d.SetPhysNodeVisibility(std::vector<std::string>{"T_1", "U_1"}, false),
          d.SetPhysNodeVisibility(std::string("/T_1/B_2"), false));
   printf("DRAW3 %s\n", d.ProduceJson().c_str());
   printf("CL %d %d\n", d.ClearPhysNodeVisibility({"T_1", "U_1"}), d.ClearAllPhysVisibility());
   printf("SEL %d\n", d.SelectTop({"T_1", "B_1"}));
   printf("DRAW4 %s\n", d.ProduceJson().c_str());
   auto ni = d.MakeNodeInfo({0});
   if (ni)
      printf("INFO %s | %s %s %s %s %d\n", ss(ni->path).c_str(), ni->node_type.c_str(), ni->node_name.c_str(),
             ni->shape_type.c_str(), ni->shape_name.c_str(), ni->ri != nullptr);
   std::string j;
   printf("FOR %d %s\n", d.ProduceDrawingFor(1, j), j.c_str());
   printf("CFG %d\n", d.ChangeConfiguration(
                         "{\"_typename\":\"ROOT::RGeomConfig\",\"vislevel\":2,\"maxnumnodes\":100,\"maxnumfaces\":200,"
                         "\"showtop\":true,\"build_shapes\":1,\"nsegm\":0,\"drawopt\":\"x\"}"));
   printf("%d %d %d %s\n", d.GetVisLevel(), d.GetMaxVisNodes(), d.GetTopVisible(), d.GetDrawOptions().c_str());
   d.SavePrimitive(std::cout, "desc");
}
