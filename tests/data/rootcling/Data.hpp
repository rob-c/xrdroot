namespace experiment { struct Data { int id; }; struct Reading: Data { double pt; int bins[2][3]; int times(int n) const { return n * id; } }; }
