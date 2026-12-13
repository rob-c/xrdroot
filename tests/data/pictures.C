// What ROOT 6.40.04 makes of a picture, step by step: its size, the part shown and whether it has
// numbers in what is printed (pictures.txt), and its pixels in s00.png, s01.png ... whose
// checksums are in pictures.txt too, after the rest. Run as root -b -q -l pictures.C.
void say(const char *what, TImage *given)
{
   static int n = 0;
   TASImage *i = (TASImage *)given;
   if (!i->IsValid()) {
      printf("%s invalid\n", what);
      return;
   }
   UInt_t x, y, w, h;
   i->GetZoomPosition(x, y, w, h);
   printf("%s %u %u zoom %u %u %u %u values %d\n", what, i->GetWidth(), i->GetHeight(), x, y, w, h,
          i->GetVecArray() != nullptr);
   i->WriteImage(TString::Format("s%02d.png", n++));
}

void some(TArrayD *a, int k)
{
   printf("array %d %g %g\n", a->GetSize(), (*a)[0], (*a)[k]);
}

void shades(const char *what, const TImagePalette &p)
{
   printf("%s %u", what, p.fNumPoints);
   for (UInt_t k = 0; k < p.fNumPoints; k += 1 + p.fNumPoints / 6)
      printf(" %.4f:%04x%04x%04x%04x", p.fPoints[k], p.fColorAlpha[k], p.fColorRed[k], p.fColorGreen[k],
             p.fColorBlue[k]);
   printf("\n");
}

void from_numbers()
{
   Double_t v[96];
   for (int i = 0; i < 96; i++) v[i] = (i * 37) % 96;
   TASImage n("numbers", v, 12, 8);
   say("numbers", &n);
   some(n.GetArray(), 5);
   n.Zoom(2, 3, 4, 4); say("zoom", &n);
   n.Zoom(9, 9, 8, 0); say("zoom further", &n);
   n.UnZoom(); say("unzoom", &n);
   n.Zoom(2, 3, 4, 4); n.SetPalette(gHistImagePalette); say("palette", &n);
   printf("enabled %d\n", n.IsPaletteEnabled());
   n.Flip(90);
   n.Mirror(kTRUE);
   TASImage m(n); say("copy", &m);
   printf("%d %d\n", m.GetImageQuality(), m.GetConstRatio());
   TASImage *c = (TASImage *)n.Clone("c"); say("clone", c);
   printf("%s %s\n", c->GetName(), c->ClassName());
   n.StartPaletteEditor();
}

void shapes(TASImage &f)
{
   say("blank", &f);
   f.FillRectangle("#ff8040", 0, 0, 16, 9); say("filled", &f);
   f.FillRectangle("#10a020", 3, 2, 5, 4);
   f.DrawLine(0, 0, 15, 8, "#000000", 1);
   f.DrawLine(1, 7, 9, 7, "#0000ff", 2); say("lines", &f);
   f.DrawRectangle(9, 1, 5, 4, "#ffffff", 1);
   f.DrawBox(2, 2, 6, 6, "#222222", 1, 1);
   f.DrawBox(10, 3, 14, 3, "#aa0000");
   f.DrawBox(0, 6, 4, 8, "#aa00aa");
   f.PutPixel(1, 1, "#123456"); say("boxes", &f);
   f.WriteImage("f.png");
   TASImage o; o.DrawBox(3, 4, 13, 9, "#ff00ff"); say("a box on nothing", &o);
   TASImage q; q.FillRectangle("#ff00ff", 4, 4, 0, 5); say("a rectangle on nothing", &q);
}

