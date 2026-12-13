// What ROOT 6.40.04's geometry navigator answers, printed for tests/test_pyroot_geom_navigation.py
// as geonavigation-6.40.txt, on an arm64 Mac:
//
//     root.exe -l -b -q geonavigation.C > geonavigation-6.40.txt
//
// Two geometries, the second under a top volume that is an assembly: staves of turned chips in two
// barrels, and a plate that may overlap them. Rays are followed as it was built, after nodes were
// aligned at every depth, with a parallel world that finds what it reaches into or is told, and
// drawn.

void ray(double x, double y, double z, double a, double b, double c)
{
   gGeoManager->InitTrack(x, y, z, a, b, c);
   printf("ray %s safe %.17g\n", gGeoManager->GetPath(), gGeoManager->Safety());
   for (int i = 0; i < 12; i++) {
      TGeoNode *next = gGeoManager->FindNextBoundary();
      printf("  %s %.17g", next ? next->GetName() : "-", gGeoManager->GetStep());
      TGeoNode *node = gGeoManager->FindNextBoundaryAndStep();
      const double *p = gGeoManager->GetCurrentPoint();
      printf(" %s %.17g (%.17g %.17g %.17g) %d%d%d\n", gGeoManager->GetPath(), gGeoManager->GetStep(), p[0], p[1],
             p[2], gGeoManager->IsStepEntering(), gGeoManager->IsStepExiting(), gGeoManager->IsOnBoundary());
      if (!node)
         break;
   }
}

void rays(const char *when)
{
   printf("== %s\n", when);
   for (int i = 1; i < 5; i++)
      ray(-35, i * 5 - 12.3, i - 2.1, 0.98, 0.1 * i - .2, 0.05);
   ray(.4, .3, -90, 0, 0, 1);
}

void build(bool assembled)
{
   auto g = new TGeoManager("g", "g");
   auto air = new TGeoMedium("air", 1, new TGeoMaterial("air", 0, 0, 0));
   auto si = new TGeoMedium("si", 2, new TGeoMaterial("si", 28, 14, 2));
   TGeoVolume *top = assembled ? (TGeoVolume *)new TGeoVolumeAssembly("TOP") : g->MakeBox("TOP", air, 60, 60, 60);
   g->SetTopVolume(top);
   auto chip = g->MakeBox("chip", si, 3, 4, .5), wire = g->MakeBox("wire", si, .2, 3, .2);
   chip->AddNode(wire, 1, new TGeoTranslation(1, 0, 0));
   auto stave = new TGeoVolumeAssembly("stave");
   for (int i = 0; i < 6; i++) {
      auto turn = new TGeoRotation(Form("turn%d", i), 0, 10 * i, 0);
      stave->AddNode(chip, i, new TGeoCombiTrans(i * 7. - 17, 0, i % 2, turn));
   }
   auto barrel = g->MakeBox("barrel", air, 30, 25, 20);
   for (int i = 0; i < 3; i++)
      barrel->AddNode(stave, i, new TGeoTranslation(0, i * 15. - 15, i * 3. - 3));
   auto support = new TGeoVolumeAssembly("support");
   support->AddNode(barrel, 1);
   top->AddNode(support, 1, new TGeoTranslation(0, 0, -10));
   top->AddNode(support, 2, new TGeoTranslation(0, 0, 35));
   top->AddNodeOverlap(g->MakeBox("plate", si, 40, 3, 3), 1, new TGeoTranslation(0, 1, -8));
   top->AddNodeOverlap(stave, 9, new TGeoTranslation(0, -40, 0));
   g->CloseGeometry();
}

TGeoPhysicalNode *align(const char *path, TGeoMatrix *to, TGeoShape *shape = nullptr)
{
   auto node = gGeoManager->MakePhysicalNode(path);
   printf("aligned %d", node->Align(to, shape));
   printf(" %s level %d in %s at %s\n", node->GetName(), node->GetLevel(), node->GetMother()->GetName(),
          gGeoManager->GetPath());
   return node;
}

void geonavigation()
{
   gROOT->SetWebDisplay("off"); // which has no parallel world, nor anything on the screen
   for (int assembled = 0; assembled < 2; assembled++) {
      build(assembled);
      rays("as built");
      auto chip = align("/TOP_1/support_1/barrel_1/stave_1/chip_2", new TGeoTranslation(-2, 3.5, 1.25));
      chip->Print();
      rays("a chip aligned");
      align("/TOP_1/support_1/barrel_1/stave_1", new TGeoCombiTrans(1, 2, 3, new TGeoRotation("q", 20, 30, 40)));
      align("/TOP_1/support_2", new TGeoTranslation(9, -3, 20));
      align("/TOP_1/support_2/barrel_1", new TGeoTranslation(-9, -3, 12), new TGeoBBox(31, 26, 21));
      rays("a stave, a support and a barrel aligned");
      printf("again %d\n", chip->Align(new TGeoTranslation(-4, 0, 2.25)));
      rays("the chip aligned again");
      gGeoManager->FindNode(0, 0, 0);
      gGeoManager->cd("/TOP_1/support_2/barrel_1");
      gGeoManager->MakePhysicalNode()->Print();

      auto world = gGeoManager->CreateParallelWorld("world");
      world->AddNode("/TOP_1/support_1/barrel_1/stave_1/chip_2");
      world->AddNode("/TOP_1/support_2/barrel_1/stave_2");
      world->AddNode("/TOP_1/plate_1");
      if (assembled) {
         world->AddOverlap("barrel");
         world->AddOverlap(gGeoManager->GetVolume("plate"), false);
      } else { // five or more nodes are searched by slices, and what they reach into is found
         for (int i = 3; i < 6; i++)
            world->AddNode(Form("/TOP_1/support_1/barrel_1/stave_2/chip_%d", i));
      }
      gGeoManager->SetUseParallelWorldNav(true);
      printf("closed %d used %d declared %d\n", world->IsClosed(), gGeoManager->IsParallelWorldNav(),
             world->IsUsingOverlaps());
      rays("with a parallel world");
      printf("detected %d\n", world->PrintDetectedOverlaps());
      double in[3] = {0, 1, -8}, out[3] = {50, 50, 50};
      printf("found %s, %d\n", world->FindNode(in)->GetName(), world->FindNode(out) != nullptr);
      gGeoManager->SetUseParallelWorldNav(false);

      auto top = gGeoManager->GetTopVolume();
      top->RandomRays(300, 0, 0, -30, "chip");
      top->RandomRays(300, 0, 0, -30);
      gGeoManager->GetVolume("barrel")->RandomRays(7);
      printf("top %s then %.17g\n", gGeoManager->GetTopVolume()->GetName(), gRandom->Rndm());
   }
}
