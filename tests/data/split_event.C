// A class of every member TTree::Branch splits in a way of its own, filled and written once.
#include "TBits.h"
#include "TClonesArray.h"
#include "TFile.h"
#include "TH1F.h"
#include "TRef.h"
#include "TRefArray.h"
#include "TTree.h"
#include <cstdio>
#include <cstring>

class Hit : public TObject {
public:
   Float_t fE = 0;
   Double32_t fCharge = 0; //[-1,1,2]
   Double32_t fAt[3];      //[-30,30,16]
   Int_t fN = 0;
   Double32_t *fValues = nullptr; //[fN][0,3]
   TBits fTrigger;
   Hit() {}
   Hit(Float_t e, Int_t n) : fE(e), fCharge(n - 1), fN(n), fTrigger(16)
   {
      if (n > 0) fValues = new Double32_t[n];
      for (Int_t i = 0; i < n; i++) fValues[i] = i + 1;
      for (Int_t i = 0; i < 3; i++) fAt[i] = e * i;
      fTrigger.SetBitNumber(n);
   }
   ClassDefOverride(Hit, 1)
};

class Head {
public:
   Int_t fRun = 0, fDate = 0;
   virtual ~Head() {}
   ClassDef(Head, 1)
};

class Evt : public TObject {
public:
   char fType[8];
   char *fName = nullptr;
   Int_t fN = 0;
   Double32_t *fClosest = nullptr; //[fN][0,0,6]
   Double32_t fMatrix[2][2];
   Head fHead;
   TClonesArray *fHits = nullptr; //->
   TRefArray *fHigh = nullptr;
   TRef fLast;
   TRef fWeb; //EXEC:GetWeb a histogram kept elsewhere
   TH1F *fH = nullptr;
   TBits fBitsOf;
   Bool_t fValid = kFALSE;
   Evt()
   {
      memset(fType, 0, 8);
      fHits = new TClonesArray("Hit", 10);
      fHigh = new TRefArray;
      fH = new TH1F("h", "h", 4, 0, 4);
      fH->SetDirectory(nullptr);
      fWeb.SetAction(this);
      fClosest = new Double32_t[8];
   }
   void Build(Int_t n)
   {
      fHits->Clear("C");
      fHigh->Delete();
      snprintf(fType, 8, "kind%d", n);
      fN = n;
      fHead.fRun = 200 + n;
      for (Int_t i = 0; i < 4; i++) fMatrix[i / 2][i % 2] = i * n;
      for (Int_t i = 0; i < n; i++) {
         fClosest[i] = i + 0.1;
         Hit *hit = new ((*fHits)[i]) Hit(i + 0.1, i % 3);
         if (i % 2) fHigh->Add(hit);
         fLast = hit;
      }
      fH->Fill(n);
      fBitsOf.SetBitNumber(n);
      fValid = n % 2;
   }
   ClassDefOverride(Evt, 1)
};

void split_event(const char *name)
{
   TFile f(name, "RECREATE");
   TTree t("t", "events");
   Evt *e = new Evt;
   t.Branch("event", &e, 16000, 99);
   t.Branch("whole", &e, 16000, 0);
   for (Int_t i = 1; i < 5; i++) {
      e->Build(i);
      t.Fill();
   }
   t.Write();
}

void split_show(const char *name)
{
   TFile f(name);
   TTree *t = (TTree *)f.Get("t");
   t->Print();
   t->Show(3);
}
