// Three shares that must come to one, none below nought, the first two together at most 0.7.
#include "TGondzioSolver.h"
#include "TMehrotraSolver.h"
#include "TQpProbDens.h"

template <class T> void solve(const char *name)
{
   const Int_t n = 3;
   TVectorD c(n), xlo(n), ixlo(n), xup(n), ixup(n), b(1), clo(1), iclo(1), cup(1), icup(1);
   TMatrixDSym Q(n);
   TMatrixD A(1, n), C(1, n);
   c[0] = -1; c[1] = -0.5; c[2] = -0.25;
   Q(0, 0) = 1; Q(1, 1) = 2; Q(2, 2) = 4; Q(0, 1) = Q(1, 0) = 0.5;
   A = 1; b = 1; ixlo = 1;
   C(0, 0) = C(0, 1) = 1; icup = 1; cup = 0.7;

   TQpProbDens *qp = new TQpProbDens(n, 1, 1);
   TQpDataDens *data = (TQpDataDens *)qp->MakeData(c, Q, xlo, ixlo, xup, ixup, A, b, C, clo, iclo, cup, icup);
   TQpVar *vars = qp->MakeVariables(data);
   TQpResidual *left = qp->MakeResiduals(data);
   T *solver = new T(qp, data, 10);
   const Int_t status = solver->Solve(data, vars, left);
   const TVectorD found = vars->fX;
   printf("%s: status %d after %d iterations\n", name, status, solver->fIter);
   printf("x = %.6f %.6f %.6f, value %.6f\n", found[0], found[1], found[2], data->ObjectiveValue(vars));
   printf("y = %.6f z = %.6f s = %.6f\n", vars->fY[0], vars->fZ[0], vars->fS[0]);
   printf("u = %.6f pi = %.6f gamma = %.6f, %d and %d\n", vars->fU[0], vars->fPi[0], vars->fGamma[2],
          vars->fV.GetNoElements(), vars->fW.GetNoElements());
   printf("pairs %d, size %.1f, mu below %g: %d\n", vars->fNComplementaryVariables, solver->DataNorm(),
          solver->GetMuTol(), vars->GetMu() < solver->GetMuTol());
   delete qp; delete data; delete vars; delete left; delete solver;
}

void quadp()
{
   solve<TGondzioSolver>("Gondzio");
   solve<TMehrotraSolver>("Mehrotra");
}
