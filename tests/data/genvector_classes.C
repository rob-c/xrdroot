// One of everything GenVector's rotations, boosts, motions and planes do, printed at 15 digits.
// data/genvector-classes-6.40.txt is what ROOT 6.40.04 printed of it.
#include <iostream>
#include <vector>
using namespace ROOT::Math;
void line(const char *what) { std::cout << "# " << what << std::endl; }
void genvector_classes() {
   std::cout.precision(15);
   EulerAngles e(0.1, 0.2, 0.3); AxisAngle aa(XYZVector(1, 2, 3), 0.5); Quaternion q(aa); RotationZYX z(0.4, 0.5, 0.6); Rotation3D m(e);
   RotationX rx(0.3); RotationY ry(0.4); RotationZ rz(0.5); Boost b(0.1, 0.2, 0.3); BoostX bx(0.2); BoostY by(0.3); BoostZ bz(0.4);
   XYZVector v(1, 2, 3); XYZPoint p(1, 2, 3); PxPyPzEVector l(1, 2, 3, 5);
   line("printed"); std::cout << e << aa << q << z << m << rx << ry << rz << b << bx << by << bz << LorentzRotation(b) << Translation3D(v) << Transform3D(e, v) << Plane3D(1, 2, 3, 4) << std::endl;
   line("converted");
   { EulerAngles f; f = m; std::cout << f; f = z; std::cout << f; f = q; std::cout << f; f = aa; std::cout << f; f = rx; std::cout << f; f = rz; std::cout << f; }
   { AxisAngle f; f = m; std::cout << f; f = z; std::cout << f; f = q; std::cout << f; f = e; std::cout << f; f = ry; std::cout << f; }
   { Quaternion f; f = m; std::cout << f; f = z; std::cout << f; f = e; std::cout << f; f = ry; std::cout << f; }
   { RotationZYX f; f = m; std::cout << f; f = e; std::cout << f; f = q; std::cout << f; f = aa; std::cout << f; f = rx; std::cout << f; }
   line("multiplied");
   std::cout << e * m << e * aa << e * e << e * q << e * rx << e * ry << e * rz;
   std::cout << z * m << z * aa << z * z << z * q << z * rx << z * ry << z * rz;
   std::cout << aa * m << aa * aa << aa * e << aa * q << aa * rx << aa * ry << aa * rz;
   std::cout << q * m << q * aa << q * e << q * q << q * rx << q * ry << q * rz;
   std::cout << m * m << m * aa << m * e << m * q << m * rx << m * ry << m * rz;
   std::cout << rx * rx << rx * ry << rz * rx << rx * m << rx * e << ry * aa << rz * q << rx * z << std::endl;
   line("inverted");
   std::cout << e.Inverse() << z.Inverse() << aa.Inverse() << q.Inverse() << m.Inverse() << rx.Inverse() << b.Inverse() << bx.Inverse() << LorentzRotation(b).Inverse() << Transform3D(e, v).Inverse() << Translation3D(v).Inverse();
   { EulerAngles f(e); f.Invert(); std::cout << f; }
   line("applied");
   std::cout << e * v << e * p << e * l << rx * v << aa * Polar3DVector(1, 0.5, 0.5) << b * l << bx * l << by * l << bz * l << LorentzRotation(e) * l << std::endl;
   line("distance"); std::cout << Distance(e, z) << " " << e.Distance(aa) << " " << aa.Distance(m) << " " << z.Distance(rx) << std::endl;
   line("boosts");
   { LorentzRotation r(b); std::cout << r * e << r * b << r * bx << r * r << LorentzRotation(rx) << LorentzRotation(bz); LorentzRotation s(r); s *= rx; std::cout << s; }
   std::cout << b.BetaVector() << bx.BetaVector() << bx.Beta() << " " << bx.Gamma() << Boost(by) << std::endl;
   { Boost c(0.1, 0.1, 0.1); c.SetComponents(1., 1., 1.); std::cout << c; BoostX d(0.5); d.SetBeta(1.5); std::cout << d << std::endl; }
   line("motions");
   Transform3D t(e, v); Translation3D d(1, 1, 2);
   std::cout << t * t << t * d << d * t << t * rx << t * m << Rotation3D(rx) * t << rx * t << d * e << Rotation3D(e) * d << rz * d << d * d;
   std::cout << t * v << t * p << t * l << d * v << d * p << d * l << t.ApplyInverse(p) << t.ApplyInverse(v) << std::endl;
   std::cout << t(Plane3D(1, 2, 3, 4));
   std::cout << t.Rotation() << t.Translation() << Transform3D(d) << Transform3D(v) << Transform3D(rx) << Transform3D(e, d);
   std::cout << Translation3D(p, XYZPoint(3, 3, 3)) << Transform3D(XYZPoint(0, 0, 0), XYZPoint(1, 0, 0), XYZPoint(0, 1, 0), XYZPoint(1, 1, 1), XYZPoint(1, 2, 1), XYZPoint(1, 1, 2));
   { EulerAngles f; XYZVector w; t.GetDecomposition(f, w); std::cout << f << w << std::endl; }
   line("planes");
   { Plane3D one(v, p), two(XYZPoint(1, 0, 0), XYZPoint(0, 1, 0), XYZPoint(0, 0, 1)); std::cout << one << two << one.Normal() << two.HesseDistance() << " " << one.Distance(XYZPoint(1, 1, 1)) << Plane3D() << std::endl; }
   line("components");
   { double a, g, c; e.GetComponents(a, g, c); std::cout << a << " " << g << " " << c << std::endl; double r[9]; m.GetComponents(r, r + 9); std::cout << r[1] << " " << r[3] << std::endl;
     std::vector<double> w(4); q.GetComponents(w.begin(), w.end()); std::cout << w[0] << " " << w[3] << std::endl; Quaternion f(w.begin(), w.end()); std::cout << f;
     XYZVector x1, x2, x3; m.GetComponents(x1, x2, x3); std::cout << x1 << x2 << x3 << Rotation3D(x1, x2, x3) << m(1, 2) << " " << m(2, 1) << std::endl;
     TMatrixD mat(3, 3); m.GetRotationMatrix(mat); std::cout << mat(0, 1) << " " << mat(1, 0); { Rotation3D k; k.SetRotationMatrix(mat); std::cout << k; } double angle; rx.GetComponents(angle); std::cout << angle << std::endl;
     XYZVector axis; aa.GetComponents(axis, angle); std::cout << axis << angle << std::endl; }
   line("rectified");
   { Rotation3D f(1, 0.01, 0, 0, 1.01, 0, 0, 0, 1); f.Rectify(); std::cout << f; Quaternion g(1, 1, 1, 1); g.Rectify(); std::cout << g; AxisAngle h(v, 7); h.Rectify(); std::cout << h; EulerAngles k(4, -1, 9); std::cout << k << RotationX(7) << std::endl; }
   std::cout << (rx == RotationX(0.3)) << (rx == RotationX(0.2)) << (e != EulerAngles(0.1, 0.2, 0.3)) << (Transform3D(e, v) == t) << std::endl;
}
