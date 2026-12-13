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

void eve7_geometry_phy()
{
   mkgeo();
   ROOT::RGeomDescription d;
   d.Build(gGeoManager);
   d.SetJsonComp(3);
   auto sh = [&](const char *w) { printf("%s %s\n", w, d.ProduceJson().c_str()); };
   d.SetPhysNodeVisibility(std::vector<std::string>{"T_1", "B_2"}, false);
   sh("a");
   d.SetPhysNodeVisibility(std::vector<std::string>{"T_1", "B_2", "C_1"}, true);
   sh("b");
   d.SetPhysNodeVisibility(std::vector<std::string>{"T_1", "B_2", "C_1", "P_1"}, true);
   sh("c");
   printf("%d\n", d.SetPhysNodeVisibility(std::vector<std::string>{"T_1", "B_2"}, true));
   sh("d");
   d.ClearAllPhysVisibility();
   d.SetPhysNodeVisibility(std::vector<std::string>{"T_1", "I_1"}, true);
   sh("e");
   d.SetPhysNodeVisibility(std::vector<std::string>{"T_1", "B_1"}, true);
   sh("f");
   d.SetVisLevel(1);
   sh("g");
   d.SetVisLevel(4);
   d.ClearAllPhysVisibility();
   d.SetPhysNodeVisibility(std::vector<std::string>{"T_1"}, false);
   sh("h");
   printf("%d %d %d\n", d.SetPhysNodeVisibility(std::vector<std::string>{"T_1"}, false),
          d.SetPhysNodeVisibility(std::vector<std::string>{"T_1", "x"}, false),
          d.ClearPhysNodeVisibility(std::vector<std::string>{"T_1", "x"}));
   d.ClearAllPhysVisibility();
   gGeoManager->GetVolume("P")->SetVisibility(false);
   d.Build(gGeoManager);
   sh("i");
   d.SetPhysNodeVisibility(std::vector<std::string>{"T_1", "B_1", "C_1", "P_1"}, true);
   sh("j");
   d.SetVisLevel(3);
   sh("k");
   d.SetVisLevel(2);
   sh("l");
   printf("%s\n", d.ProcessBrowserRequest(
                      "{\"_typename\":\"ROOT::RBrowserRequest\",\"path\":[\"T_1\",\"B_1\",\"C_1\"],\"first\":0,"
                      "\"number\":10,\"sort\":\"\",\"reverse\":false,\"hidden\":false,\"reload\":false,\"regex\":\"\"}")
                     .c_str());
   d.SelectTop({"T_1", "B_2"});
   printf("%s\n", d.ProcessBrowserRequest(
                      "{\"_typename\":\"ROOT::RBrowserRequest\",\"path\":[\"T_1\"],\"first\":0,\"number\":10,\"sort\":"
                      "\"\",\"reverse\":false,\"hidden\":false,\"reload\":false,\"regex\":\"\"}")
                     .c_str());
   printf("%d\n", d.SelectTop({"T_1", "nn"}));
   sh("m");
   d.SetPreferredOffline(true);
   printf("%s\n",
          d.ProcessBrowserRequest("{\"_typename\":\"ROOT::RBrowserRequest\",\"path\":[],\"first\":1,\"number\":10,"
                                  "\"sort\":\"\",\"reverse\":false,\"hidden\":false,\"reload\":false,\"regex\":\"\"}")
             .c_str());
   printf("%s\n", d.ProcessBrowserRequest(
                      "{\"_typename\":\"ROOT::RBrowserRequest\",\"path\":[\"zz\"],\"first\":0,\"number\":10,\"sort\":"
                      "\"\",\"reverse\":false,\"hidden\":false,\"reload\":false,\"regex\":\"\"}")
                     .c_str());
}
