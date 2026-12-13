// what TUri's grammar takes and makes, in ROOT's words
void parts(const char *t) {
  TUri u(t);
  printf("<%s> abs %d rel %d uri %d ref %d | %d<%s> %d<%s> %d<%s> %d<%s> %d<%s> %d<%s> %d<%s> | auth <%s> hier <%s> relpart <%s> %d %d %d| <%s>\n", t,
   u.IsAbsolute(), u.IsRelative(), u.IsUri(), u.IsReference(), u.HasScheme(), u.GetScheme().Data(), u.HasUserInfo(), u.GetUserInfo().Data(),
   u.HasHost(), u.GetHost().Data(), u.HasPort(), u.GetPort().Data(), u.HasPath(), u.GetPath().Data(), u.HasQuery(), u.GetQuery().Data(),
   u.HasFragment(), u.GetFragment().Data(), u.GetAuthority().Data(), u.GetHierPart().Data(), u.GetRelativePart().Data(), u.HasHierPart(), u.HasAuthority(), u.HasRelativePart(), u.GetUri().Data());
  TUri n(u); n.Normalise(); printf("   normal <%s> same %d\n", n.GetUri().Data(), n == u);
}
// - whole URIs taken apart, references resolved, and components set after others
void rest() {
  for (auto t : {"", "mailto:a@b", "../x?", "#f", "//h", "x://h:/", "a:b:c", "/x//y", "HTTP://U%7e%aB@H%7e:/p?%7e%aB#%7e%aB"}) { printf("--- %s\n", t); TUri u(t); u.Print("d"); u.Normalise(); u.Print(); }
  for (auto r : {"g", "//x/../y", "http:g/../h", "?q", "/a/./b", "s:", "", "#"}) for (auto b : {"http://a/b/c?q#f", "http://a", "x", "y:z/w"}) printf("%s + %s = <%s> merge <%s>\n", r, b, TUri::Transform(r,b).GetUri().Data(), TUri::MergePaths(r,b).Data());
  TUri u("http://u:p@h:1/p");
  printf("%d <%s>\n", u.SetAuthority(""), u.GetUri().Data());
  printf("%d %d %d <%s>\n", u.HasUserInfo(), u.HasPort(), u.HasHost(), u.GetUri().Data());
  TUri v("http://u:p@h:1/p");
  printf("%d <%s>\n", v.SetHierPart("//x y/%4"), v.GetUri().Data());
  printf("%d <%s>\n", v.SetHierPart("//k/%4"), v.GetUri().Data());  printf("%d <%s>\n", v.SetUserInfo(""), v.GetUri().Data());
  printf("%d <%s>\n", v.SetAuthority(":8"), v.GetUri().Data());
  printf("%d <%s>\n", v.SetAuthority("a:b:9"), v.GetUri().Data());
  printf("%d <%s>\n", v.SetAuthority("w@"), v.GetUri().Data());
  printf("%d <%s>\n", v.SetAuthority("@w"), v.GetUri().Data());
}

void uri_reference() {
    SetErrorHandler([](int l,bool a,const char*w,const char*t){printf("[%d] %s: %s\n",l,w,t);});
  const char *texts[] = {"ftp://ftp.is.co.za/rfc/rfc1808.txt","http://user:pa%20ss@host.org:8080/some/pa%7Eth/./a/../file.avi?key1=value1&x=a/b?c#anchor3","mailto:John.Doe@example.com","tel:+1-816-555-1212","telnet://192.0.2.16:80/","urn:oasis:names:x","","g","//g","/g/h","?y","#s","../../g","HTTP://EXAMPLE.com/%7efoo/%aB","http:","http://","http:///x","1http://a","a b","http://a b/c","http://host:80a/","http://h/%zz","http://h/?q[","http://h/#f#g","g:h:i","./g:h","http://[::1]/x","file:/etc/x","http://a@b@c/","http://h:/p", "http://1.2.3.4", "http://1.2.3.400/", "x://u@/p"};
  for (auto t : texts) parts(t);
  const char *bits[] = {"", "a", "A1+-.", "1a", "a/b", "/a/b", "//a", "a:b", "a:b/c", "%41b", "%4", "1.2.3.4", "1.2.3", "256.1.1.1", "999.1.1.1","80", "8a", "a?b", "a#b", "a@b", "x y", "~_-.", "!$&'()*+,;=", "//a@b:1/c", "/", "//", ".", "a//b","[1]"};
  for (auto b : bits) printf("%-12s %d%d%d%d%d%d%d%d %d%d%d%d%d%d %d%d%d\n", b, TUri::IsScheme(b), TUri::IsHierPart(b), TUri::IsAuthority(b), TUri::IsUserInfo(b), TUri::IsHost(b), TUri::IsIpv4(b), TUri::IsRegName(b), TUri::IsPort(b),
     TUri::IsPath(b), TUri::IsPathAbsolute(b), TUri::IsPathAbempty(b), TUri::IsPathNoscheme(b), TUri::IsPathRootless(b), TUri::IsPathEmpty(b), TUri::IsQuery(b), TUri::IsFragment(b), TUri::IsRelativePart(b));
  for (auto b : bits) printf("unres %s %d\n", b, TUri::IsUnreserved(b));
  for (auto t : {"a b/c?d#e~[]@", "%41%7e%2f%5a"}) printf("pct <%s> <%s> <%s> <%s>\n", TUri::PctEncode(t).Data(), TUri::PctDecode(t).Data(), TUri::PctDecodeUnreserved(t).Data(), TUri::PctNormalise(t).Data());
  for (auto t : {"/a/b/c/./../../g", "mid/content=5/../6", "", "/..", "/.", "./a", "/a/../../b", "//a//..//b", "a/./", "...", "/a/b/.."}) printf("dots <%s> <%s>\n", t, TUri::RemoveDotSegments(t).Data());
  printf("merge <%s> <%s> <%s>\n", TUri::MergePaths("g","http://a/b/c").Data(), TUri::MergePaths("g","http://a").Data(), TUri::MergePaths("g","x/y").Data());
  TUri s; printf("null <%s>\n", s.GetUri().Data());
  for (auto b : bits) { TUri u("http://u@h:1/p?q#f"); int a[10]; a[0]=u.SetScheme(b); a[1]=u.SetHierPart(b); a[2]=u.SetAuthority(b); a[3]=u.SetUserInfo(b); a[4]=u.SetHost(b); a[5]=u.SetPort(b); a[6]=u.SetPath(b); a[7]=u.SetQuery(b); a[8]=u.SetFragment(b); a[9]=u.SetRelativePart(b);
     printf("set <%s> ",b); for (int i=0;i<10;i++) printf("%d",a[i]); printf(" <%s>\n",u.GetUri().Data()); }
  for (auto b : bits) { TUri u("http://u@h:1/p?q#f"); bool ok=u.SetUri(b); printf("seturi <%s> %d <%s>\n",b,ok,u.GetUri().Data()); }
  TUri a("http://h/p"), b(a), c; c = a; a.Reset(); printf("%d %d %d <%s> %d\n", a==b, b==c, a==TUri(), a.GetUri().Data(), b.IsSortable()); 
  for (auto o : {"", "d", "x"}) { TUri("http://u:p@h:1/p?q#f").Print(o); }
  rest();
}
