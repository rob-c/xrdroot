// What a program keeps with a tree: the objects of its UserInfo, the names it gives expressions, and
// the numbers a TParameter keeps, written, read, copied and merged.
void show(TTree *t, const char *what)
{
   auto l = t->GetUserInfo();
   printf("%s: %s '%s' %d\n", what, l->ClassName(), l->GetName(), l->GetSize());
   for (auto o : *l)
      printf("  %s %s '%s'\n", o->ClassName(), o->GetName(), o->GetTitle());
   auto a = t->GetListOfAliases();
   printf("  aliases %d r=%s\n", a ? a->GetSize() : -1, t->GetAlias("r") ? t->GetAlias("r") : "none");
}

void merge(char mode)
{
   TParameter<int> p(Form("p%c", mode), 3, mode), q("q", 5), r("r", 2);
   TParameter<bool> b("b", true, mode), c("c", false);
   TParameter<double> d("d", 1.5, mode), e("e", 2.25);
   TList numbers, truths, reals;
   numbers.Add(&q);
   numbers.Add(&r);
   numbers.Add(&e);
   truths.Add(&c);
   reals.Add(&e);
   printf("%s of %d, ", p.GetName(), p.Merge(&numbers));
   b.Merge(&truths);
   d.Merge(&reals);
   printf("%d %d %g const %d %d %x\n", p.GetVal(), b.GetVal(), d.GetVal(), p.IsConst(), q.IsConst(), p.TestBits(0x3f0000));
}

void user_info()
{
   {
      TFile f("user_info.root", "RECREATE");
      TTree t("t", "t");
      int n;
      t.Branch("n", &n);
      for (n = 0; n < 5; n++)
         t.Fill();
      show(&t, "empty");
      t.GetUserInfo()->Add(new TNamed("run", "12"));
      t.GetUserInfo()->Add(new TObjString("hello"));
      t.GetUserInfo()->Add(new TParameter<double>("lumi", 3.5));
      auto h = new TH1F("hh", "in info", 4, 0, 4);
      h->SetDirectory(nullptr);
      h->Fill(1);
      t.GetUserInfo()->Add(h);
      t.SetAlias("r", "n*2");
      t.SetAlias("s", "r+1");
      show(&t, "filled");
      t.Write();
      TParameter<Long64_t>("big", 1LL << 40).Write();
      TParameter<bool>("ok", true).Write();
      TParameter<long>("far", -7).Write();
   }
   {
      TFile f("user_info.root");
      auto t = (TTree *)f.Get("t");
      show(t, "read");
      ((TParameter<double> *)t->GetUserInfo()->FindObject("lumi"))->Print("");
      for (auto name : {"big", "ok", "far"})
         f.Get(name)->ls();
      t->Scan("n:r:s", "r > 2");
      TFile g("user_info_copy.root", "RECREATE");
      auto c = t->CloneTree(2);
      show(c, "clone");
      show(t->CopyTree("n>1"), "copy");
      c->Write();
   }
   {
      TFile g("user_info_copy.root");
      auto c = (TTree *)g.Get("t");
      show(c, "clone read");
      c->GetUserInfo()->Clear();
      show(c, "cleared");
   }
   TChain chain("t");
   chain.Add("user_info.root");
   show(&chain, "chain");
   chain.SetAlias("q", "r*r");
   chain.Scan("n:q", "n<3");
   show(chain.CloneTree(), "chain's clone");
   for (char mode : {'+', '*', 'M', 'm', 'f', 'l', 'x'})
      merge(mode);
   TParameter<float> f("f", 1.1);
   f.SetVal(f.GetVal() * 3);
   TParameter<float> copied(f);
   copied.Print("");
   f.ls("");
   TNamed other("g", "");
   printf("%d %d %d %s\n", f.IsSortable(), f.Compare(&copied), f.Compare(&other) < 0, f.ClassName());
   gSystem->Unlink("user_info.root");
   gSystem->Unlink("user_info_copy.root");
}
