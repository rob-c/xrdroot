// What ROOT 6.40.04 answers when its geometry navigator is asked one thing at a time, printed for
// tests/test_pyroot_geom_navigation.py as geoquestions-6.40.txt, on an arm64 Mac:
//
//     root.exe -l -b -q geoquestions.C > geoquestions-6.40.txt
//
// Every number is one that can be worked out by hand: a row of boxes as wide as what holds them,
// asked before the geometry is closed, when they are tried one by one, and after, by slices.

void where(const char *what, TGeoNode *node)
{
   auto nav = gGeoManager->GetCurrentNavigator();
   const double *p = nav->GetCurrentPoint();
   printf("%s: %s in '%s' level %d step %.17g at (%.17g %.17g %.17g) in %d out %d edge %d outside %d same %d\n", what,
          node ? node->GetName() : "-", nav->GetPath(), nav->GetLevel(), nav->GetStep(), p[0], p[1], p[2],
          nav->IsStepEntering(), nav->IsStepExiting(), nav->IsOnBoundary(), nav->IsOutside(), nav->IsSameLocation());
}

void ask()
{
   auto g = gGeoManager;
   auto nav = g->GetCurrentNavigator();
   where("find a slab", g->FindNode(-21, 1, 1));
   where("find it again", g->FindNode(-22, 1, 1));
   where("find what holds it", g->FindNode(-17, 1, 1));
   where("find nothing", g->FindNode(-170, 1, 1));
   where("from outside", g->InitTrack(-60, 1, 1, 1, 0, 0));
   printf("safety %.17g\n", g->Safety());
   where("look", g->FindNextBoundary());
   where("too short to reach", g->FindNextBoundary(5));
   where("step too short", g->FindNextBoundaryAndStep(5));
   where("step", g->FindNextBoundaryAndStep());
   where("within", g->InitTrack(-17, 1, 1, 1, 0, 0));
   where("look a little", g->FindNextBoundary(.5));
   where("look further", g->FindNextBoundary(2));
   where("look far", g->FindNextBoundary(50));
   where("look from an edge", g->FindNextBoundary(50, "", true));
   where("look at a slab", g->FindNextBoundary(TGeoShape::Big(), "/TOP_1/row_1/slab_4"));
   where("look at where it is", g->FindNextBoundary(TGeoShape::Big(), "/TOP_1/row_1"));
   where("look at nothing", g->FindNextBoundary(TGeoShape::Big(), "/TOP_1/none_1"));
   where("step a little", g->FindNextBoundaryAndStep(.5, true));
   where("step a little more", g->FindNextBoundaryAndStep(.25, true));
   where("step no way", g->FindNextBoundaryAndStep(0, true));
   for (int i = 0; i < 4; i++)
      where("step on", g->FindNextBoundaryAndStep());
   where("back", g->InitTrack(17, 1, 1, -1, 0, 0));
   for (int i = 0; i < 14; i++)
      where("step back", g->FindNextBoundaryAndStep());
   where("across", g->InitTrack(1, -9, 9, 0, 1, 0));
   for (int i = 0; i < 3; i++)
      where("step across", g->FindNextBoundaryAndStep());
   where("slanting", g->InitTrack(-25, -9, 9, .8, .6, 0));
   for (int i = 0; i < 9; i++)
      where("step aslant", g->FindNextBoundaryAndStep());
   where("on a surface", g->InitTrack(30, 0, 0, 1, 0, 0));
   where("step off", g->FindNextBoundaryAndStep());

   printf("cd %d\n", g->cd("/TOP_1/row_1/slab_2"));
   double a[3] = {1, 2, 3}, b[3], c[3];
   nav->LocalToMaster(a, b);
   nav->MasterToLocal(b, c);
   printf("there (%g %g %g) and back (%g %g %g)\n", b[0], b[1], b[2], c[0], c[1], c[2]);
   nav->LocalToMasterVect(a, b);
   nav->MasterToLocalVect(b, c);
   printf("along (%g %g %g) and back (%g %g %g)\n", b[0], b[1], b[2], c[0], c[1], c[2]);
   printf("node %s volume %s mother %s above %s none %d\n", g->GetCurrentNode()->GetName(),
          g->GetCurrentVolume()->GetName(), g->GetMother()->GetName(), nav->GetMother(2)->GetName(),
          nav->GetMother(3) != nullptr);
   nav->GetCurrentMatrix()->Print();
   nav->PushPath();
   g->CdUp();
   printf("up %s\n", g->GetPath());
   g->CdUp();
   g->CdUp();
   printf("top %s\n", g->GetPath());
   g->CdDown(0);
   printf("down %s\n", g->GetPath());
   nav->PopPath();
   printf("popped %s\n", g->GetPath());
   printf("popped again %d %s\n", nav->PopPath(), g->GetPath());
   printf("wrong %d", g->cd("/TOP_1/row_1/none_3"));
   printf(" %s check %d %d\n", g->GetPath(), g->CheckPath("/TOP_1/row_1"), g->CheckPath("/TOP_1/none_1"));
}

void geoquestions()
{
   for (int turned = 0; turned < 2; turned++) {
      auto g = new TGeoManager("g", "g");
      auto air = new TGeoMedium("air", 1, new TGeoMaterial("air", 0, 0, 0));
      auto top = g->MakeBox("TOP", air, 40, 40, 40), row = g->MakeBox("row", air, 30, 10, 10);
      auto slab = g->MakeBox("slab", air, 2, 10, 10);
      g->SetTopVolume(top);
      for (int i = 0; i < 6; i++)
         row->AddNode(slab, i, new TGeoTranslation(8 * i - 20, 0, 0));
      top->AddNode(row, 1, turned ? new TGeoCombiTrans(0, 0, 0, new TGeoRotation("half", 180, 0, 0)) : nullptr);
      if (turned)
         g->CloseGeometry();
      ask();
   }
}
