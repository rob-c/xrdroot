double spline3even3default(double x) {
   const int fNp = 3, fKstep = 1;
   const double fDelta = 1, fXmin = 0, fXmax = 2;
   const double fX[3] = { 0, 1, 2 };
   const double fY[3] = { 1, 1.5, 3 };
   const double fB[3] = { 0, 1, 2 };
   const double fC[3] = { 0.5, 0.5, 1 };
   const double fD[3] = { 0, 0, 0.5 };
   int klow=0;
   if(x<=fXmin) klow=0;
   else if(x>=fXmax) klow=fNp-1;
   else {
     if(fKstep) {
       // Equidistant knots, use histogramming
       klow = int((x-fXmin)/fDelta);
       if (klow > fNp-1) klow = fNp-1;
     } else {
       int khig=fNp-1, khalf;
       // Non equidistant knots, binary search
       while(khig-klow>1)
         if(x>fX[khalf=(klow+khig)/2]) klow=khalf;
         else khig=khalf;
     }
   }
   // Evaluate now
   double dx=x-fX[klow];
   return (fY[klow]+dx*(fB[klow]+dx*(fC[klow]+dx*fD[klow])));
}
