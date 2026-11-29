// A tree with a std::vector of a class a macro declares, written by ROOT
// 6.40.04, for tests/test_root_vector_of_class.py.
//
//   rootcling -f viDict.cxx -s libvi.so -I. tests/data/vector_of_class.h
//   c++ -shared -fPIC -o libvi.so viDict.cxx \
//       $(root-config --cflags) -L$(root-config --libdir) -lCore -lRIO -lTree
//   root -l -b -q tests/data/vector_of_class.C   # in that same directory
//
// The two branches are the two shapes ROOT writes a container in: at the
// default split level it makes one branch holding nothing, a count leaf named
// after the branch with a trailing underscore, and a leaf per member titled
// ``member[count]``; at split level 0 it writes the container itself, one leaf
// of the container's own type, and each entry is the container's byte count,
// version, length and then every member's values across all its items.
#include "vector_of_class.h"

#include <TFile.h>
#include <TSystem.h>
#include <TTree.h>

void vector_of_class()
{
   gSystem->Load("libvi.so");  // the container's proxy, without which no branch of one writes
   std::vector<VectorItem> items;
   for (int i = 0; i < 3; ++i) {
      VectorItem one;
      one.fInt = i * 10;
      one.fDouble = i * 1.5;
      items.push_back(one);
   }
   TFile file("vector-of-class-6.40.root", "RECREATE");
   TTree tree("tree", "");
   tree.Branch("split", &items);
   tree.Branch("whole", &items, 32000, 0);
   tree.Fill();
   tree.Write();
   file.Close();
}
