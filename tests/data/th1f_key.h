// The dictionary ROOT needs before it will write a *container of histograms* as a file key -
// the shape roottest's io/cpp11Containers/{unorderedMap,unorderedSet,forwardList,Names} tests
// write, and the one tests/data/complex_key.h is the recipe for.
//
//   rootcling -f tkDict.cxx -s libth1fkey.so -I tests/data tests/data/th1f_key.h
//   c++ -shared -fPIC -o libth1fkey.so tkDict.cxx $(root-config --cflags) \
//       -L$(root-config --libdir) -lCore -lRIO -lHist
//   root -l -b -q tests/data/th1f_key.C     # writes tests/data/th1f-key-6.40.root
#ifndef TH1F_KEY_H
#define TH1F_KEY_H

#include <map>
#include <set>
#include <vector>

#include <TH1F.h>

#ifdef __ROOTCLING__
#pragma link C++ class std::map<int,TH1F>+;
#pragma link C++ class std::map<int,std::vector<TH1F> >+;
#endif

#endif
