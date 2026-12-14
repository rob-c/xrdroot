// What ROOT 6.40 makes of the browsers a web window may be shown in, and of their addresses.
#include <ROOT/RWebDisplayArgs.hxx>
using A = ROOT::RWebDisplayArgs;
void p(const char *what, const A &a) { printf("%s | %d %s | %dx%d %d %d | url '%s' opt '%s' full '%s' | exec '%s' | %d%d%d %d%d%d | extra '%s' widget '%s'\n", what, (int)a.GetBrowserKind(), a.GetBrowserName().c_str(), a.GetWidth(), a.GetHeight(), a.GetX(), a.GetY(), a.GetUrl().c_str(), a.GetUrlOpt().c_str(), a.GetFullUrl().c_str(), a.GetCustomExec().c_str(), a.IsInteractiveBrowser(), a.IsLocalDisplay(), a.IsSupportHeadless(), a.IsBatchMode(), a.IsHeadless(), a.IsStandalone(), a.GetExtraArgs().c_str(), a.GetWidgetKind().c_str()); }
void webargs() {
  for (auto s : {"", "chrome", "Chrome", "edge", "safari", "firefox", "native", "cef", "qt6", "qt5", "qt", "local", "default", "dflt", "browser", "server", "embed", "off", "no", "on", "yes", "bla", "mybrowser $url", "chrome:800x600", "chrome:800x600+10+20", "chrome:+10+20", "1024x768", "server:8080", "1024x768+3+4", "chrome;600x500", "web", "chromeish", "xx:800x600", "headless", "safari:foo", "embed:12"})
    p(Form("[%s]", s), A(s));
  p("size", A(300, 200)); p("size4", A(300, 200, 5, 6, "firefox"));
  A a; a.SetUrl("http://h/p"); p("url", a); a.SetUrlOpt("x=1"); p("opt", a); a.AppendUrlOpt("y=2"); p("more", a); a.AppendUrlOpt("&z=3"); p("amp", a); a.AppendUrlOpt(""); p("none", a);
  a.SetUrl("http://h/p?k=1"); p("query", a); a.SetUrl("http://h/p#f"); p("hash", a); a.SetUrl(""); p("bare", a);
  A b("chrome"); b.SetCustomExec("run $url"); p("custom", b); b.SetBrowserKind("firefox"); p("back", b); b.SetBrowserKind(A::kCEF); p("enum", b); b.SetHeadless(); b.SetBatchMode(); b.SetStandalone(false); p("flags", b);
  b.SetBrowserKind("chrome"); p("chromehl", b);
  A c; c.AppendUrlOpt("q=1"); p("first", c);
}
