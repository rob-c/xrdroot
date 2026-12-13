// Members and bases TTree::Branch holds whole or counted: bases at split level 1, arrays
// another member counts, and arrays of strings and of ROOT's own two base classes.
// Written by ROOT 6.40.04 on macOS ARM64: root -b -q 'split_members.C+("split_members.root")'
#include "TFile.h"
#include "TNamed.h"
#include "TString.h"
#include "TTree.h"
#include <cstdio>

class Plain {
public:
   int a = 1;
   float b = 2;
};
class Based : public TObject {
public:
   int c = 3;
   ClassDef(Based, 1)
};
class Derived : public Based {
public:
   int x = 6;
   ClassDef(Derived, 1)
};
class Full : public TNamed, public Plain {
public:
   int n = 0;
   float *v = nullptr; //[n]
   Plain p;
   Based q;
   TNamed m;
   TObject o;
   TString s[2];
   TNamed ms[2];
   TObject os[2];
   Plain ps[2];
   int y = 7;
   ClassDef(Full, 1)
};
class Bare : public Plain {
public:
   Based q;
   TNamed m;
   int w = 8;
};

void split_members(const char *name)
{
   TFile f(name, "RECREATE");
   TTree t("t", "members held whole or counted");
   auto derived = new Derived;
   auto full = new Full;
   auto bare = new Bare;
   full->v = new float[4];
   t.Branch("d1.", &derived, 8000, 1);
   t.Branch("a.b", &derived, 8000, 1);
   t.Branch("f1", &full, 8000, 1);
   t.Branch("f9.", &full, 8000, 99);
   t.Branch("b1.", &bare, 8000, 1);
   t.Branch("b2.", &bare, 8000, 2);
   for (int i = 0; i < 4; ++i) {
      derived->c = i;
      derived->x = 60 + i;
      full->a = 10 + i;
      full->SetNameTitle(Form("n%d", i), "t");
      full->n = i;
      for (int j = 0; j < i; ++j)
         full->v[j] = i + 0.5 * j;
      full->q.c = -i;
      full->m.SetName(Form("m%d", i));
      full->s[1] = Form("s%d", i);
      full->ms[1].SetName(Form("k%d", i));
      full->ps[1].a = 20 + i;
      bare->a = 30 + i;
      bare->q.c = 40 + i;
      t.Fill();
   }
   t.Write();
}

void split_members_read(const char *name)
{
   auto f = TFile::Open(name);
   auto t = f->Get<TTree>("t");
   Derived *d1 = nullptr, *ab = nullptr;
   Full *f1 = nullptr, *f9 = nullptr;
   Bare *b1 = nullptr, *b2 = nullptr;
   t->SetBranchAddress("d1.", &d1);
   t->SetBranchAddress("a.b", &ab);
   t->SetBranchAddress("f1", &f1);
   t->SetBranchAddress("f9.", &f9);
   t->SetBranchAddress("b1.", &b1);
   t->SetBranchAddress("b2.", &b2);
   for (int i = 3; i >= 0; --i) {
      t->GetEntry(i);
      printf("%d %d %d %d\n", d1->c, d1->x, ab->c, ab->x);
      for (auto one : {f1, f9}) {
         printf("%s %s %d %g %d:", one->GetName(), one->GetTitle(), one->a, one->b, one->n);
         for (int j = 0; j < one->n; ++j)
            printf(" %g", one->v[j]);
         printf(" | %d %d %s '%s' %s %s %d %d %d\n", one->p.a, one->q.c, one->m.GetName(), one->s[0].Data(),
                one->s[1].Data(), one->ms[1].GetName(), one->ps[0].a, one->ps[1].a, one->y);
      }
      for (auto one : {b1, b2})
         printf("%d %g %d %d\n", one->a, one->b, one->q.c, one->w);
   }
}
