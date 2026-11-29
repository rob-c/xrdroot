// Standard containers written as a file's KEYS, by ROOT 6.40.04, for
// tests/test_root_collection_keys.py.
//
//   root -l -b -q tests/data/collection_keys.C    # writes collection-keys-6.40.root
//
// A collection key is its length and then each item, with no byte count and no version - which an
// entry of a *branch* of the same container carries - and the key's class is the container's own
// name. A std::set is written in its sorted order, a std::map's item is a key and then its value,
// and a std::string is a one-byte length and then its characters. A collection of a class needs a
// dictionary of the whole collection before ROOT will write one at all, which is why the
// std::vector<std::pair<int,double> > branch of this macro is commented out.
#include <TFile.h>
#include <deque>
#include <list>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>

void collection_keys()
{
   TFile f("collection-keys-6.40.root", "RECREATE");
   std::vector<double> vd;
   vd.push_back(1.5);
   vd.push_back(2.5);
   std::vector<int> vi;
   vi.push_back(7);
   std::vector<int> empty;
   std::list<int> li;
   li.push_back(-1);
   li.push_back(-2);
   std::deque<int> di;
   di.push_back(3);
   std::set<int> si;
   si.insert(4);
   si.insert(2);
   std::map<std::string, int> ms;
   ms["k"] = 9;
   f.WriteObject(&vd, "vd");
   f.WriteObject(&vi, "vi");
   f.WriteObject(&empty, "empty");
   f.WriteObject(&li, "li");
   f.WriteObject(&di, "di");
   f.WriteObject(&si, "si");
   f.WriteObject(&ms, "ms");
   f.Close();
}
