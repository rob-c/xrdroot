// ROOT's tree viewer told what a macro tells it, in batch mode: run with root -b -q -l.
// data/treeviewer.txt is what ROOT 6.40.04 printed, its addresses taken out, and treeviewer.root is what data/treeviewermake.C wrote there.
void items(TTreeViewer *v)
{
   for (int i = 0; v->ExpressionItem(i); ++i) {
      auto one = v->ExpressionItem(i);
      printf("%d '%s' '%s' '%s' %d %d\n", i, one->GetTrueName(), one->GetAlias(), one->ConvertAliases(), one->IsCut(), one->HasAlias());
   }
}
void hist(const char *name = "htemp")
{
   auto h = gPad ? (TH1 *)gPad->GetListOfPrimitives()->FindObject(name) : nullptr;
   if (!h) { printf("no histogram\n"); return; }
   printf("%s '%s' '%s' '%s' '%s' %g %d %g\n", h->GetName(), h->GetTitle(), h->GetXaxis()->GetTitle(), h->GetYaxis()->GetTitle(), h->GetZaxis()->GetTitle(),
          h->GetDimension() < 3 ? h->GetEntries() : -1, h->GetNbinsX(), h->GetDimension() < 3 ? h->GetMean() : -1);
}
void branches()
{
   TFile f("treeviewer.root");
   auto more = (TTree *)f.Get("more");
   auto v = new TTreeViewer("more");
   items(v);
   auto t = (TTree *)f.Get("T");
   v->AppendTree(t);
   items(v);
   printf("%d\n", v->SwitchTree(0));
   v->AppendTree(nullptr);
   printf("%s %s\n", v->GetTree()->GetName(), v->SwitchTree(1) ? "another" : "the same");
   v->ExpressionItem(5)->SetExpression("px", "~one");
   v->ExpressionItem(1)->SetExpression("~one*2", "~two");
   auto held = v->ExpressionItem(0)->GetContainer();
   printf("%d %s|%s|%s|%s|%s\n", held->GetViewer() == v, held->Ex(), held->Ey(), held->Ez(), held->Cut(), held->ScanList());
   auto one = v->ExpressionItem(2);
   one->SetTrueName("py"); one->SetAlias("up"); one->PrependTilde(); one->SetToolTipText("a tip");
   printf("%s %s %s '%s' %d\n", one->GetTrueName(), one->GetAlias(), one->GetItemName()->GetString(), one->GetConvName(), one->GetTip() != nullptr);
   one->SetToolTipText("");
   one->CopyItem(nullptr);
   printf("%d\n", one->GetTip() == nullptr);
   v->SetTree(nullptr);
   v->SetSession(nullptr);
   v->SetUserCode("1;");
}
void treeviewer()
{
   auto none = new TTreeViewer();
   printf("%d %d\n", none->GetTree() == nullptr, none->ExpressionList()->GetSize());
   none->SetTreeName("nothing");
   none->SetNexpressions(12);
   items(none);
   none->ExecuteDraw();
   none->SaveSource("no.C");
   none->RemoveItem();
   none->EditExpression();
   none->Empty();
   none->PrintEntries();
   printf("%d %lld %d\n", none->MakeSelector("x"), none->Process("x"), none->IsCutEnabled());

   TFile f("treeviewer.root");
   auto t = (TTree *)f.Get("T");
   auto v = new TTreeViewer("T");
   printf("%d %d '%s' %d %d\n", v->GetTree() == t, v->ExpressionList()->GetSize(), v->GetGrOpt(), v->IsCutEnabled(), v->IsScanRedirected());
   items(v);
   v->SetTreeName("T");
   v->AppendTree(t);
   v->ExpressionItem(5)->SetExpression("sqrt(px*px+py*py)", "~Pt");
   v->ExpressionItem(6)->SetExpression("px>0", "~Cut1", kTRUE);
   v->ExpressionItem(7)->SetExpression("~Pt*2", "~Twice");
   v->ExpressionItem(0)->SetExpression("~Twice+1", "~More");
   v->ExpressionItem(3)->SetExpression("~Cut1&&n>3", "~Both");
   items(v);
   v->ExecuteDraw();
   hist();
   v->SetCutMode(kTRUE);
   v->ExecuteDraw();
   hist();
   auto s = new TTVSession(v);
   v->SetSession(s);
   printf("%d '%s'\n", s->GetEntries(), s->GetName());
   auto r = s->AddRecord();
   printf("'%s' '%s' '%s' '%s' '%s' '%s' %d %d\n", r->GetName(), r->GetX(), r->fXAlias.Data(), r->fY.Data(), r->fYAlias.Data(), r->fCut.Data(), r->fScanRedirected, r->fCutEnabled);
   auto q = s->AddRecord(kTRUE);
   s->SetRecordName("Py and px");
   printf("'%s' '%s' '%s' %d %d\n", q->GetName(), q->GetX(), q->fXAlias.Data(), q->fScanRedirected, q->fCutEnabled);
   q->SetX("px", "px"); q->SetY("py", "up"); q->SetZ(); q->SetCut("~Cut1", "~Cut1"); q->SetOption("lego"); q->SetRC(kFALSE, kTRUE);
   q->SetUserCode("printf(\"the code ran\\n\");");
   s->Show(q);
   hist();
   s->Show(s->First());
   hist();
   printf("%s %s %s %s %s\n", s->Next()->GetName(), s->Next()->GetName(), s->Previous()->GetName(), s->Previous()->GetName(), s->Last()->GetName());
   printf("%s %s\n", s->GetRecord(7)->GetName(), s->GetCurrent()->GetName());
   v->SetGrOpt("e");
   v->SetScanRedirect(kTRUE);
   v->UpdateRecord("changed");
   printf("%s %s %d\n", s->GetCurrent()->GetName(), s->GetCurrent()->fOption.Data(), s->GetCurrent()->fScanRedirected);
   v->SetUserCode("printf(\"more\\n\");", kFALSE);
   printf("%d %d %s\n", s->GetCurrent()->HasUserCode(), s->GetCurrent()->MustExecuteCode(), s->GetCurrent()->GetUserCode());
   s->GetCurrent()->ExecuteUserCode();
   v->SetScanRedirect(kFALSE);
   v->SaveSource("saved.C");
   v->RemoveLastRecord();
   printf("%d %s\n", s->GetEntries(), s->GetCurrent()->GetName());
   v->SetRecordName("only");
   printf("%s\n", s->First()->GetName());
   s->RemoveLastRecord(); s->RemoveLastRecord();
   printf("%d %d\n", s->GetEntries(), s->GetRecord(0) == nullptr);
   v->SetScanMode();
   v->ExpressionItem(4)->SetExpression("px:py:n", "Scan box");
   v->ExpressionItem(3)->SetExpression("n<3", "~few");
   v->SetGrOpt("");
   v->ExecuteDraw();
   v->SetCutMode(kFALSE);
   v->ExpressionItem(0)->SetExpression("px", "px");
   v->ExpressionItem(1)->SetExpression("py", "py");
   v->ExpressionItem(2)->SetExpression("n", "~n");
   v->SetGrOpt("lego");
   v->ExecuteDraw();
   hist();
   v->ExpressionItem(0)->Empty();
   v->SetGrOpt("");
   v->ExecuteDraw();
   hist();
   v->ExpressionItem(7)->CopyItem(v->ExpressionItem(8));
   v->ExpressionItem(0)->SetExpression("n", "n");
   v->ExpressionItem(0)->CopyItem(v->ExpressionItem(9));
   v->ExpressionItem(9)->SetItemName("shown");
   printf("%s\n", v->ExpressionItem(9)->GetItemName()->GetString());
   items(v);
   v->NewExpression();
   printf("%d %d\n", v->ExpressionList()->GetSize(), v->SwitchTree(0));
   printf("%d\n", v->SwitchTree(4));
   v->EmptyAll();
   items(v);
   v->ExecuteDraw();
   v->ExecuteCommand("printf(\"%lld\\n\", tv__tree->GetEntries());");
   v->ExecuteCommand("printf(\"%d\\n\", gTV->GetTree() == tv__tree);", kTRUE);
   auto w = new TTreeViewer(t);
   printf("%d\n", w->GetTree() == t);
   branches();
}
