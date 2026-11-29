// <algorithm>'s family beyond sort/copy/find: the searches, the merges, the partitions, the heaps.
#include <algorithm>
#include <vector>
#include <list>
#include <cstdio>
#include <string>

static void show(const char *what, const std::vector<int> &v) {
   printf("%s:", what);
   for (int n : v) printf(" %d", n);
   printf("\n");
}

int main() {
   std::vector<int> v{5, 3, 1, 4, 2};
   std::sort(v.begin(), v.end());
   show("sorted", v);
   printf("%d %d\n", (int)std::is_sorted(v.begin(), v.end()), (int)std::binary_search(v.begin(), v.end(), 4));

   auto low = std::lower_bound(v.begin(), v.end(), 3);
   auto up = std::upper_bound(v.begin(), v.end(), 3);
   printf("%d %d\n", (int)(low - v.begin()), (int)(up - v.begin()));

   std::vector<int> other{2, 4, 6, 8};
   std::vector<int> merged;
   std::merge(v.begin(), v.end(), other.begin(), other.end(), std::back_inserter(merged));
   show("merged", merged);

   std::vector<int> both, onlyA, onlyB;
   std::set_intersection(v.begin(), v.end(), other.begin(), other.end(), std::back_inserter(both));
   std::set_difference(v.begin(), v.end(), other.begin(), other.end(), std::back_inserter(onlyA));
   std::set_union(v.begin(), v.end(), other.begin(), other.end(), std::back_inserter(onlyB));
   show("intersection", both);
   show("difference", onlyA);
   show("union", onlyB);

   std::vector<int> w{1, 2, 3, 4, 5, 6};
   auto odd = std::partition(w.begin(), w.end(), [](int n) { return n % 2 == 1; });
   printf("partition: %d\n", (int)(odd - w.begin()));

   std::vector<int> u{1, 1, 2, 2, 2, 3};
   auto last = std::unique(u.begin(), u.end());
   u.erase(last, u.end());
   show("unique", u);

   printf("%d %d %d\n", (int)std::min(3, 5), (int)std::max(3, 5), (int)std::minmax(3, 5).second);
   printf("%d %d\n", (int)std::min({4, 2, 8}), (int)std::max({4, 2, 8}));

   std::vector<int> h{3, 1, 4, 1, 5};
   std::make_heap(h.begin(), h.end());
   printf("%d %d\n", h.front(), (int)std::is_heap(h.begin(), h.end()));
   std::sort_heap(h.begin(), h.end());
   show("heaped", h);

   printf("%d\n", (int)std::lexicographical_compare(v.begin(), v.end(), other.begin(), other.end()));

   std::vector<int> c{1, 2, 3};
   std::vector<int> d{1, 2, 3};
   printf("%d %d\n", (int)std::equal(c.begin(), c.end(), d.begin()),
          (int)(std::mismatch(c.begin(), c.end(), d.begin()).first - c.begin()));

   std::vector<int> rep{1, 2, 1, 3, 1};
   printf("%lu %d\n", (unsigned long)std::count(rep.begin(), rep.end(), 1), (int)std::any_of(rep.begin(), rep.end(), [](int n) { return n > 2; }));

   int found = 0;
   std::vector<int>::iterator at = std::find_first_of(rep.begin(), rep.end(), d.begin(), d.end());
   printf("%d %d\n", (int)(at - rep.begin()), found);

   std::vector<int> rev{1, 2, 3};
   std::reverse(rev.begin(), rev.end());
   show("reversed", rev);
   std::rotate(rev.begin(), rev.begin() + 1, rev.end());
   show("rotated", rev);
   std::fill(rev.begin(), rev.end(), 9);
   show("filled", rev);
   return 0;
}
