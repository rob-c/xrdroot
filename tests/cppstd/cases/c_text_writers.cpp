#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <iostream>

int main() {
   char buf[8];
   int n = snprintf(buf, sizeof buf, "%d-%s", 42, "abcdef");
   printf("%d|%s|\n", n, buf);
   char other[8] = "hi";
   strcpy(buf, other);
   printf("%s\n", buf);
   strcat(buf, "!");
   printf("%s\n", buf);
   strncpy(buf, "abcdef", 2);
   buf[2] = 0;
   printf("%s\n", buf);
   printf("%d\n", memcmp("abc", "abd", 3) < 0);
   int zeroes[4] = {5, 5, 5, 5};
   memset(zeroes, 0, 4);
   printf("%d %d\n", zeroes[0], zeroes[3]);
   snprintf(buf, sizeof buf, "x");
   printf("[%s]\n", buf);
   char copy[8];
   memcpy(copy, other, 2);
   printf("[%c%c]\n", copy[0], copy[1]);
   return 0;
}
