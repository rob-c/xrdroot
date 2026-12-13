// Where ROOT's layout managers put frames, in batch mode: run with root -b -q -l.
// data/guilayout.txt is what ROOT 6.40.04 printed.
TGMainFrame *window(UInt_t w = 10, UInt_t h = 10, UInt_t options = kVerticalFrame)
{
   return new TGMainFrame(gClient->GetRoot(), w, h, options);
}

void shown(TGCompositeFrame *f)
{
   f->MapSubwindows();
   f->Resize(f->GetDefaultSize());
   f->Print();
}

// Each hint of a child, in a line down a frame and in one across it, at its default size,
// larger and smaller than that.
void lines(UInt_t options)
{
   UInt_t hints[] = {kLHintsNormal, kLHintsTop | kLHintsRight, kLHintsCenterX, kLHintsCenterY,
                     kLHintsExpandX, kLHintsExpandY, kLHintsExpandX | kLHintsExpandY,
                     kLHintsBottom | kLHintsRight, kLHintsCenterX | kLHintsCenterY};
   for (auto one : hints) {
      auto f = window(10, 10, options);
      f->AddFrame(new TGFrame(f, 20, 14), new TGLayoutHints(one, 1, 2, 3, 4));
      f->AddFrame(new TGFrame(f, 31, 9));
      f->AddFrame(new TGFrame(f, 12, 40), new TGLayoutHints(one, 5, 0, 0, 7));
      f->AddFrame(new TGFrame(f, 25, 11), new TGLayoutHints(kLHintsExpandX | kLHintsExpandY));
      printf("hints %u\n", one);
      shown(f);
      f->Resize(150, 161);
      f->Print();
      f->Resize(33, 21);
      f->Print();
      f->HideFrame(((TGFrameElement *)f->GetList()->First())->fFrame);
      f->Print();
      printf("%d %d\n", f->GetDefaultWidth(), f->GetDefaultHeight());
   }
}

TGCompositeFrame *filled(TGCompositeFrame *in, UInt_t hints)
{
   for (int i = 0; i < 7; ++i)
      in->AddFrame(new TGFrame(in, 10 + 3 * i, 25 - 2 * i), new TGLayoutHints(hints, i, 0, 1, 0));
   return in;
}

void managers()
{
   UInt_t hints[] = {kLHintsNormal, kLHintsCenterX | kLHintsCenterY, kLHintsRight | kLHintsBottom,
                     kLHintsExpandX};
   for (auto one : hints) {
      for (int way = 0; way < 9; ++way) {
         auto f = window(90, 80, kVerticalFrame | kSunkenFrame);
         TGLayoutManager *m = nullptr;
         switch (way) {
         case 0: m = new TGRowLayout(f, 5); break;
         case 1: m = new TGColumnLayout(f, 4); break;
         case 2: m = new TGMatrixLayout(f, 0, 3, 6); break;
         case 3: m = new TGMatrixLayout(f, 2, 0, 3); break;
         case 4: m = new TGMatrixLayout(f, 4, 2, 2); break;
         case 5: m = new TGTileLayout(f, 8); break;
         case 6: m = new TGListLayout(f, 8); break;
         case 7: m = new TGListDetailsLayout(f, 2); break;
         case 8: m = new TGListDetailsLayout(f, 2, 70); break;
         }
         f->SetLayoutManager(m);
         filled(f, one);
         printf("way %d hints %u\n", way, one);
         f->Layout();
         f->Print();
         shown(f);
         f->Resize(64, 48);
         f->Print();
      }
   }
   for (UInt_t fixed : {(UInt_t)kFixedWidth, (UInt_t)kFixedHeight, (UInt_t)kFixedSize}) {
      for (int way = 0; way < 4; ++way) {
         auto f = window(90, 80, kVerticalFrame | fixed);
         if (way == 1)
            f->SetLayoutManager(new TGHorizontalLayout(f));
         if (way == 2)
            f->SetLayoutManager(new TGRowLayout(f));
         if (way == 3)
            f->SetLayoutManager(new TGColumnLayout(f, 1));
         filled(f, kLHintsNormal);
         printf("fixed %d %d %d\n", way, f->GetDefaultWidth(), f->GetDefaultHeight());
      }
   }
}

