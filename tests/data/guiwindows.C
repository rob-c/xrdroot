// What ROOT's windows answer of what they were told, in batch mode: run with root -b -q -l.
// data/guiwindows.txt is what ROOT 6.40.04 printed.
void frames()
{
   auto f=new TGMainFrame(gClient->GetRoot(),300,200,kHorizontalFrame);
   printf("%d %d\n",f->GetOptions(),f->GetWidth());
   f->Resize(120,80);
   printf("%d %d\n",f->GetWidth(),f->GetHeight());
   TGDimension d(33,44);
   f->Resize(d);
   printf("%d %d\n",f->GetWidth(),f->GetHeight());
   f->MoveResize(1,2,55,66);
   printf("%d %d\n",f->GetWidth(),f->GetHeight());
   auto b=new TGTextButton(f,"&Go",7);
   printf("%s %d %d\n",b->GetText()->GetString(),b->WidgetId(),b->GetOptions()==(kRaisedFrame|kDoubleBorder));
   auto n=new TGNumberEntry(f,3.5,6,2);
   printf("%g %d %g\n",n->GetNumber(),(int)n->GetIntNumber(),n->GetNumberEntry()->GetNumber());
   n->SetNumber(8.25);
   printf("%g %g\n",n->GetNumber(),n->GetNumberEntry()->GetNumber());
   auto t=new TGTextBuffer(50);
   t->AddText(0,"hello");
   t->AddText(5," there");
   t->RemoveText(0,1);
   printf("%s %d\n",t->GetString(),t->GetTextLength());
   auto e=new TGTextEntry(f,t);
   printf("%s|",e->GetText());
   e->SetText("new");
   printf("%s|%s|",e->GetBuffer()->GetString(),e->GetDisplayText().Data());
   e->AppendText("er");
   printf("%s\n",e->GetText());
   t->Clear();
   printf("[%s]\n",e->GetText());
   auto s=new TGHSlider(f,100,kSlider1,3);
   s->SetRange(0,50);
   s->SetPosition(20);
   printf("%d\n",s->GetPosition());
   auto ds=new TGDoubleHSlider(f,100,1,4);
   ds->SetRange(0,10);
   ds->SetPosition(2,7);
   float x,y;
   ds->GetPosition(x,y);
   printf("%g %g %g %g\n",x,y,ds->GetMinPosition(),ds->GetMaxPosition());
   auto lt=new TGListTree(f,10,10);
   auto a=lt->AddItem(0,"a");
   auto c=lt->AddItem(a,"b");
   printf("%s %s %d\n",lt->GetFirstItem()->GetText(),c->GetParent()->GetText(),a->GetFirstChild()==c);
   auto tab=new TGTab(f,100,100);
   auto p=tab->AddTab("one");
   tab->AddTab("two");
   printf("%d %d %d %d %d\n",tab->GetNumberOfTabs(),tab->GetCurrent(),tab->GetTabContainer("one")==p,tab->GetTabContainer(0)==p,tab->GetTabContainer(5)==nullptr);
   tab->SetTab(1);
   printf("%d\n",tab->GetCurrent());
   auto mb=new TGMenuBar(f);
   auto m=new TGPopupMenu(gClient->GetRoot());
   mb->AddPopup("&File",m,new TGLayoutHints());
   auto m2=mb->AddPopup("&Edit");
   printf("%d %d\n",m2!=nullptr,mb->GetPopup("File")==m);
   auto cb=new TGComboBox(f,3);
   cb->AddEntry("x",1);
   cb->AddEntry("y",2);
   cb->Select(2);
   printf("%d %d\n",cb->GetSelected(),cb->GetNumberOfEntries());
   printf("%d\n",cb->GetListBox()==cb->GetListBox());
   auto ec=new TRootEmbeddedCanvas("ec",f,200,100);
   printf("%s %s %d %d\n",ec->GetCanvas()->GetName(),ec->GetCanvas()->ClassName(),ec->GetWidth(),ec->GetHeight());
   auto im=new TGImageMap(f,"none.png");
   auto pm=im->CreatePopup(3);
   printf("%d %d %d\n",pm==im->CreatePopup(3),im->GetPopup(3)==pm,im->GetPopup(4)==nullptr);
   auto ck=new TGCheckButton(f,"c");
   ck->SetState(kButtonDown);
   printf("%d %d\n",ck->IsOn(),ck->GetState());
   printf("%d %d\n",gClient->GetFont("helvetica")!=nullptr,gClient->GetPicture("none.xpm")==nullptr);
   Pixel_t px=5;
   printf("%d",gClient->GetColorByName("red",px));
   printf(" %lu\n",px);
   printf("%d\n",TRecorder().GetState());
}

