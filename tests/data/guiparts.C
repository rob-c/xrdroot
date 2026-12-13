// What ROOT's widgets say of the parts they are made of, in batch mode: run with root -b -q -l.
// data/guiparts.txt is what ROOT 6.40.04 printed.
TGMainFrame *window(UInt_t w = 100, UInt_t h = 100)
{
   return new TGMainFrame(gClient->GetRoot(), w, h);
}

void listed(TGListBox *box)
{
   TIter next(((TGCompositeFrame *)box->GetContainer())->GetList());
   while (auto one = (TGFrameElement *)next())
      printf(" %d", ((TGLBEntry *)one->fFrame)->EntryId());
   printf(" of %d, %d chosen\n", box->GetNumberOfEntries(), box->GetSelected());
}

void lists()
{
   auto f = window();
   auto box = new TGListBox(f, 3);
   box->AddEntry("two", 2);
   box->AddEntry("nine", 9);
   box->AddEntrySort("five", 5);
   box->AddEntrySort("twelve", 12);
   listed(box);
   box->InsertEntry("after five", 6, 5);
   box->InsertEntry("first", 1, -1);
   box->InsertEntry("last", 20, 77);
   listed(box);
   box->NewEntry("new");
   printf("%d\n", box->Select(5) == box->GetEntry(5));
   listed(box);
   box->NewEntry("newer");
   box->Select(77);
   listed(box);
   box->Select(9, kTRUE);
   printf("%s\n", ((TGTextLBEntry *)box->GetSelectedEntry())->GetText()->GetString());
   box->RemoveEntries(1, 6);
   listed(box);
   box->AddEntry(new TGTextLBEntry(box->GetContainer(), new TGString("own"), 30), new TGLayoutHints(kLHintsTop));
   box->AddEntrySort(new TGTextLBEntry(box->GetContainer(), new TGString("own"), 25), new TGLayoutHints(kLHintsTop));
   listed(box);
   printf("%d %d %d %d\n", box->FindEntry("own")->EntryId(), box->FindEntry("none") == nullptr,
          box->GetEntry(400) == nullptr, box->GetItemVsize());
   box->IntegralHeight(kFALSE);
   box->Resize(60, 47);
   box->Print();
   box->IntegralHeight(kTRUE);
   box->Resize(TGDimension(60, 47));
   box->Print();
   box->MoveResize(3, 4, 12, 30);
   box->Print();
   box->GetScrollBar()->SetPosition(2);
   printf("%d %d %d\n", box->GetScrollBar()->GetPosition(), box->GetVScrollbar()->GetRange(),
          box->GetVScrollbar()->GetPageSize());
   box->GetContainer()->Print();
   box->RemoveEntry(30);
   listed(box);
   box->RemoveAll();
   listed(box);
   box->Print();
}

void combos()
{
   auto f = window();
   auto box = new TGComboBox(f, 4);
   box->AddEntry("one", 1);
   box->AddEntry("two", 2);
   box->InsertEntry("between", 3, 1);
   box->NewEntry("four");
   box->Select(2);
   box->Resize(80, 20);
   listed(box->GetListBox());
   printf("%d %d %d %d %d\n", box->GetNumberOfEntries(), box->GetSelected(), box->IsTextInputEnabled(),
          box->GetTextEntry() == nullptr, box->GetSelectedEntry() == box->FindEntry("two"));
   box->Print();
   box->EnableTextInput(kTRUE);
   printf("%s %d\n", box->GetTextEntry()->GetText(), box->IsTextInputEnabled());
   box->Select(1);
   box->Select(1);
   box->Select(50);
   printf("%s\n", box->GetTextEntry()->GetText());
   box->Print();
   box->EnableTextInput(kTRUE);
   box->EnableTextInput(kFALSE);
   box->Print();
   box->RemoveEntry(3);
   box->RemoveEntries(1, 1);
   listed(box->GetListBox());
   box->RemoveAll();
   printf("%d\n", box->GetNumberOfEntries());
}