void table(bool same, UInt_t options)
{
   auto f = window(10, 10, options);
   auto t = new TGTableLayout(f, 4, 3, same, 2);
   f->SetLayoutManager(t);
   UInt_t fill = kLHintsFillX | kLHintsFillY;
   f->AddFrame(new TGFrame(f, 20, 10), new TGTableLayoutHints(0, 1, 0, 1, kLHintsNormal, 1, 2, 3, 4));
   f->AddFrame(new TGFrame(f, 90, 12), new TGTableLayoutHints(0, 2, 1, 2, fill | kLHintsExpandX));
   f->AddFrame(new TGFrame(f, 15, 70), new TGTableLayoutHints(2, 3, 0, 3, kLHintsCenterX | kLHintsCenterY | kLHintsExpandY));
   f->AddFrame(new TGFrame(f, 11, 13), new TGTableLayoutHints(1, 2, 2, 3, kLHintsRight | kLHintsBottom | kLHintsShrinkX));
   f->AddFrame(new TGFrame(f, 18, 17), new TGTableLayoutHints(1, 2, 3, 4, fill | kLHintsExpandX | kLHintsShrinkY, 2, 1));
   f->MapSubwindows();
   printf("table %d\n", same);
   f->Resize(200, 180);
   f->Print();
   printf("%d %d\n", f->GetDefaultWidth(), f->GetDefaultHeight());
   f->Resize(60, 50);
   f->Print();
   f->Resize(f->GetDefaultSize());
   f->Print();
}

void widgets()
{
   auto f = window();
   auto group = new TGGroupFrame(f, "A title");
   group->AddFrame(new TGLabel(group, "Some words"), new TGLayoutHints(kLHintsLeft, 3, 3, 3, 3));
   group->AddFrame(new TGLabel(group, "two\nlines"));
   group->AddFrame(new TGLabel(group, ""));
   group->AddFrame(new TGLabel(group, "a\ttab"));
   f->AddFrame(group, new TGLayoutHints(kLHintsExpandX, 2, 2, 2, 2));
   f->AddFrame(new TGGroupFrame(f, ""));
   f->AddFrame(new TGTextButton(f, "&Open editor...", 1));
   f->AddFrame(new TGCheckButton(f, "C&heck", 2));
   f->AddFrame(new TGRadioButton(f, "Radio", 3));
   f->AddFrame(new TGCheckButton(f, "", 2));
   f->AddFrame(new TGRadioButton(f, "", 3));
   f->AddFrame(new TGPictureButton(f, gClient->GetPicture("h1_s.xpm"), 4));
   auto margins = new TGTextButton(f, "m", 5);
   margins->SetMargins(3, 4, 5, 6);
   f->AddFrame(margins);
   auto fixed = new TGTextButton(f, "fixed", 6);
   fixed->ChangeOptions(fixed->GetOptions() | kFixedSize);
   fixed->Resize(77, 33);
   f->AddFrame(fixed);
   auto said = new TGTextButton(f, "short", 7);
   said->SetText("something longer");
   f->AddFrame(said);
   auto label = new TGLabel(f, "short");
   label->SetText("something longer");
   f->AddFrame(label);
   label = new TGLabel(f, "margins");
   label->SetMargins(1, 2, 3, 4);
   f->AddFrame(label);
   auto entry = new TGTextEntry(f, "some text");
   f->AddFrame(entry);
   entry = new TGTextEntry(f, new TGTextBuffer(20));
   entry->Resize(150, entry->GetDefaultHeight());
   f->AddFrame(entry);
   entry = new TGTextEntry(f, "x", 3);
   entry->SetDefaultSize(44, 23);
   f->AddFrame(entry);
   f->AddFrame(new TGNumberEntry(f, 3.5, 6, 2));
   f->AddFrame(new TGNumberEntry(f));
   auto number = new TGNumberEntry(f, 1, 5);
   number->SetWidth(90);
   f->AddFrame(number);
   f->AddFrame(new TGNumberEntryField(f, 1, 2.5));
   f->AddFrame(new TGHorizontal3DLine(f));
   f->AddFrame(new TGVertical3DLine(f));
   f->AddFrame(new TGHSlider(f, 90, kSlider1, 3));
   f->AddFrame(new TGVSlider(f, 60, kSlider2, 4));
   f->AddFrame(new TGDoubleHSlider(f, 91));
   f->AddFrame(new TGDoubleVSlider(f, 61));
   f->AddFrame(new TGHProgressBar(f, TGProgressBar::kStandard, 120));
   f->AddFrame(new TGHProgressBar(f, TGProgressBar::kFancy, 121));
   f->AddFrame(new TGHProgressBar(f, 122, 14));
   f->AddFrame(new TGVProgressBar(f, TGProgressBar::kFancy, 50));
   f->AddFrame(new TGVProgressBar(f, 13, 52));
   f->AddFrame(new TGHScrollBar(f, 80, 12));
   f->AddFrame(new TGVScrollBar(f, 12, 81));
   f->AddFrame(new TGColorSelect(f, 0, 5));
   f->AddFrame(new TGIcon(f, gClient->GetPicture("h1_s.xpm"), 22, 24));
   f->AddFrame(new TGVSplitter(f, 5, 6, kTRUE));
   f->AddFrame(new TGHSplitter(f, 7, 8));
   f->AddFrame(new TGCanvas(f, 120, 60));
   f->AddFrame(new TRootEmbeddedCanvas("inside", f, 130, 70));
   f->AddFrame(new TGToolBar(f, 60, 20));
   f->AddFrame(new TGTextLBEntry(f, new TGString("a line"), 3));
   shown(f);
   f->Resize(300, 900);
   f->Print();
}

