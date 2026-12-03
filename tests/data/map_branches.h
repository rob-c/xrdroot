// The dictionary ROOT needs before it will write a *branch of an associative container* -
// the shape roottest's io/cpp11Containers/{unorderedMap,Names,forwardList,unorderedSet} tests
// branch at their ColumnWise stop, and the one tests/data/th1f_key.h is the recipe for.
//
//   rootcling -f mbDict.cxx -s libmapbranches.so -I tests/data tests/data/map_branches.h
//   c++ -std=c++17 -shared -fPIC -o libmapbranches.so mbDict.cxx $(root-config --cflags) \
//       -L$(root-config --libdir) -lCore -lRIO -lHist
//   root -l -b -q tests/data/map_branches.C     # writes tests/data/map-branches-6.40.root
#ifndef MAP_BRANCHES_H
#define MAP_BRANCHES_H

#include <complex>
#include <forward_list>
#include <map>
#include <unordered_map>
#include <utility>
#include <vector>

#ifdef __ROOTCLING__
#pragma link C++ class std::map<int,double>+;
#pragma link C++ class std::map<float,double>+;
#pragma link C++ class std::map<Long64_t,double>+;
#pragma link C++ class std::unordered_map<int,double>+;
#pragma link C++ class std::forward_list<std::complex<double> >+;
#pragma link C++ class std::forward_list<std::complex<float> >+;
#pragma link C++ class std::vector<std::pair<int,double> >+;
#endif

#endif