void tabs()
{
   auto f = window();
   auto tab = new TGTab(f, 120, 90);
   printf("%d %d %d\n", tab->GetCurrentTab() == nullptr, tab->GetNumberOfTabs(), tab->GetTabHeight());
   auto first = tab->AddTab("first");
   tab->AddTab("second", new TGCompositeFrame(tab, 30, 20));
   tab->NewTab("third");
   tab->NewTab(nullptr);
   tab->Print();
   printf("%d %d %d %d\n", tab->SetTab(1), tab->SetTab(9), tab->SetTab(-1), tab->GetCurrent());
   printf("%d %d\n", tab->SetTab("third"), tab->SetTab("none"));
   tab->Print();
   printf("%d %d %d\n", tab->GetTabContainer(0) == first, tab->GetTabContainer("first") == first,
          tab->GetTabContainer("none") == nullptr);
   printf("%s %s %d %d\n", tab->GetTabTab(1)->GetString(), tab->GetTabTab("tab4")->GetString(),
          tab->GetTabTab(7) == nullptr, tab->GetCurrentContainer() == tab->GetTabContainer(2));
   tab->SetText("renamed");
   printf("%s\n", tab->GetCurrentTab()->GetString());
   tab->GetCurrentTab()->ShowClose();
   printf("%d %d\n", tab->GetCurrentTab()->IsCloseShown(), tab->GetCurrentTab()->GetDefaultWidth());
   tab->GetTabTab(0)->ShowClose();
   printf("%d\n", tab->GetTabTab(0)->GetDefaultWidth());
   tab->RemoveTab();
   printf("%d of %d\n", tab->GetCurrent(), tab->GetNumberOfTabs());
   tab->SetTab(2);
   tab->RemoveTab(0);
   printf("%d of %d\n", tab->GetCurrent(), tab->GetNumberOfTabs());
   tab->GetLayoutManager()->Layout();
   printf("%d\n", tab->GetLayoutManager()->GetDefaultSize().fWidth);
   tab->Print();
   auto none = new TGTab(f, 120, 90);
   none->SetText("nothing");
   printf("%d %d\n", none->GetDefaultWidth(), none->GetDefaultHeight());
}

void state(TGPopupMenu *menu)
{
   TIter next(menu->GetListOfEntries());
   while (auto one = (TGMenuEntry *)next())
      printf(" %d:%d:%d(%d,%d,%d,%d)", one->GetEntryId(), one->GetType(), one->GetStatus(), one->GetEx(),
             one->GetEy(), one->GetEw(), one->GetEh());
   printf(" %dx%d\n", menu->GetWidth(), menu->GetHeight());
}

void menus()
{
   auto menu = new TGPopupMenu(gClient->GetRoot());
   int told = 0, other = 0;
   menu->AddLabel("label");
   menu->AddEntry("&One\tCtrl+1", 1, &told);
   menu->AddEntry("Two && three", 2);
   menu->AddSeparator();
   menu->AddEntry("Four", 4);
   menu->AddEntry("Before", 5, nullptr, nullptr, menu->GetEntry(2));
   menu->AddSeparator(menu->GetEntry("One"));
   menu->AddLabel("second label", nullptr, menu->GetEntry(4));
   menu->AddPopup("more", new TGPopupMenu(gClient->GetRoot()), menu->GetEntry(4));
   state(menu);
   auto one = menu->GetEntry(1);
   printf("%s %s %s %d %d\n", one->GetName(), one->GetShortcutText(), one->GetLabel()->GetString(),
          one->GetUserData() == &told, one->GetPopup() == nullptr);
   printf("%d %d\n", menu->GetEntry(2)->GetShortcutText() == nullptr, menu->GetEntry("none") == nullptr);
   menu->CheckEntry(2);
   menu->CheckEntryByData(&told);
   menu->CheckEntryByData(&other);
   menu->DefaultEntry(4);
   menu->DisableEntry(5);
   menu->DisableEntry(500);
   state(menu);
   printf("%d %d %d %d\n", menu->IsEntryChecked(1), menu->IsEntryChecked(4), menu->IsEntryEnabled(5),
          menu->IsEntryEnabled(500));
   menu->UnCheckEntryByData(&told);
   menu->UnCheckEntry(2);
   menu->RCheckEntry(2, 1, 4);
   state(menu);
   printf("%d %d\n", menu->IsEntryRChecked(2), menu->IsEntryRChecked(1));
   menu->CheckEntry(4);
   menu->UnCheckEntries();
   menu->HideEntry(1);
   menu->HideEntry(4);
   printf("%d %d\n", menu->IsEntryHidden(1), menu->IsEntryHidden(2));
   state(menu);
   menu->EnableEntry(1);
   menu->EnableEntry(5);
   menu->DeleteEntry(2);
   menu->DeleteEntry(menu->GetEntry(4));
   menu->DeleteEntry(500);
   state(menu);
}

