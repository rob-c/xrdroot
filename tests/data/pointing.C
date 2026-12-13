// Objects that name a class twice, whole in a branch, copied.
#include "TFile.h"
#include "TNamed.h"
#include "TTree.h"

class Three : public TObject {
public:
   TNamed *fA = nullptr, *fB = nullptr;
   Int_t fN = 0;
   Three() {}
   void Set(Int_t n)
   {
      delete fA;
      delete fB;
      fA = new TNamed(Form("a%d", n), "first");
      fB = n % 3 ? new TNamed(Form("b%d", n), "second") : nullptr;
      fN = n;
   }
   ClassDefOverride(Three, 1)
};

void pointing()
{
   TFile f("pointing-6.40.root", "RECREATE");
   TTree t("t", "t");
   Three *three = new Three;
   t.Branch("three", &three, 1600, 0);
   for (Int_t i = 0; i < 24; i++) {
      three->Set(i);
      t.Fill();
   }
   f.Write();
}

void pointing_copied(const char *from, const char *name)
{
   TFile old(from);
   TFile f(name, "RECREATE");
   ((TTree *)old.Get("t"))->CloneTree()->Write();
}
