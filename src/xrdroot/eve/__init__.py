"""An event display's scene, as numbers: what an element hands to the page that draws it.

A display in a web browser is sent buffers - vertices, normals, indices and a placement - and
draws them itself. What is in them is worked out here, in plain Python and NumPy: the path of a
charged particle in a magnetic field, the cone of a jet, the towers of a calorimeter, the
projection of all of these on a plane, and the solids a geometry's shapes are cut out of. The
names ROOT gives them, and the tree of elements, are :mod:`xrdroot.pyroot.eve7`'s.
"""