void bars()
{
   auto f = window();
   auto bar = new TGMenuBar(f, 200, 20);
   TGPopupMenu *made[6];
   for (int i = 0; i < 6; ++i) {
      made[i] = new TGPopupMenu(gClient->GetRoot());
      bar->AddPopup(TString::Format("m%d", i), made[i],
                    new TGLayoutHints(kLHintsTop | (i % 3 == 2 ? kLHintsRight : kLHintsLeft), 1, 2 + i));
   }
   bar->AddPopup("before", new TGPopupMenu(gClient->GetRoot()), nullptr, made[1]);
   auto told = bar->AddPopup("padded", 3, 1, 0, 0);
   auto right = bar->AddPopup("right", 0, 1, 0, 0);
   bar->AddTitle(new TGMenuTitle(bar, new TGHotString("titled"), new TGPopupMenu(gClient->GetRoot())), new TGLayoutHints());
   printf("%d %d %d\n", bar->GetPopup("padded") == told, bar->GetPopup("right") == right, bar->GetPopup("none") == nullptr);
   for (UInt_t w : {200, 120, 90, 60, 30, 5, 40, 91, 121, 160, 400}) {
      bar->Resize(w, 20);
      printf("%u", w);
      TIter next(bar->GetList());
      while (auto one = (TGFrameElement *)next())
         printf(" %s@%d", one->fFrame->GetName(), one->fFrame->GetX());
      printf("\n");
   }
   printf("%d %d %d\n", bar->RemovePopup("m1") == made[1], bar->RemovePopup("m1") == nullptr, bar->GetTitles()->GetSize());
   printf("%s\n", bar->GetLastOnLeft()->fFrame->GetName());
   bar->RemovePopup("m2");
   bar->RemovePopup("m5");
   bar->RemovePopup("right");
   printf("%s\n", bar->GetLastOnLeft()->fFrame->GetName());
}

void hints()
{
   auto l = new TGLayoutHints(kLHintsLeft, 1, 2, 3, 4);
   printf("%lu %d %d %d %d\n", l->GetLayoutHints(), l->GetPadLeft(), l->GetPadRight(), l->GetPadTop(), l->GetPadBottom());
   l->SetLayoutHints(kLHintsExpandX);
   l->SetPadLeft(5);
   l->SetPadRight(6);
   l->SetPadTop(7);
   l->SetPadBottom(8);
   l->Print();
   auto t = new TGTableLayoutHints(1, 2, 3, 4);
   printf("%d %d %d %d %lu\n", t->GetAttachLeft(), t->GetAttachRight(), t->GetAttachTop(), t->GetAttachBottom(), t->GetLayoutHints());
   auto x = new TGXYLayoutHints(1, 2, 3, 4);
   printf("%g %g %g %g %d\n", x->GetX(), x->GetY(), x->GetW(), x->GetH(), x->GetFlag());
   x->SetX(5);
   x->SetY(6);
   x->SetW(7);
   x->SetH(8.5);
   x->SetFlag(9);
   printf("%g %g %g %g %d\n", x->GetX(), x->GetY(), x->GetW(), x->GetH(), x->GetFlag());
   auto f = window();
   auto d = new TGListDetailsLayout(f, 2);
   f->SetLayoutManager(d);
   printf("%d %d\n", f->GetLayoutManager() == d, d->IsModified());
   d->SetDefaultWidth(44);
   d->SetModified(kFALSE);
   printf("%d %d\n", f->GetDefaultWidth(), d->IsModified());
}

void frames()
{
   auto f = window();
   auto a = new TGFrame(f, 10, 20), b = new TGFrame(f, 30, 5);
   f->AddFrame(a);
   f->AddFrame(b);
   printf("%d %d %d\n", f->IsComposite(), a->IsComposite(), f->GetList()->GetSize());
   printf("%d %d\n", a->GetFrameElement() == f->FindFrameElement(a), f->FindFrameElement(f) == nullptr);
   printf("%d %d %d\n", f->GetState(a), f->GetState(f), f->IsArranged(a));
   f->HideFrame(b);
   f->HideFrame(f);
   printf("%d %d\n", f->GetState(b), f->IsVisible(a));
   a->SetX(3);
   a->SetY(4);
   a->SetWidth(5);
   a->SetHeight(6);
   a->Print();
   a->SetSize(TGDimension(7, 8));
   a->Move(-9, 10);
   a->Print();
   printf("%d %d\n", a->GetSize().fWidth, a->IsLayoutBroken());
   a->Resize(7, 8);
   a->MoveResize(1, 2);
   a->Print();
   f->RemoveAll();
   printf("%d\n", f->GetList()->GetSize());
   auto group = new TGGroupFrame(f, "title", kHorizontalFrame | kRaisedFrame);
   group->ChangeOptions(kVerticalFrame);
   printf("%s %d\n", group->GetTitle(), group->GetBorderWidth());
}