void sizes()
{
   TASImage g("f.png");
   printf("%s\n", g.GetName());
   g.Flip(90); say("flip 90", &g);
   g.Flip(180); say("flip 180", &g);
   g.Flip(270); say("flip 270", &g);
   g.Mirror(kTRUE); say("mirror", &g);
   g.Mirror(kFALSE); say("mirror across", &g);
   g.Scale(20, 11); say("scale", &g);
   g.Tile(30, 30); say("tile", &g);
   g.Crop(3, 4, 10, 12); say("crop", &g);
   g.Pad("#00ff00", 1, 2, 3, 4); say("pad", &g);
   g.Crop(0, 0, 100, 100);
   TASImage e; e.Pad("#0000ff", 2, 2, 2, 2); say("pad round nothing", &e);
}

void colours(TASImage &f)
{
   TASImage k;
   k.Gradient(0, "#ff0000 #0000ff", 0, 0, 0, 30, 10); say("gradient", &k);
   k.Gradient(90, "#ff0000 #00ff00 #0000ff", "0 0.3 1", 5, 2, 10, 6); say("gradient 90", &k);
   k.Gradient(45, "bad worse #0000ff"); say("gradient of one", &k);
   k.Gradient(200, "#ff0000");
   k.Gradient(180, "#ff0000 #0000ff"); say("gradient 180", &k);
   k.Bevel(2, 2, 20, 6); say("bevel", &k);
   k.Bevel(2, 2, 20, 6, "#ffdddddd", "#ff555555", 2, kTRUE); say("bevel pressed", &k);
   TASImage b; b.Bevel(0, 0, 30, 20); say("bevel on nothing", &b);
   k.Merge(&f, "alphablend", 3, 1); say("merge", &k);
   k.Merge(&f, "add", 8, 1); say("merge add", &k);
   k.HSV(0, 360, 90, 10, 5); say("hsv", &k);
   k.HSV(0, 360, 0, 0, 0); say("hsv of nothing", &k);
   k.HSV(100, 40, 50, 0, 0, 2, 2, 8, 6); say("hsv of a part", &k);
   k.Gray(kTRUE); say("grey", &k);
   printf("%d\n", k.IsGray());
   k.Gray(kFALSE); say("in colour", &k);
   k.Vectorize(8); say("vectorised", &k);
   some(k.GetArray(), 40);
   some(f.GetArray(), 40);
   some(f.GetArray(0, 0, 0), 40);
   some(f.GetArray(8, 3), 20);
   f.StartPaletteEditor();
   f.SetName("f");
   f.ls();
}

void nothing()
{
   TImage *none = TImage::Open("nothere.png");
   say("none", none);
   none->Scale(1, 1);
   none->Tile(1, 1);
   none->Crop();
   none->Flip();
   none->Mirror();
   none->Zoom(1, 1, 1, 1);
   none->UnZoom();
   none->GetArgbArray();
   none->GetRgbaArray();
   none->GetVecArray();
   none->GetArray();
   none->Draw();
   none->WriteImage("x.png");
   none->Gray();
   none->SetPalette(0);
   none->StartPaletteEditor();
   none->Clone();
   none->FromPad(nullptr);
   TASImage f(3, 2);
   f.WriteImage("x");
   f.WriteImage("");
   f.WriteImage("x.nosuch");
}

void palettes()
{
   shades("default", TASImage(1, 1).GetPalette());
   shades("histogram", *gHistImagePalette);
   shades("web", *gWebImagePalette);
   int own[] = {2, 3, 4};
   shades("own", TImagePalette(3, own));
   shades("old", TImagePalette(0, 0));
   shades("rainbow", TImagePalette(1, 0));
   shades("few", TImagePalette(20, 0));
   shades("deep sea", TImagePalette(60, 0));
   shades("copy", TImagePalette(TImagePalette(3, own)));
   printf("%d %d %d\n", gHistImagePalette->FindColor(200, 10, 10), gWebImagePalette->FindColor(200, 10, 10),
          TImagePalette(3, own).GetRootColors()[1]);
}

void pictures()
{
   from_numbers();
   TASImage f(16, 9);
   shapes(f);
   sizes();
   colours(f);
   nothing();
   palettes();
}