// How big each is before anything lays it out, and what it is asked to be.
void fresh()
{
   auto f = window();
   auto printed = [](TGFrame *one) {
      one->Print();
      printf("%d %d\n", one->GetDefaultWidth(), one->GetDefaultHeight());
   };
   auto said = new TGLabel(f, "one two\tthree");
   printed(said);
   said->SetWrapLength(30);
   printed(said);
   auto worded = new TGTextButton(f, "one two three", 1);
   printed(worded);
   worded->SetWrapLength(40);
   worded->SetMargins(1, 2, 3, 4);
   printed(worded);
   printed(new TGCheckButton(f, "check", 1));
   printed(new TGRadioButton(f, "radio", 1));
   printed(new TGPictureButton(f, gClient->GetPicture("h1_s.xpm"), 4));
   printed(new TGTextEntry(f, "some text"));
   auto across = new TGHSlider(f, 90, kSlider1, 3);
   across->Resize(50, 20);
   printed(across);
   auto down = new TGVSlider(f, 90, kSlider1, 3);
   down->Resize(50, 20);
   printed(down);
   down->Resize(0, 0);
   printed(down);
   auto both = new TGDoubleVSlider(f, 70);
   both->Resize(50, 20);
   printed(both);
   printed(new TGTextLBEntry(f, new TGString("a line"), 3));
   printed(new TGTextLBEntry(f, new TGString(""), 3));
   printed(new TGButtonGroup(f, "", kHorizontalFrame));
   printed(new TGTab(f, 40, 30));
   printed(new TGListBox(f, 3));
   printed(new TGComboBox(f, 3));
   printed(new TGComboBox(f, "typed", 3));
   printed(new TGStatusBar(f, 50, 20));
   printed(new TGShutter(f));
   printed(new TGDockableFrame(f));
   printed(new TGPopupMenu(gClient->GetRoot()));
   printed(new TGMenuBar(f));
   printed(new TGHorizontal3DLine(f));
   printed(new TGHProgressBar(f));
   printed(new TGVProgressBar(f));
   printed(new TGVScrollBar(f));
   printed(new TGMainFrame());
   printed(new TGTransientFrame(gClient->GetRoot(), f));
   printed(new TGVSplitter(f));
   auto canvas = new TGCanvas(f, 100, 80);
   auto tree = new TGListTree(canvas, kHorizontalFrame);
   tree->AddItem(nullptr, "an item");
   canvas->Layout();
   canvas->GetViewPort()->Print();
   printed(tree);
}

// Frames put at places and sizes in characters, some of which stretch.
void sheet()
{
   auto f = window(30, 12);
   auto xy = new TGXYLayout(f);
   f->SetLayoutManager(xy);
   f->Print();
   for (UInt_t grows = 0; grows < 16; grows += 5)
      f->AddFrame(new TGFrame(f, 2, 2), new TGXYLayoutHints(1 + grows / 4., 2, 10.5, 3, grows));
   f->AddFrame(new TGFrame(f, 2, 2), new TGXYLayoutHints(3, 1, 4, 2));
   printf("%d %d\n", f->GetDefaultWidth(), f->GetDefaultHeight());
   f->Layout();
   f->Print();
   f->Resize(333, 100);
   f->Print();
   f->Resize(50, 20);
   f->Print();
   printf("%d %d\n", f->GetDefaultWidth(), f->GetDefaultHeight());
}

