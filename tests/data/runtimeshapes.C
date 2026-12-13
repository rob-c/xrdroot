// Solids with a size below zero, which is the mother's to say, found when the geometry is closed.
void runtimeshapes()
{
   auto geom = new TGeoManager("run", "run-time shapes");
   auto medium = new TGeoMedium("m", 1, new TGeoMaterial("v", 0, 0, 0));
   auto top = geom->MakeBox("top", medium, 10, 20, 30);
   geom->SetTopVolume(top);
   auto box = geom->MakeBox("box", medium, -1, 2, -1);
   printf("%s %d\n", box->ClassName(), box->GetShape()->IsRunTimeShape());
   top->AddNode(box, 1, new TGeoTranslation(3, 4, 5));
   top->AddNode(box, 2);
   auto tube = geom->MakeTube("tube", medium, 0, 1, -1);
   top->AddNode(tube, 1);
   auto wide = geom->MakeTube("wide", medium, 0, -1, 3);
   top->AddNode(wide, 1);
   auto cone = geom->MakeCone("cone", medium, 5, 1, 2, 3, 4);
   auto inner = geom->MakeCone("inner", medium, -5, 1, -2, 3, 3.5);
   cone->AddNode(inner, 1);
   top->AddNode(cone, 1);
   auto cons = geom->MakeCons("cons", medium, 5, 1, 2, 3, 4, 0, 70);
   auto in2 = geom->MakeCons("in2", medium, -5, -1, 2, 3, -4, 10, 50);
   cons->AddNode(in2, 1);
   top->AddNode(cons, 1);
   auto out = geom->MakeCons("out", medium, 5, -1, 2, 3, 4, 0, 70);
   top->AddNode(out, 1);
   auto trd = geom->MakeTrd1("trd", medium, 1, 2, 3, 4);
   auto trdin = geom->MakeTrd1("trdin", medium, .5, 1, -3, 1);
   trd->AddNode(trdin, 1);
   top->AddNode(trd, 1);
   auto seg = geom->MakeTubs("seg", medium, 1, 2, 3, 0, 90);
   auto segin = geom->MakeTubs("segin", medium, -1, 2, -3, 10, 50);
   auto eltu = geom->MakeEltu("eltu", medium, 1, 2, -3);
   seg->AddNode(segin, 1);
   seg->AddNode(eltu, 1);
   top->AddNode(seg, 1);
   top->AddNode(geom->MakeTorus("torus", medium, 5, -1, 2, 0, 90), 1);
   top->AddNode(box, 3, new TGeoRotation("r", 10, 20, 30));
   top->AddNode(box, 4, new TGeoTranslation(30, 4, 5));
   geom->CloseGeometry();
   for (auto mother : {top, cone, cons, trd, seg})
      for (auto obj : *mother->GetNodes()) {
         auto node = (TGeoNode *)obj;
         printf("%s in %s: %s %d, ", node->GetName(), mother->GetName(), node->GetVolume()->ClassName(), node->GetVolume()->GetNumber());
         node->GetVolume()->GetShape()->InspectShape();
      }
}