void values()
{
   auto f=new TGMainFrame(gClient->GetRoot(),300,200);
   auto p=new TGHProgressBar(f);
   printf("%g %g %g\n",p->GetMin(),p->GetMax(),p->GetPosition());
   p->Increment(30);
   p->Increment(90);
   printf("%g\n",p->GetPosition());
   p->SetRange(-5,5);
   p->SetPosition(-9);
   printf("%g\n",p->GetPosition());
   p->SetPosition(2);
   p->Reset();
   printf("%g\n",p->GetPosition());
   auto ds=new TGDoubleHSlider(f,100,1,4);
   ds->SetPosition(2,7);
   float x,y;
   ds->GetPosition(&x,&y);
   printf("%g %g\n",x,y);
   auto l=new TGListBox(f,4);
   l->AddEntry("a",1);
   l->AddEntry("b",3);
   l->Select(3);
   printf("%d %s %d %d\n",l->GetSelected(),((TGTextLBEntry*)l->GetSelectedEntry())->GetText()->Data(),l->FindEntry("a")->EntryId(),l->WidgetId());
   l->Select(3,kFALSE);
   printf("%d\n",l->GetSelected());
   l->RemoveEntry(3);
   printf("%d %d\n",l->GetNumberOfEntries(),l->GetEntry(3)==nullptr);
   l->RemoveAll();
   printf("%d\n",l->GetNumberOfEntries());
   auto s=new TGVSlider(f,50,1,9);
   printf("%d %d %d %d\n",s->WidgetId(),s->GetMinPosition(),s->GetMaxPosition(),s->GetPosition());
   auto e=new TGTextEntry(f,"abc",12);
   printf("%d %s\n",e->WidgetId(),e->GetText());
   auto r=new TGRadioButton(f,"&one && two",5);
   printf("%d %s\n",r->WidgetId(),r->GetText()->GetString());
   TGHotString h("&Save");
   printf("%s %d\n",h.GetString(),h.GetLength());
   auto c=new TGComboBox(f,"txt",6);
   printf("%d\n",c->WidgetId());
   auto g=new TGGroupFrame(f,"one");
   g->SetTitle("two");
   printf("%s\n",g->GetTitle());
   r->SetText("&three");
   printf("%s\n",r->GetText()->Data());
   auto ne=new TGNumberEntry(f,9,6,17);
   printf("%d %g\n",ne->WidgetId(),ne->GetNumber());
   ne->SetIntNumber(4);
   ne->GetNumberEntry()->SetNumber(6);
   printf("%ld\n",ne->GetIntNumber());
   auto hs=new TGHSlider(f,60);
   printf("%d %d\n",hs->GetPosition(),hs->GetMaxPosition());
   auto lt=new TGListTree(f,10,10);
   auto a=lt->AddItem(0,"a");
   auto b=lt->AddItem(0,"b");
   auto c3=lt->AddItem(a,"c");
   auto d=lt->AddItem(a,"d");
   printf("%s %s %s %d %d %d %d\n",a->GetNextSibling()->GetText(),b->GetPrevSibling()->GetText(),c3->GetNextSibling()->GetText(),d->GetNextSibling()==nullptr,a->GetPrevSibling()==nullptr,b->GetFirstChild()==nullptr,a->GetParent()==nullptr);
   TGHotString two("a && b && &c && d");
   printf("%s\n",two.GetString());
   TGHotString none("plain");
   printf("%s\n",none.Data());
}

