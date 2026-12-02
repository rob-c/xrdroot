// Written by ROOT 6.40.04, run interpreted: root -b -q split_objects.C
// Write split-objects-6.40.root: objects of classes a macro declares, split as TTree::Branch
// splits them. "deep" (split level 99, shown while it is being filled) holds two objects of a
// class standing on a base that stands on TObject: a TString, fixed arrays, object members
// with a TObject base of their own and a TClonesArray of a class with a base, a fixed array and
// a TString. "scene" (split level 2, printed while it is being filled) holds a
// TVector3 written whole, and two TClonesArrays, the objects of one naming objects of the
// other through a TRefArray - so their fBits carry the process index of a referenced object.
#include "TClonesArray.h"
#include "TFile.h"
#include "TProcessID.h"
#include "TRefArray.h"
#include "TString.h"
#include "TTree.h"
#include "TVector3.h"

class Tag : public TObject {
public:
   Int_t fTag = 0;
   ClassDefOverride(Tag, 1)
};

class Mark : public Tag {
public:
   Int_t fN = 0;
   UShort_t fT[3] = {0, 0, 0};
   TString fLabel;
   ClassDefOverride(Mark, 1)
};

class Pocket : public TObject {
public:
   Int_t fSize = 0;
   TClonesArray *fMarks;
   Pocket() : fMarks(new TClonesArray("Mark", 4)) {}
   ClassDefOverride(Pocket, 1)
};

class Base : public TObject {
public:
   Int_t fStamp = 0;
   Pocket fPocket;
   ClassDefOverride(Base, 1)
};

class Deep : public Base {
public:
   TString fName;
   Double_t fX = 0;
   Short_t fS[2] = {0, 0};
   Tag fFirst;
   ClassDefOverride(Deep, 1)
};

class Spot : public TObject {
public:
   Float_t fX = 0;
   ClassDefOverride(Spot, 1)
};

class Stroke : public TObject {
public:
   Float_t fP = 0;
   TRefArray fSpots;
   ClassDefOverride(Stroke, 1)
};

class Scene : public TObject {
public:
   TVector3 fOrigin;
   Int_t fN = 0;
   TClonesArray *fStrokes;
   TClonesArray *fSpots;
   Scene() : fStrokes(new TClonesArray("Stroke", 4)), fSpots(new TClonesArray("Spot", 8)) {}
   ClassDefOverride(Scene, 1)
};

void split_objects()
{
   TFile f("split-objects-6.40.root", "RECREATE");
   TTree deep("deep", "a class on a base, split");
   Deep *d = new Deep;
   Deep *e = new Deep;
   deep.Branch("d", "Deep", &d, 8000, 99);
   deep.Branch("e", "Deep", &e, 8000, 99);
   for (Int_t entry = 0; entry < 3; ++entry) {
      for (Deep *one : {d, e}) {
         Int_t shift = one == d ? 0 : 1000;
         one->fStamp = 100 + entry + shift;
         one->fName = TString::Format("deep-%d", entry + shift);
         one->fX = 0.5 * entry;
         one->fS[0] = entry;
         one->fS[1] = -entry;
         one->fFirst.fTag = 7 * entry + shift;
         one->fPocket.fSize = entry + 1;
         one->fPocket.fMarks->Clear();
         for (Int_t i = 0; i <= entry; ++i) {
            Mark *m = new ((*one->fPocket.fMarks)[i]) Mark;
            m->fTag = i;
            m->fN = 10 * entry + i + shift;
            m->fLabel = TString::Format("m%d", i);
            for (Int_t k = 0; k < 3; ++k)
               m->fT[k] = entry + i + k;
         }
      }
      deep.Fill();
   }
   deep.Show(2);
   TTree scene("scene", "objects naming objects, split at 2");
   Scene *s = new Scene;
   scene.Branch("s", "Scene", &s, 8000, 2);
   for (Int_t entry = 0; entry < 3; ++entry) {
      Int_t count = TProcessID::GetObjectCount();
      s->fStrokes->Clear();
      s->fSpots->Clear();
      s->fOrigin.SetXYZ(entry, -entry, 0.25);
      s->fN = entry + 2;
      for (Int_t i = 0; i < 2; ++i) {
         Stroke *stroke = new ((*s->fStrokes)[i]) Stroke;
         stroke->fP = entry + 0.5 * i;
         for (Int_t k = 0; k <= entry; ++k) {
            Spot *spot = new ((*s->fSpots)[s->fSpots->GetEntriesFast()]) Spot;
            spot->fX = 100 * entry + 10 * i + k;
            stroke->fSpots.Add(spot);
         }
      }
      scene.Fill();
      TProcessID::SetObjectCount(count);
   }
   scene.Print();
   deep.Write();
   scene.Write();
}