void groups()
{
   auto f = window();
   auto across = new TGHButtonGroup(f, "Across");
   new TGTextButton(across, "one");
   new TGRadioButton(across, "two");
   f->AddFrame(across);
   auto down = new TGVButtonGroup(f, "Down");
   new TGTextButton(down, "one");
   new TGCheckButton(down, "two");
   f->AddFrame(down);
   auto grid = new TGButtonGroup(f, 2, 2, 3, 1, "Grid");
   for (auto one : {"a", "bb", "ccc", "dddd"})
      new TGTextButton(grid, one);
   f->AddFrame(grid);
   auto plain = new TGButtonGroup(f, "Plain", kHorizontalFrame);
   new TGTextButton(plain, "one");
   f->AddFrame(plain);
   shown(f);
}

void menus()
{
   auto f = window(200, 100);
   auto bar = new TGMenuBar(f, 1, 1, kHorizontalFrame);
   auto file = new TGPopupMenu(gClient->GetRoot());
   file->AddEntry("&Open...\tCtrl+O", 1);
   file->AddSeparator();
   file->AddLabel("A label");
   file->AddEntry("E&xit", 2);
   file->Print();
   auto more = new TGPopupMenu(gClient->GetRoot());
   more->AddPopup("Cascade", file);
   more->Print();
   file->HideEntry(1);
   file->Print();
   auto l = new TGLayoutHints(kLHintsTop | kLHintsLeft, 0, 4, 0, 0);
   bar->AddPopup("&File", file, l);
   bar->AddPopup("&More", more, l);
   bar->AddPopup("&Help", new TGPopupMenu(gClient->GetRoot()), new TGLayoutHints(kLHintsTop | kLHintsRight));
   bar->AddPopup("New", new TGPopupMenu(gClient->GetRoot()), l, more);
   f->AddFrame(bar, new TGLayoutHints(kLHintsTop | kLHintsExpandX, 1, 1, 1, 1));
   auto dock = new TGDockableFrame(f);
   dock->AddFrame(new TGTextButton(dock, "docked"), new TGLayoutHints(kLHintsExpandX));
   f->AddFrame(dock, new TGLayoutHints(kLHintsExpandX));
   f->AddFrame(new TGDockableFrame(f));
   shown(f);
   f->Resize(250, 90);
   f->Print();
   bar->RemovePopup("More");
   bar->Layout();
   dock->EnableHide(kFALSE);
   f->Print();
   dock->EnableUndock(kFALSE);
   dock->EnableHide(kTRUE);
   f->Print();
   dock->HideContainer();
   f->Print();
   dock->ShowContainer();
   f->Print();
}

void tabs()
{
   auto f = window();
   auto tab = new TGTab(f, 100, 90);
   auto page = tab->AddTab("one");
   page->AddFrame(new TGTextButton(page, "in the first"), new TGLayoutHints(kLHintsNormal, 5, 5, 5, 5));
   page = tab->AddTab("the second one");
   page->AddFrame(new TGFrame(page, 60, 70));
   f->AddFrame(tab, new TGLayoutHints(kLHintsExpandX | kLHintsExpandY));
   shown(f);
   tab->SetTab(1);
   f->Print();
   f->Resize(300, 200);
   f->Print();
   tab->RemoveTab(0);
   f->Print();
}

void lists()
{
   auto f = window();
   auto box = new TGListBox(f, 3);
   for (int i = 0; i < 12; ++i)
      box->AddEntry(Form("line %d", i), i);
   box->Resize(100, 50);
   f->AddFrame(box, new TGLayoutHints(kLHintsNormal, 2, 2, 2, 2));
   auto combo = new TGComboBox(f, 4);
   combo->AddEntry("x", 1);
   combo->AddEntry("y", 2);
   combo->Resize(150, 20);
   f->AddFrame(combo);
   combo = new TGComboBox(f, "typed", 5);
   combo->Resize(80, 20);
   f->AddFrame(combo);
   auto few = new TGListBox(f, 6);
   few->AddEntry("only", 1);
   few->Resize(90, 70);
   f->AddFrame(few, new TGLayoutHints(kLHintsExpandX));
   shown(f);
   box->GetContainer()->Print();
   few->GetContainer()->Print();
}