void groups()
{
   auto f = window();
   auto g = new TGButtonGroup(f, "title");
   auto one = new TGTextButton(g, "one"), two = new TGTextButton(g, "two", 7);
   auto out = new TGTextButton(f, "out");
   printf("%d %d %d %d\n", g->Insert(out, 12), g->GetCount(), g->GetButton(7) == two, g->Find(1) == one);
   g->SetLayoutHints(new TGLayoutHints(kLHintsExpandX, 3, 4), one);
   g->Show();
   g->Print();
   g->SetLayoutHints(nullptr);
   g->Remove(two);
   g->Show();
   g->Print();
   printf("%d\n", g->GetCount());
}

void shutters()
{
   auto f = window();
   auto s = new TGShutter(f);
   s->SetDefaultSize(70, 130);
   s->AddPage("one");
   auto two = s->AddPage("two");
   s->AddPage("three");
   s->Resize();
   s->Print();
   printf("%d %d\n", s->GetItem("two") == two, s->GetSelectedItem() == s->GetItem("one"));
   s->SetSelectedItem("two");
   s->Print();
   s->RemoveItem("two");
   printf("%d\n", s->GetSelectedItem() == s->GetItem("one"));
   s->RemovePage();
   printf("%d\n", s->GetSelectedItem() == s->GetItem("three"));
   s->RemovePage();
   s->Print();
   two = new TGShutterItem(f, new TGHotString("&free"), 4);
   printf("%d %s\n", two->WidgetId(), ((TGTextButton *)two->GetButton())->GetText()->Data());
}

void rest()
{
   auto f = window();
   auto status = new TGStatusBar(f, 80, 20);
   status->SetParts(3);
   status->SetText("a", 1);
   status->AddText("b", 2);
   printf("%s %s %d\n", status->GetText(1), status->GetText(2), status->GetBarPart(5) == nullptr);
   status->Print();
   auto number = new TGNumberEntry(f, 4, 6, 8);
   printf("%d %d %d\n", number->WidgetId(), number->GetButtonUp()->WidgetId(), number->GetButtonDown()->WidgetId());
   printf("%d %d %d\n", number->GetNumberEntry()->GetDefaultHeight(), number->GetDefaultHeight(), number->GetDefaultWidth());
   number->Resize(10, 30);
   number->Print();
   auto c = new TGCanvas(f, 60, 50);
   auto in = new TGCompositeFrame(c->GetViewPort(), 200, 190, kFixedSize);
   c->SetContainer(in);
   c->Layout();
   c->GetViewPort()->Print();
   c->SetHsbPosition(20);
   c->SetVsbPosition(1000);
   printf("%d %d %d %d\n", c->GetHsbPosition(), c->GetVsbPosition(), c->GetViewPort()->GetHPos(), c->GetViewPort()->GetVPos());
   in->Print();
   c->SetScrolling(TGCanvas::kCanvasScrollVertical);
   c->SetScrolling(TGCanvas::kCanvasScrollVertical);
   printf("%d\n", c->GetScrolling());
   c->GetViewPort()->Print();
   c->GetViewPort()->SetPos(-3, -4);
   in->Print();
   c->SetScrolling(TGCanvas::kCanvasNoScroll);
   in->SetLayoutBroken();
   c->Layout();
   in->Print();
   c->GetViewPort()->SetContainer(nullptr);
   printf("%d\n", c->GetContainer() == nullptr);
   auto tools = new TGToolBar(f, 60, 20);
   ToolBarData_t data = {"h1_s.xpm", "a tip", kFALSE, 11, nullptr};
   auto button = tools->AddButton(f, &data, 4);
   printf("%d %d\n", button->WidgetId(), data.fButton == button);
   tools->AddButton(f, new TGPictureButton(tools, gClient->GetPicture("h1_s.xpm"), 12), 3);
   tools->Resize(tools->GetDefaultSize());
   tools->Print();
   auto over = new TGTransientFrame(gClient->GetRoot(), f, 20, 10);
   printf("%d\n", over->GetMain() == f);
   auto dock = new TGDockableFrame(f, 6);
   printf("%d %d\n", dock->IsHidden(), dock->WidgetId());
   dock->EnableHide(kFALSE);
   dock->HideContainer();
   dock->ShowContainer();
   printf("%d\n", dock->IsHidden());
   dock->EnableHide(kTRUE);
   dock->HideContainer();
   printf("%d\n", dock->IsHidden());
}

