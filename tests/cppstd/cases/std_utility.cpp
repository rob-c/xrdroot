// The standard's small utilities a macro declares against: allocators, bind, char_traits,
// initializer_list, basic_string, ios_base and enable_if.
#include <algorithm>
#include <cstdio>
#include <functional>
#include <initializer_list>
#include <memory>
#include <string>
#include <type_traits>

struct Subtract {
   int operator()(int a, int b) const { return a - b; }
};

template <typename T>
std::enable_if_t<std::is_integral_v<T>, T> twice(T x) {
   return 2 * x;
}

static int sum_list(std::initializer_list<int> values) {
   int total = 0;
   for (int each : values) total += each;
   return total;
}

int main() {
   std::basic_string<char> text("hello");
   printf("%lu %s\n", (unsigned long)text.size(), text.substr(0, 2).c_str());

   std::initializer_list<int> listed = {1, 2, 3};
   printf("%lu %d\n", (unsigned long)listed.size(), sum_list({4, 5, 6}));

   printf("%lu %d\n", (unsigned long)std::char_traits<char>::length("abc"),
          std::char_traits<char>::compare("ab", "ac", 2) < 0);

   auto add_ten = std::bind([](int x, int y) { return x + y; }, std::placeholders::_1, 10);
   printf("%d %d\n", add_ten(5), Subtract()(5, 3));

   std::function<int(int)> doubled = [](int x) { return 2 * x; };
   printf("%d\n", doubled(4));

   std::allocator<double> block;
   double *values = block.allocate(2);
   values[0] = 1.5;
   values[1] = 2.5;
   printf("%.1f %.1f\n", values[0], values[1]);
   block.deallocate(values, 2);

   printf("%d %d %d\n", std::ios_base::beg, std::ios_base::out, std::ios_base::goodbit);
   printf("%d\n", twice(21));
   return 0;
}