void bars()
{
   auto f = window(200, 100);
   auto bar = new TGStatusBar(f, 120, 10, kHorizontalFrame);
   f->AddFrame(bar, new TGLayoutHints(kLHintsExpandX));
   auto parted = new TGStatusBar(f, 50, 10);
   Int_t parts[] = {45, 15, 40};
   parted->SetParts(parts, 3);
   parted->SetText("words", 1);
   f->AddFrame(parted, new TGLayoutHints(kLHintsExpandX));
   auto even = new TGStatusBar(f);
   even->SetParts(3);
   f->AddFrame(even, new TGLayoutHints(kLHintsExpandX));
   auto shutter = new TGShutter(f, kSunkenFrame);
   for (auto name : {"first", "second"}) {
      auto item = new TGShutterItem(shutter, new TGHotString(name), 5);
      auto in = (TGCompositeFrame *)item->GetContainer();
      in->AddFrame(new TGTextButton(in, "a button"), new TGLayoutHints(kLHintsTop | kLHintsCenterX, 5, 5, 5, 0));
      shutter->AddItem(item);
   }
   shutter->Resize(90, 120);
   f->AddFrame(shutter);
   shown(f);
   f->Resize(260, 300);
   f->Print();
}

void scrolled(UInt_t w, UInt_t h, UInt_t options)
{
   auto f = window();
   auto c = new TGCanvas(f, w, h);
   auto in = new TGCompositeFrame(c->GetViewPort(), 10, 10, options);
   if (options & kHorizontalFrame)
      in->SetLayoutManager(new TGTileLayout(in, 8));
   c->SetContainer(in);
   for (int i = 0; i < 9; ++i)
      c->AddFrame(new TGFrame(in, 32, 12 + i), new TGLayoutHints(kLHintsExpandY | kLHintsRight));
   f->AddFrame(c, new TGLayoutHints(kLHintsExpandX | kLHintsExpandY));
   shown(f);
   c->GetViewPort()->Print();
   c->GetHScrollbar()->Print();
   c->GetVScrollbar()->Print();
   f->Resize(50, 60);
   in->Print();
   c->GetHScrollbar()->Print();
   c->GetVScrollbar()->Print();
}

void changes()
{
   auto f = window();
   auto a = new TGFrame(f, 30, 10), b = new TGFrame(f, 20, 40);
   f->AddFrame(a);
   f->AddFrame(b);
   shown(f);
   f->ChangeOptions(kHorizontalFrame | kRaisedFrame);
   shown(f);
   f->HideFrame(a);
   printf("%d %d\n", f->IsVisible(a), f->IsVisible(b));
   shown(f);
   f->ShowFrame(a);
   shown(f);
   f->RemoveFrame(a);
   shown(f);
   f->SetLayoutBroken();
   b->MoveResize(7, 8, 9, 10);
   f->Resize(80, 90);
   f->Print();
   printf("%d %d %d\n", f->GetDefaultWidth(), f->IsLayoutBroken(), f->GetBorderWidth());
   a->Print("  in ");
   b->Print("tree");
   f->Print("tree");
   auto over = new TGTransientFrame(gClient->GetRoot(), f, 31, 33);
   for (int where = 0; where < 9; ++where) {
      over->CenterOnParent(kTRUE, (TGTransientFrame::EPlacement)where);
      over->Print();
   }
   (new TGLayoutHints())->Print();
   (new TGLayoutHints(kLHintsCenterX | kLHintsCenterY | kLHintsExpandX | kLHintsExpandY, 1, 2, 3, 4))->Print();
   (new TGLayoutHints(kLHintsRight | kLHintsBottom))->Print();
   (new TGLayoutHints(kLHintsNoHints))->Print();
}

void guilayout()
{
   lines(kVerticalFrame);
   lines(kHorizontalFrame);
   managers();
   for (bool same : {false, true}) {
      table(same, kVerticalFrame);
      table(same, kVerticalFrame | kRaisedFrame);
      table(same, kVerticalFrame | kFixedWidth);
   }
   sheet();
   widgets();
   fresh();
   groups();
   menus();
   tabs();
   lists();
   bars();
   scrolled(120, 60, kHorizontalFrame);
   scrolled(120, 60, kVerticalFrame);
   scrolled(60, 300, kHorizontalFrame);
   scrolled(20, 300, kVerticalFrame);
   changes();
}
