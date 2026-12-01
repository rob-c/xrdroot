// Standard containers of a class, written as a file's KEYS, by ROOT 6.40.04, for
// tests/test_root_collection_keys.py. Build and run it as complex_key.h's comment says.
//
// A container's key is ``[u32 count]`` and then each item, with no byte count and no version.
// An item that is a class is *its* own record: ``[u32 byte count | 0x40000000][u16 0][u32
// checksum]`` and then its members in declaration order - so a ``complex<double>``'s two
// numbers, and nothing else. ``u16 0`` says the class has no version of its own and is named by
// the checksum that follows.
#include "complex_key.h"

#include <TFile.h>
#include <TSystem.h>

#include <complex>
#include <list>

void complex_key()
{
   gSystem->Load("libcomplexkey.so");
   std::list<std::complex<double> > cd;
   cd.push_back(std::complex<double>(1, 2));
   cd.push_back(std::complex<double>(3, 4));
   std::list<std::complex<float> > cf;
   cf.push_back(std::complex<float>(1.5f, 2.5f));
   TFile f("complex-key-6.40.root", "RECREATE");
   f.WriteObject(&cd, "cd");
   f.WriteObject(&cf, "cf");
   f.Close();
}
