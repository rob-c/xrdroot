#include "Math/RanluxppEngine.h"

#include "gtest/gtest.h"

using namespace ROOT::Math;

TEST(RanluxppEngine, Draws)
{
   RanluxppEngine2048 rng(314159265);
   EXPECT_EQ(rng.IntRndm(), 39378223178113);
   EXPECT_EQ(rng.Rndm(), 0.57072241146576274673);
   rng.Skip(8);
   EXPECT_EQ(rng.IntRndm(), 52221857391813);
   rng.SetSeed(314159265);
   EXPECT_EQ(rng.IntRndm(), 39378223178113);
}

TEST(RanluxppEngine, EveryClass)
{
   RanluxppEngine24 a; EXPECT_GE(a.Rndm(), 0.0); EXPECT_LT(a.Rndm(), 1.0);
   RanluxppEngine2048 b; EXPECT_GE(b.Rndm(), 0.0); EXPECT_LT(b.Rndm(), 1.0);
   RanluxppCompatEngineJamesP3 c; EXPECT_GE(c.Rndm(), 0.0); EXPECT_LT(c.Rndm(), 1.0);
   RanluxppCompatEngineJamesP4 d; EXPECT_GE(d.Rndm(), 0.0); EXPECT_LT(d.Rndm(), 1.0);
   RanluxppCompatEngineGslRanlxs0 e; EXPECT_GE(e.Rndm(), 0.0); EXPECT_LT(e.Rndm(), 1.0);
   RanluxppCompatEngineGslRanlxs1 f; EXPECT_GE(f.Rndm(), 0.0); EXPECT_LT(f.Rndm(), 1.0);
   RanluxppCompatEngineGslRanlxs2 g; EXPECT_GE(g.Rndm(), 0.0); EXPECT_LT(g.Rndm(), 1.0);
   RanluxppCompatEngineGslRanlxd1 h; EXPECT_GE(h.Rndm(), 0.0); EXPECT_LT(h.Rndm(), 1.0);
   RanluxppCompatEngineGslRanlxd2 i; EXPECT_GE(i.Rndm(), 0.0); EXPECT_LT(i.Rndm(), 1.0);
   RanluxppCompatEngineLuescherRanlxs0 j; EXPECT_GE(j.Rndm(), 0.0); EXPECT_LT(j.Rndm(), 1.0);
   RanluxppCompatEngineLuescherRanlxs1 k; EXPECT_GE(k.Rndm(), 0.0); EXPECT_LT(k.Rndm(), 1.0);
   RanluxppCompatEngineLuescherRanlxs2 l; EXPECT_GE(l.Rndm(), 0.0); EXPECT_LT(l.Rndm(), 1.0);
   RanluxppCompatEngineLuescherRanlxd1 m; EXPECT_GE(m.Rndm(), 0.0); EXPECT_LT(m.Rndm(), 1.0);
   RanluxppCompatEngineLuescherRanlxd2 n; EXPECT_GE(n.Rndm(), 0.0); EXPECT_LT(n.Rndm(), 1.0);
   RanluxppCompatEngineStdRanlux24 o; EXPECT_GE(o.Rndm(), 0.0); EXPECT_LT(o.Rndm(), 1.0);
   RanluxppCompatEngineStdRanlux48 p; EXPECT_GE(p.Rndm(), 0.0); EXPECT_LT(p.Rndm(), 1.0);
}
