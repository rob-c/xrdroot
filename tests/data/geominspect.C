// Every solid of TGeo as InspectShape describes it, and those with a size left to their mother.
void shown(TGeoShape *s) { s->InspectShape(); printf("run-time %d\n", s->IsRunTimeShape()); }
void geominspect()
{
   TGeoManager::SetVerboseLevel(0);
   new TGeoManager("g", "g");
   double corners[] = {-30, -25, -25, 25, 5, 25, 25, -25, -28, -23, -23, 27, 23, 27, 13, -27};
   double origin[] = {1, 2, 3};
   auto pcon = new TGeoPcon("pcon", 10, 90, 3);
   pcon->DefineSection(0, -3, 1, 2); pcon->DefineSection(1, 0, 1, 3); pcon->DefineSection(2, 4, .5, 1);
   auto pgon = new TGeoPgon("pgon", 0, 360, 6, 2);
   pgon->DefineSection(0, -3, 1, 2); pgon->DefineSection(1, 3, 1, 3);
   auto xtru = new TGeoXtru(2); xtru->SetName("xtru");
   double x[] = {0, 0, 3, 3}, y[] = {0, 2, 2, 0};
   xtru->DefinePolygon(4, x, y); xtru->DefineSection(0, -1, 0, 0, 1); xtru->DefineSection(1, 2, .5, .25, 2);
   new TGeoBBox("A", 1, 2, 3); new TGeoTube("B", 0, 1, 5);
   std::vector<TGeoShape *> all{new TGeoBBox("box", 1, 2, 3, origin), new TGeoBBox(1, 2, 3), new TGeoArb8("arb", 20, corners),
      new TGeoTrap("trap", 5, 10, 20, 3, 2, 1, 5, 4, 3, 2, 5), new TGeoTrap("flat", 5, 0, 0, 3, 2, 2, 0, 3, 2, 2, 0), new TGeoGtra("gtra", 5, 10, 20, 15, 3, 2, 1, 5, 4, 3, 2, 5),
      new TGeoTrd1("trd1", 1, 2, 3, 4), new TGeoTrd2("trd2", 1, 2, 3, 4, 5), new TGeoPara("para", 1, 2, 3, 30, 15, 30),
      new TGeoTube("tube", 1, 2, 3), new TGeoTubeSeg("tubs", 1, 2, 3, -30, 45), new TGeoCtub("ctub", 1, 2, 3, 30, 80, 0, 0, -1, 0, .6, .8),
      new TGeoCone("cone", 5, 1, 2, 3, 4), new TGeoConeSeg("cons", 5, 1, 2, 3, 4, -20, 70), new TGeoSphere("sph", 1, 2, 10, 80, 20, 100),
      new TGeoTorus("tor", 10, 1, 2, 20, 90), new TGeoEltu("eltu", 1, 2, 3), new TGeoParaboloid("parab", 1, 2, 3), new TGeoHype("hype", 1, 10, 3, 20, 4),
      pcon, pgon, xtru, new TGeoCompositeShape("comp", "A+B"),
      new TGeoBBox("rbox", -1, 2, 3), new TGeoTrap("rtrap", -5, 10, 20, 3, 2, 1, 5, 4, 3, 2, 5), new TGeoTrd1("rtrd1", 1, -2, 3, 4), new TGeoTrd2("rtrd2", 1, 2, -3, 4, 5),
      new TGeoPara("rpara", -1, 2, 3, 30, 15, 30), new TGeoTube("rtube", 1, -2, 3), new TGeoTubeSeg("rtubs", 1, -2, 3, 30, 45), new TGeoCtub("rctub", -1, 2, 3, 30, 80, 0, 0, -1, 0, .6, .8),
      new TGeoCone("rcone", -5, 1, 2, 3, 4), new TGeoConeSeg("rcons", 3, -26, -27, -26, -27, 0, 70), new TGeoTorus("rtor", 10, -1, 2, 20, 90), new TGeoEltu("reltu", -1, 2, 3), new TGeoHype("rhype", 1, 10, 3, 20, -4)
   };
   for (auto s : all) shown(s);
}
