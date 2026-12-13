// Objects of a class with arrays its own members count, split as TTree::Branch splits them: the
// donor of the split writer's counted arrays. Written by ROOT 6.40.04:
//   root.exe -l -b -q 'counted_members.C+("counted-members-6.40.root")'
#include "TFile.h"
#include "TTree.h"
class Inner {
public:
   Int_t k = 0;
   Double_t *dd = nullptr; //[k]
   ClassDefNV(Inner, 1)
};
class Deep {
public:
   Inner i2;
   Int_t c = 2;
   UInt_t *e = nullptr; //[c]
   ClassDefNV(Deep, 1)
};
class Based {
public:
   Int_t m = 0;
   Float_t *bf = nullptr; //[m]
   virtual ~Based() {}
   ClassDef(Based, 1)
};
class Outer : public Based {
public:
   Int_t n = 0;
   Short_t *s = nullptr;    //[n]
   Double32_t *p = nullptr; //[n][0,10,12]
   Double32_t w[2] = {1, 2.5}; //[0,10,12]
   Inner in;
   Deep de;
   Int_t last = 7;
   ClassDef(Outer, 1)
};
void counted_members(const char *name = "counted.root")
{
   TFile f(name, "recreate");
   Outer *o = new Outer;
   o->s = new Short_t[5];
   o->p = new Double32_t[5];
   o->bf = new Float_t[5];
   o->in.dd = new Double_t[5];
   o->de.i2.dd = new Double_t[5];
   o->de.e = new UInt_t[2]{3, 4};
   const char *names[3] = {"o", "q.", "r"};
   for (int which = 0; which < 3; which++) {
      TTree t(Form("t%d", which), "counted members");
      t.Branch(names[which], &o, 32000, which < 2 ? 99 : 1);
      for (int i = 0; i < 6; i++) {
         o->n = i % 4;
         o->m = (i + 1) % 3;
         o->in.k = (i * 2) % 5;
         for (int j = 0; j < 5; j++) {
            o->s[j] = 10 * i + j;
            o->p[j] = i + j * .25;
            o->bf[j] = i - j * .5;
            o->in.dd[j] = i * j * .125;
         }
         t.Fill();
      }
      t.Write();
   }
}