void odds()
{
   // Frames that share too little room, the biggest of them in the middle of its share.
   for (UInt_t w : {60, 75, 100, 150}) {
      auto f = new TGHorizontalFrame(window(), w, 40);
      f->AddFrame(new TGFrame(f, 50, 10), new TGLayoutHints(kLHintsCenterX | kLHintsExpandX));
      f->AddFrame(new TGFrame(f, 10, 10), new TGLayoutHints(kLHintsCenterX | kLHintsCenterY));
      f->AddFrame(new TGFrame(f, 12, 10), new TGLayoutHints(kLHintsCenterX));
      f->Layout();
      f->Print();
   }
   for (UInt_t w : {50, 80, 200}) {
      auto f = new TGHorizontalFrame(window(), w, 40);
      f->AddFrame(new TGFrame(f, 50, 10), new TGLayoutHints(kLHintsCenterX));
      f->AddFrame(new TGFrame(f, 10, 10), new TGLayoutHints(kLHintsCenterX));
      f->Layout();
      f->Print();
   }
   // One hidden in each of the managers that lay out by their own rules.
   for (int i = 0; i < 4; ++i) {
      auto f = window(90, 90);
      auto a = new TGFrame(f, 20, 10), b = new TGFrame(f, 30, 12), c = new TGFrame(f, 25, 11);
      for (auto one : {a, b, c})
         f->AddFrame(one, i == 3 ? (TGLayoutHints *)new TGXYLayoutHints(1, 2, 3, 4) : new TGLayoutHints);
      if (i == 0) f->SetLayoutManager(new TGListDetailsLayout(f, 2));
      if (i == 1) f->SetLayoutManager(new TGTileLayout(f, 2));
      if (i == 2) f->SetLayoutManager(new TGListLayout(f, 2));
      if (i == 3) f->SetLayoutManager(new TGXYLayout(f));
      f->Resize(90, 90);
      f->HideFrame(b);
      f->Layout();
      f->Print();
   }
   // A table with a column nothing is in, and one across two columns that may not shrink.
   for (UInt_t w : {30, 100, 200}) {
      auto f = window(w, 60);
      f->SetLayoutManager(new TGTableLayout(f, 2, 4, kFALSE, 2));
      f->AddFrame(new TGFrame(f, 40, 10), new TGTableLayoutHints(0, 2, 0, 1, kLHintsLeft));
      f->AddFrame(new TGFrame(f, 20, 10), new TGTableLayoutHints(0, 1, 1, 2, kLHintsShrinkX));
      f->AddFrame(new TGFrame(f, 20, 10), new TGTableLayoutHints(3, 4, 1, 2, kLHintsExpandX | kLHintsShrinkX));
      f->Resize(w, 60);
      f->Print();
   }
   // Asked for what is not there.
   auto f = window();
   auto tab = new TGTab(f, 120, 90);
   tab->AddTab("only");
   tab->RemoveTab(7);
   printf("%d\n", tab->GetNumberOfTabs());
   auto status = new TGStatusBar(f, 80, 20);
   status->SetText("out", 9);
   printf("%d\n", status->GetText(9) == nullptr);
   auto shutter = new TGShutter(f);
   shutter->RemovePage();
   shutter->AddPage("one");
   shutter->SetSelectedItem("none");
   shutter->RemoveItem("none");
   printf("%d\n", shutter->GetSelectedItem() == shutter->GetItem("one"));
   auto c = new TGCanvas(f, 60, 50);
   c->GetViewPort()->SetHPos(4);
   auto in = new TGFrame(c->GetViewPort(), 20, 19), other = new TGFrame(c->GetViewPort(), 20, 19);
   c->SetContainer(in);
   c->GetViewPort()->SetContainer(other);
   printf("%d\n", c->GetContainer() == in);
   auto bar = new TGHScrollBar(f, 100, 10);
   printf("%d %d %d\n", bar->GetDefaultWidth(), bar->GetDefaultHeight(), bar->GetScrollBarWidth());
   printf("%d\n", TGScrollBar::GetScrollBarWidth());
   auto own = new TGHorizontalFrame(f, 10, 10);
   own->SetLayoutManager(nullptr);
   printf("%d\n", own->GetLayoutManager() == nullptr);
}

void guiparts()
{
   odds();
   lists();
   combos();
   tabs();
   menus();
   bars();
   hints();
   frames();
   groups();
   shutters();
   rest();
}
