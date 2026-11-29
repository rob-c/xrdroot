// A class a macro declares, and its container dictionary, for
// ``tests/data/vector_of_class.C``.
//
// ``rootcling`` needs a header to read the pragmas out of, and the container
// needs a dictionary of its own before ROOT can write a branch of one: without
// it ``TTree::Branch`` has no ``TVirtualCollectionProxy`` to lay the entries
// out with. The class carries no ``ClassDef``, which is what a macro's class
// looks like, so ROOT gives it version 1 and the checksum its members make.
#ifndef VECTOR_OF_CLASS_H
#define VECTOR_OF_CLASS_H

class VectorItem {
public:
   int fInt = 0;
   double fDouble = 0;
};

#ifdef __ROOTCLING__
#pragma link C++ class VectorItem+;
#pragma link C++ class std::vector<VectorItem>+;
#endif

#endif
