// Writes friends-6.40.root: what ROOT says of a tree's friends, and trees with no branches.
// friends-weights.root, which two of the friends are in, is only there to be named.
void friends_donor()
{
   int w = 7, x = 42;
   auto weights = TFile::Open("friends-weights.root", "RECREATE");
   auto ext = new TTree("ext", "weights");
   ext->Branch("w", &w, "w/I");
   ext->Fill();
   ext->Fill();
   ext->Write();
   weights->Close();
   weights = TFile::Open("friends-weights.root");
   ext = weights->Get<TTree>("ext");

   auto file = TFile::Open("friends-6.40.root", "RECREATE");
   auto empty = new TTree("empty", "nothing in it");
   empty->Write();
   auto filled = new TTree("filled", "filled, with no branches");
   filled->Fill();
   filled->Fill();
   filled->Write();
   auto parent = new TTree("parent", "read beside four others");
   auto beside = new TTree("beside", "in the same file");
   beside->Branch("x", &x, "x/I");
   for (int i = 0; i < 2; ++i) {
      parent->Fill();
      beside->Fill();
   }
   parent->AddFriend(beside);
   parent->AddFriend("ext", "friends-weights.root");
   parent->AddFriend("al=ext", "friends-weights.root");
   parent->AddFriend(ext, "given");
   parent->Write();
   beside->Write();
   file->Close();
   weights->Close();
}
