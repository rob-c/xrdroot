double spline3uneven7e1(double x) {
   const int fNp = 7, fKstep = 0;
   const double fDelta = -1, fXmin = 0, fXmax = 6;
   const double fX[7] = { 0, 0.40000000000000002, 1.5, 1.75, 2,
                        3.5, 6 };
   const double fY[7] = { 3, 2.8589037248060003, 2.2490445997385891, 2.1097390353546994, 1.9822895944753056,
                        1.6072232920826515, 2.0195236621876687 };
   const double fB[7] = { -0.2514515203670204, -0.44136086501613364, -0.57166466652069348, -0.54619243075102419, -0.44462567363461103,
                        -0.42457833271096401, 2.25 };
   const double fC[7] = { -0.28489539551205822, -0.18987796611072449, 0.071419964742942099, 0.030468978335735031, 0.37579805012991851,
                        -0.36243315618082061, 2.5 };
   const double fD[7] = { 0.079181191167777831, 0.079181191167777984, -0.054601315209609425, 0.46043876239224346, -0.16405137918016424,
                        0.23929301939280356, 0.16492014804200689 };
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
