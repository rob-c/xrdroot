// A small geometry placing a volume by every kind of matrix, and dividing two, written to a
// file - with where ROOT puts every node in the world, for the reader to be checked against.
void mkplaced() {
   TGeoManager *g = new TGeoManager("placed", "placements of every kind");
   TGeoMedium *vacuum = new TGeoMedium("Vacuum", 1, new TGeoMaterial("Vacuum", 0, 0, 0));
   TGeoMedium *iron = new TGeoMedium("Iron", 2, new TGeoMaterial("Iron", 55.85, 26, 7.87));
   TGeoMedium *gas = new TGeoMedium("ArgonGas", 3, new TGeoMaterial("ArgonGas", 39.95, 18, 0.0018));
   TGeoMaterial *glass = new TGeoMaterial("Glass", 28.09, 14, 2.5);
   glass->SetTransparency(50);
   TGeoMedium *seen = new TGeoMedium("Glass", 4, glass);
   TGeoVolume *top = g->MakeBox("TOP", vacuum, 100, 100, 100);
   g->SetTopVolume(top);
   TGeoVolume *box = g->MakeBox("BOX", iron, 5, 3, 2);
   box->SetLineColor(kRed);
   box->SetLineStyle(2);
   box->SetLineWidth(3);
   box->SetFillColor(kBlue);
   top->AddNode(box, 1, new TGeoTranslation(20, 0, 0));
   top->AddNode(box, 2, new TGeoRotation("r1", 30, 40, 50));
   top->AddNode(box, 3, new TGeoCombiTrans(-20, 10, 5, new TGeoRotation("r2", 90, 45, 0)));
   TGeoHMatrix *h = new TGeoHMatrix("h");
   h->RotateZ(15);
   h->SetDx(0);
   h->SetDy(-30);
   h->SetDz(10);
   top->AddNode(box, 4, h);
   TGeoVolume *tube = g->MakeTube("TUBE", gas, 10, 20, 15);
   top->AddNode(tube, 1, new TGeoTranslation(0, 0, 50));
   tube->Divide("PHIS", 2, 6, 0, 60);
   TGeoVolume *slab = g->MakeBox("SLAB", seen, 30, 30, 20);
   top->AddNode(slab, 1, new TGeoTranslation(0, 0, -50));
   slab->Divide("ZSLICE", 3, 4, -20, 10);
   TGeoVolume *hidden = g->MakeBox("HIDDEN", iron, 1, 1, 1);
   hidden->SetVisibility(kFALSE);
   top->AddNode(hidden, 1, new TGeoTranslation(-50, -50, 0));
   g->CloseGeometry();
   g->Export("geom-placed-6.40.root");
   FILE *out = fopen("geom-placed-6.40.txt", "w");
   TGeoIterator next(top);
   TGeoNode *node;
   TString path;
   while ((node = next())) {
      next.GetPath(path);
      const TGeoMatrix *m = next.GetCurrentMatrix();
      const Double_t *t = m->GetTranslation();
      const Double_t *r = m->GetRotationMatrix();
      fprintf(out, "%s %d", path.Data(), node->GetNumber());
      for (Int_t i = 0; i < 9; ++i) fprintf(out, " %.9f", r[i]);
      fprintf(out, " %.9f %.9f %.9f\n", t[0], t[1], t[2]);
   }
   fclose(out);
}
