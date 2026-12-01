// The header and dictionary ROOT needs before it will write a *container of a class* as a file
// key: ``WriteObject`` of a ``std::list<std::complex<double> >`` refuses without a compiled
// collection proxy - "does not have a compiled CollectionProxy" - so the fixture is built with
// one, as ``vector_of_class.h`` is.
//
//   rootcling -f ckDict.cxx -s libcomplexkey.so -I tests/data tests/data/complex_key.h
//   c++ -shared -fPIC -o libcomplexkey.so ckDict.cxx $(root-config --cflags) \
//       -L$(root-config --libdir) -lCore -lRIO
//   root -l -b -q tests/data/complex_key.C     # writes complex-key-6.40.root
//
// ``std::complex<T>`` is a class of ROOT's own - version 1, two ``TStreamerBasicType`` members
// spelled ``_real`` and ``_imag``, checksums 3676533153 for ``double`` and 777799176 for
// ``float`` - so ROOT describes it in the file and each item of the container is its record.
#ifndef COMPLEX_KEY_H
#define COMPLEX_KEY_H

#include <complex>
#include <list>

#ifdef __ROOTCLING__
#pragma link C++ class std::list<std::complex<double> >+;
#pragma link C++ class std::list<std::complex<float> >+;
#endif

#endif