void options()
{
   printf("%d %d %d %d %d %d %d %d %d %d %d %d %d %d %d\n",kSigBus,kSigSegmentationViolation,kSigSystem,kSigPipe,kSigIllegalInstruction,kSigQuit,kSigInterrupt,kSigWindowChanged,kSigAlarm,kSigChild,kSigUrgent,kSigFloatingException,kSigTermination,kSigUser1,kSigUser2);
   auto f=new TGMainFrame(gClient->GetRoot(),300,200);
   printf("%d\n",f->GetOptions());
   auto h=new TGHorizontalFrame(f,10,20);
   printf("%d %d %d\n",h->GetOptions(),h->GetWidth(),h->GetHeight());
   auto v=new TGVerticalFrame(f);
   printf("%d\n",v->GetOptions());
   auto c=new TGCompositeFrame(f,3,4,kSunkenFrame);
   printf("%d\n",c->GetOptions());
   auto b=new TGTextButton(f,"&Go");
   printf("%d %d\n",b->GetOptions(),kRaisedFrame|kDoubleBorder);
   auto ck=new TGCheckButton(f,"c");
   printf("%d\n",ck->GetOptions());
   auto g=new TGGroupFrame(f,"A && B");
   printf("%d %s\n",g->GetOptions(),g->GetTitle());
   auto l=new TGLabel(f,"a&b");
   printf("%d %s\n",l->GetOptions(),l->GetText()->Data());
   auto pb=new TGPictureButton(f,(const char*)"x.xpm");
   printf("%d\n",pb->GetOptions());
   auto te=new TGTextEntry(f,"q");
   printf("%d\n",te->GetOptions());
   auto mb=new TGMenuBar(f,10,10);
   printf("%d\n",mb->GetOptions());
   auto hs=new TGHSlider(f,10,1,1);
   printf("%d %d %d\n",hs->GetOptions(),hs->GetMinPosition(),hs->GetMaxPosition());
   auto lb=new TGListBox(f,1);
   printf("%d %d\n",lb->GetOptions(),lb->GetSelected());
   auto cb=new TGComboBox(f);
   printf("%d %d\n",cb->GetOptions(),cb->GetSelected());
   auto tb=new TGTab(f);
   printf("%d\n",tb->GetOptions());
   auto cv=new TGCanvas(f,10,10);
   printf("%d\n",cv->GetOptions());
   auto pm=new TGPopupMenu();
   printf("%d\n",pm->GetOptions());
   auto sb=new TGStatusBar(f);
   printf("%d\n",sb->GetOptions());
   auto ne=new TGNumberEntry(f);
   printf("%d %g\n",ne->GetOptions(),ne->GetNumber());
   auto bg=new TGButtonGroup(f,"bg");
   printf("%d\n",bg->GetOptions());
   auto pr=new TGHProgressBar(f);
   printf("%d %g\n",pr->GetOptions(),pr->GetPosition());
   auto ec=new TRootEmbeddedCanvas("e",f,10,10);
   printf("%d\n",ec->GetOptions());
   auto hl=new TGHorizontal3DLine(f);
   printf("%d\n",hl->GetOptions());
   auto tv=new TGTextView(f,10,10);
   printf("%d\n",tv->GetOptions());
   auto tf=new TGTransientFrame(gClient->GetRoot(),f,10,10);
   printf("%d\n",tf->GetOptions());
   auto tl=new TGToolBar(f);
   printf("%d\n",tl->GetOptions());
   auto sd=new TGDoubleVSlider(f);
   printf("%d\n",sd->GetOptions());
   auto sh=new TGShutter(f);
   printf("%d\n",sh->GetOptions());
}

void menus()
{
   auto l=gROOT->GetListOfGlobalFunctions();
   printf("%d\n",l->GetSize());
   TClass*c=TH1F::Class();
   auto m=c->GetMenuList();
   printf("%d %s\n",m->GetSize(),m->First()->ClassName());
   auto i=(TClassMenuItem*)m->First();
   printf("%d '%s' '%s' '%s' %d %d %d %d\n",i->GetType(),i->GetTitle(),i->GetFunctionName(),i->GetArgs(),i->GetSelfObjectPos(),i->IsCallSelf(),i->IsStandardList(),i->IsToggle());
   printf("%d\n",m==c->GetMenuList());
   c->MakeCustomMenuList();
   for(auto o:*c->GetMenuList()){auto i=(TClassMenuItem*)o; printf("%d %s(%s) %d %d\n",i->GetType(),i->GetFunctionName(),i->GetArgs(),i->GetSelfObjectPos(),i->IsToggle());}
}

void guiwindows()
{
   frames();
   values();
   options();
   menus();
}
