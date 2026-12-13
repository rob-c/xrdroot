// One of everything a geometry made in memory may hold, written to a ROOT file: run by ROOT
// 6.40.04 for geowritten-6.40.root, and by the tests for a file that has to say the same.
void geowritten(const char *out = "geowritten-6.40.root")
{
   TGeoManager::SetVerboseLevel(0);
   auto g = new TGeoManager("written", "one of everything");
   auto al = new TGeoMaterial("Al", 26.98, 13, 2.7);
   auto water = new TGeoMixture("Water", 2, 1.);
   water->AddElement(g->GetElementTable()->FindElement("H"), 2);
   water->AddElement(g->GetElementTable()->FindElement("O"), 1);
   auto alloy = new TGeoMixture("Alloy", 2, 5.);
   alloy->AddElement(55.845, 26, 0.75);
   alloy->AddElement(58.6934, 28, 0.25);
   alloy->SetTransparency(40);
   auto uranium = new TGeoElement("U", "enriched", 2);
   uranium->AddIsotope(new TGeoIsotope("U235", 92, 235, 235.04), 0.2);
   uranium->AddIsotope(new TGeoIsotope("U238", 92, 238, 238.05), 0.8);
   auto fuel = new TGeoMaterial("Fuel", uranium, 18.9);
   auto med = new TGeoMedium("Al", 1, al);
   Double_t par[10] = {1, 0, 10, 2, 0, 0, 0, 0, 0, 0};
   auto wet = new TGeoMedium("Water", 2, water, par);
   auto hard = new TGeoMedium("Alloy", 3, alloy);
   auto hot = new TGeoMedium("Fuel", 4, fuel);

   auto top = g->MakeBox("TOP", med, 100, 100, 100);
   g->SetTopVolume(top);
   std::vector<TGeoVolume *> v;
   Double_t corners[16] = {-1, -1, -1, 1, 1, 1, 1, -1, -2, -2, -2, 2, 2, 2, 2, -2};
   v.push_back(g->MakeArb8("ARB", med, 5, corners));
   v.push_back(g->MakePara("PARA", med, 1, 2, 3, 10, 10, 10));
   v.push_back(g->MakeSphere("SPHERE", wet, 1, 2, 10, 100, 10, 200));
   v.push_back(g->MakeSphere("BALL", wet, 0, 2));
   v.push_back(g->MakeTorus("TORUS", med, 10, 1, 2));
   v.push_back(g->MakeTorus("BEND", med, 10, 0, 2, 20, 100));
   v.push_back(g->MakeTube("TUBE", hard, 1, 2, 3));
   v.push_back(g->MakeTubs("TUBS", med, 1, 2, 3, -20, 100));
   v.push_back(g->MakeEltu("ELTU", med, 1, 2, 3));
   v.push_back(g->MakeHype("HYPE", med, 1, 10, 2, 20, 3));
   v.push_back(g->MakeParaboloid("PARABOLOID", med, 1, 2, 3));
   v.push_back(g->MakeCtub("CTUB", med, 1, 2, 3, 10, 100, 0, 0, -1, 0, 0, 1));
   v.push_back(g->MakeCone("CONE", med, 3, 1, 2, 1, 3));
   v.push_back(g->MakeCons("CONS", med, 3, 1, 2, 1, 3, 10, 100));
   auto pcon = g->MakePcon("PCON", med, 30, 200, 3);
   ((TGeoPcon *)pcon->GetShape())->DefineSection(0, -1, 1, 2);
   ((TGeoPcon *)pcon->GetShape())->DefineSection(1, 1, 0.5, 2.5);
   ((TGeoPcon *)pcon->GetShape())->DefineSection(2, 4, 1, 3);
   v.push_back(pcon);
   auto pgon = g->MakePgon("PGON", hot, 0, 360, 6, 2);
   ((TGeoPcon *)pgon->GetShape())->DefineSection(0, -1, 1, 2);
   ((TGeoPcon *)pgon->GetShape())->DefineSection(1, 1, 1, 2);
   v.push_back(pgon);
   v.push_back(g->MakeTrd1("TRD1", med, 1, 2, 3, 4));
   v.push_back(g->MakeTrd2("TRD2", med, 1, 2, 3, 4, 5));
   v.push_back(g->MakeTrap("TRAP", med, 30, 15, 30, 15, 10, 10, 0, 20, 10, 5, 0));
   v.push_back(g->MakeGtra("GTRA", med, 30, 15, 30, 10, 15, 10, 10, 0, 20, 10, 5, 0));
   auto xtru = g->MakeXtru("XTRU", med, 2);
   Double_t px[4] = {0, 0, 1, 1}, py[4] = {0, 1, 1, 0};
   ((TGeoXtru *)xtru->GetShape())->DefinePolygon(4, px, py);
   ((TGeoXtru *)xtru->GetShape())->DefineSection(0, -1);
   ((TGeoXtru *)xtru->GetShape())->DefineSection(1, 1, 0.5, 0, 2);
   v.push_back(xtru);
   auto facets = new TGeoTessellated("FACETS", 4);
   using Vertex = ROOT::Geom::Vertex_t;
   Vertex a(0, 0, 0), b(0, 1, 0), c(1, 0, 0), d(0, 0, 1);
   facets->AddFacet(a, b, c);
   facets->AddFacet(a, c, d);
   facets->AddFacet(a, d, b);
   facets->AddFacet(c, b, d);
   facets->CloseShape();
   v.push_back(new TGeoVolume("TESS", facets, med));
   new TGeoBBox("A", 1, 1, 1);
   new TGeoTube("B", 0, 0.5, 2);
   auto aside = new TGeoTranslation("aside", 1, 0, 0);
   aside->RegisterYourself();
   v.push_back(new TGeoVolume("LESS", new TGeoCompositeShape("less", "A-B:aside"), med));
   v.push_back(new TGeoVolume("NEST", new TGeoCompositeShape("nest", "(A+B:aside)*A"), med));
   auto wider = new TGeoScale("wider", 1, 2, 3);
   wider->RegisterYourself();
   (new TGeoHMatrix(*wider))->RegisterYourself();

   auto turn = new TGeoRotation("turn", 10, 20, 30);
   Int_t i = 0;
   for (auto one : v) {
      TGeoMatrix *at = turn;
      if (i % 3 == 0)
         at = new TGeoTranslation(5 * i - 50, 0, 0);
      if (i % 3 == 1)
         at = new TGeoCombiTrans(5 * i - 50, 0, 0, turn);
      top->AddNode(one, ++i, at);
   }
   v[1]->SetVisibility(kFALSE);
   v[2]->SetLineColor(kRed);
   v[2]->SetLineWidth(3);
   v[2]->SetFillColor(kBlue);
   auto mirror = new TGeoHMatrix(*turn);
   mirror->ReflectZ(kTRUE);
   top->AddNode(v[0], 77, mirror);
   auto group = g->MakeVolumeAssembly("GROUP");
   group->AddNode(v[6], 1, new TGeoTranslation(0, 3, 0));
   group->AddNode(v[6], 2);
   top->AddNode(group, 1, new TGeoTranslation(0, 0, 50));
   auto room = g->MakeBox("ROOM", wet, 10, 10, 10);
   room->AddNodeOverlap(v[6], 1, new TGeoTranslation(1, 0, 0));
   room->AddNode(v[6], 2, new TGeoTranslation(-5, 0, 0));
   room->AddNodeOverlap(v[12], 3);
   top->AddNode(room, 1, new TGeoTranslation(0, 50, 0));

   g->AddProperty("yield", 1.5);
   g->AddProperty("leak", -2);
   auto table = new TGDMLMatrix("index", 2, 2);
   table->SetMatrixAsString("1 1.33 2 1.35");
   table->Set(0, 0, 1);
   table->Set(0, 1, 1.33);
   table->Set(1, 0, 2);
   table->Set(1, 1, 1.35);
   g->AddGDMLMatrix(table);
   water->AddProperty("RINDEX", "index");
   water->AddConstProperty("YIELD", "yield");
   auto shine = new TGeoOpticalSurface("shine", TGeoOpticalSurface::kMunified, TGeoOpticalSurface::kFground,
                                       TGeoOpticalSurface::kTdielectric_metal, 0.5);
   shine->AddProperty("RINDEX", "index");
   g->AddOpticalSurface(shine);
   g->AddSkinSurface(new TGeoSkinSurface("skin", "shine", shine, room));
   g->AddBorderSurface(new TGeoBorderSurface("edge", "shine", shine, room->GetNode(0), room->GetNode(1)));
   g->CloseGeometry();
   g->Export(out);
}
