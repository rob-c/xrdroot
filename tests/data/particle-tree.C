/// \file
/// The donor of ``particle-tree-6.40.root``: a tree whose one branch is a
/// ``TClonesArray`` of ``TParticle``, filled with three entries of three particles
/// whose numbers the tests hold xrdroot to. ROOT 6.40.04 wrote the file with
///
///     root -l -b -q particle-tree.C        (the function is particle_tree)
///
/// and split the array into a branch per member, as ``TTree::Branch`` splits one.
void particle_tree()
{
   TFile f("particle-tree-6.40.root","RECREATE");
   TTree t("t","a tree of TParticle clones arrays");
   TClonesArray *particles = new TClonesArray("TParticle", 10);
   t.Branch("particles", &particles);
   for (Int_t e = 0; e < 3; ++e) {
      particles->Clear("C");
      new ((*particles)[0]) TParticle(211, 1, -1, -1, 1, 2,
         0.3 + e, -0.4, 0.5, 1.2, 1.5, -2.5, 3.5, 0.25);
      TParticle *pip = new ((*particles)[1]) TParticle(211, 1, 0, 0, -1, -1,
         -0.1, 0.2, 0.3, 0.6, 1.5, -2.5, 3.5, 0.25);
      pip->SetWeight(0.5f);
      TParticle *pim = new ((*particles)[2]) TParticle(-211, 1, 0, 0, -1, -1,
         -0.2 + e, -0.6, 0.2, 0.7, 1.5, -2.5, 3.5, 0.25);
      pim->SetPolarisation(0.7, 0.2, -0.5);
      t.Fill();
   }
   t.Write();
   f.Close();
}
