// std::queue, std::stack and std::priority_queue: the adaptors over the containers.
#include <queue>
#include <stack>
#include <vector>
#include <deque>
#include <functional>
#include <cstdio>

int main() {
   std::queue<int> q;
   q.push(1);
   q.push(2);
   q.push(3);
   printf("%lu %d %d\n", (unsigned long)q.size(), q.front(), q.back());
   q.pop();
   printf("%d %d\n", q.front(), (int)q.empty());

   std::stack<int> s;
   s.push(10);
   s.push(20);
   printf("%lu %d\n", (unsigned long)s.size(), s.top());
   s.pop();
   printf("%d %d\n", s.top(), (int)s.empty());

   std::priority_queue<int> pq;
   for (int n : {3, 1, 4, 1, 5}) pq.push(n);
   printf("%d %lu\n", pq.top(), (unsigned long)pq.size());
   pq.pop();
   printf("%d\n", pq.top());

   std::priority_queue<int, std::vector<int>, std::greater<int>> smallest;
   for (int n : {3, 1, 4, 1, 5}) smallest.push(n);
   printf("%d\n", smallest.top());

   std::queue<int, std::deque<int>> dq;
   dq.push(7);
   dq.push(8);
   printf("%d %d\n", dq.front(), dq.back());
   return 0;
}
