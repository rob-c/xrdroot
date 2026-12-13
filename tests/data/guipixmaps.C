// Images and the pictures of a list tree, in batch mode: run with root -b -q -l.
// data/guipixmaps.txt is what ROOT 6.40.04 printed.
void told(const TGPicture *pic)
{
   if (pic)
      printf("%s %d x %d, picture %lu mask %lu scaled %d\n", pic->GetName(), pic->GetWidth(), pic->GetHeight(),
             pic->GetPicture(), pic->GetMask(), pic->IsScaled());
   else
      printf("no picture\n");
}

const char *icon[] = {"4 3 2 1", "  c None", "x c #FF0000", "x  x", " xx ", "x  x"};
const char *none[] = {nullptr};

void guipixmaps()
{
   auto img = TImage::Create();
   printf("%lu\n", img->GetMask());
   double all[6] = {0, 0.2, 0.4, 0.6, 0.8, 1};
   img->SetImage(all, 3, 2);
   printf("%d %d %d\n", img->IsValid(), img->GetWidth(), img->GetHeight());
   auto pixmap = img->GetPixmap(), mask = img->GetMask();
   printf("%lu %lu\n", pixmap, mask);
   auto pool = gClient->GetPicturePool();
   told(pool->GetPicture("mine"));
   auto mine = pool->GetPicture("mine", pixmap, mask);
   told(mine);
   told(pool->GetPicture("mine__1x1"));
   printf("%d %d\n", pool->GetPicture("mine__1x1") == mine, gClient->GetPicture("mine__1x1") == mine);
   printf("%d\n", pool->GetPicture("mine", pixmap, mask) == mine);
   told(pool->GetPicture("other", (Pixmap_t)7, (Pixmap_t)8));
   mine->Print();
   pool->FreePicture(mine);
   mine->Print();
   auto brief = pool->GetPicture("brief", pixmap);
   pool->FreePicture(brief);
   told(pool->GetPicture("brief__1x1"));
   told(pool->GetPictureOrEmpty("nothing"));
   printf("%s\n", TGPicture::HashName("a", 3, 4));

   auto data = pool->GetPicture("data", (char **)icon);
   told(data);
   printf("%d %d\n", pool->GetPicture("data", (char **)icon) == data, pool->GetPicture(data->GetName()) == nullptr);
   printf("%d\n", pool->GetPicture("data", (char **)none) == nullptr);

   auto f = new TGMainFrame(gClient->GetRoot(), 100, 100);
   auto canvas = new TGCanvas(f, 150, 100);
   auto tree = new TGListTree(canvas, kHorizontalFrame);
   tree->Associate(f);
   auto base = tree->AddItem(nullptr, "Base");
   auto one = tree->AddItem(base, "one", img, mine, mine);
   auto two = tree->AddItem(base, "two");
   printf("%d %d\n", base->IsOpen(), one->IsDNDSource());
   tree->SetToolTipItem(one, "a tip");
   printf("%s|%s\n", one->GetTipText(), two->GetTipText());
   tree->OpenItem(base);
   one->SetDNDSource(kTRUE);
   tree->GetFirstItem()->SetDNDTarget(kTRUE);
   printf("%d %d %d %d\n", base->IsOpen(), one->IsDNDSource(), one->IsDNDTarget(), base->IsDNDTarget());
   printf("%d %d\n", tree->GetFirstItem() == base, one->GetUserData() == img);
   tree->CloseItem(base);
   printf("%d\n", base->IsOpen());
   f->DontCallClose();
}
