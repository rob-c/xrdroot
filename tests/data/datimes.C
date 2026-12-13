// The calendar of TTimeStamp and TDatime's one number: data/datimes.txt is what ROOT 6.40.04
// printed. The second moment is asked of in UTC, whichever time zone runs it.
void datimes()
{
   printf("%d %d %d %d %d\n", TTimeStamp::GetDayOfYear(29, 2, 2024), TTimeStamp::GetDayOfWeek(13, 12, 2026),
          TTimeStamp::GetWeek(1, 1, 2027), TTimeStamp::IsLeapYear(2100), TTimeStamp::IsLeapYear(2000));
   TDatime a(1995, 1, 1, 0, 0, 0), b(2026, 12, 13, 4, 5, 6), c(2058, 12, 31, 23, 59, 59);
   printf("%u %u %u\n", a.Get(), b.Get(), c.Get());
}
