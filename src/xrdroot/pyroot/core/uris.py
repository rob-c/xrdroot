"""``TUri``: a URI by the grammar of RFC 3986 - taken apart, checked, put together, resolved.

Each component is kept as it was given, with whether it was given at all: ``http://h/?`` has a
query, an empty one, where ``http://h/`` has none. A component its production in the RFC does
not match is refused with ROOT's message and leaves the URI as it was; a whole URI with one such
component leaves it empty. Where ROOT departs from the RFC - the dot that begins a relative path
is taken off without its slash - the answer is ROOT's, except for a path that is only dots,
over which ROOT's ``RemoveDotSegments`` never ends and the RFC's answer is given.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

from .objects import TObject
from .strings import TString

__all__ = ["TUri"]

UNRESERVED = r"[A-Za-z0-9\-._~]"
#: A character of a path segment, and of a user's name or a host, which have no ``@`` or ``:``.
NAME = rf"(?:{UNRESERVED}|%[0-9A-Fa-f]{{2}}|[!$&'()*+,;=])"
PCHAR = rf"(?:{NAME}|[:@])"

#: The productions of RFC 3986 a component is checked against, by ROOT's names for them.
GRAMMAR = {
    "Unreserved": rf"{UNRESERVED}*",
    "Scheme": r"[A-Za-z][A-Za-z0-9+\-.]*",
    "UserInfo": rf"(?:{NAME}|:)*",
    "Ipv4": r"\d{1,3}(?:\.\d{1,3}){3}",
    "RegName": rf"{NAME}*",
    "Port": r"\d*",
    "PathAbsolute": rf"/(?:{PCHAR}+(?:/{PCHAR}*)*)?",
    "PathAbempty": rf"(?:/{PCHAR}*)*",
    "PathNoscheme": rf"(?:{NAME}|@)+(?:/{PCHAR}*)*",
    "PathRootless": rf"{PCHAR}+(?:/{PCHAR}*)*",
    "PathEmpty": "",
    "Query": rf"(?:{PCHAR}|[/?])*",
    "Fragment": rf"(?:{PCHAR}|[/?])*",
}
COMPILED = {name: re.compile(production) for name, production in GRAMMAR.items()}

#: The RFC's own expression (appendix B) for a URI's five components.
PARTS = re.compile(r"(?:([^:/?#]+):)?(?://([^/?#]*))?([^?#]*)(?:\?([^#]*))?(?:#(.*))?", re.DOTALL)
#: How ``Print("d")`` marks a component that is there, one that is not, and a part it only names.
MARKS = {True: "(t)", False: "(f)", None: "   "}
ESCAPE = re.compile(r"%([0-9A-Fa-f]{2})")


def _text(value: Any) -> str:
    """The characters of a string, or of the one character a ``char`` is."""
    return chr(value) if isinstance(value, int) else str(value)


def _matches(production: str, text: str) -> bool:
    return COMPILED[production].fullmatch(text) is not None


def _decoded(text: str, every: bool) -> str:
    """Escapes as the characters they are: all, or those that needed none, the rest in capitals."""

    def one(found: re.Match[str]) -> str:
        char = chr(int(found[1], 16))
        return char if every or _matches("Unreserved", char) else found[0].upper()

    return ESCAPE.sub(one, text)


def _without_dots(path: str) -> str:
    """``path`` with its ``.`` and ``..`` segments resolved."""
    left, done = path, ""
    if left in (".", ".."):
        return ""
    if left.startswith(("./", "../")):
        left = left.lstrip(".")
    while left:
        if left.startswith("/./") or left == "/.":
            left = "/" + left[3:]
        elif left.startswith("/../") or left == "/..":
            left, done = "/" + left[4:], done.rpartition("/")[0]
        else:
            end = left.find("/", 1)
            end = len(left) if end < 0 else end
            left, done = left[end:], done + left[:end]
    return done


class TUri(TObject):
    """``TUri(uri)``: the URI a text is, or an empty one if it is none."""

    CLASS_TITLE = "Represents an URI"

    def __init__(self, uri: Any = None) -> None:
        super().__init__()
        #: The components that were given, each with its text.
        self._parts: dict[str, str] = {}
        if isinstance(uri, TUri):
            self._parts = dict(uri._parts)
        elif uri is not None:
            self.SetUri(uri)

    def Reset(self) -> None:
        """``Reset``: no component at all."""
        self._parts.clear()

    # - whole

    def SetUri(self, uri: Any) -> bool:
        """``SetUri``: every component of a text; none if one of them is not allowed."""
        self.Reset()
        found = PARTS.fullmatch(_text(uri))
        assert found is not None  # the expression matches any text
        setters = (
            self.SetScheme, self.SetAuthority, self.SetPath, self.SetQuery, self.SetFragment,
        )  # fmt: skip
        given = zip(setters, found.groups(), strict=True)
        # the first that is refused ends it, as the message about it is the only one
        taken = all(setter(text) for setter, text in given if text is not None)
        if not taken:
            self.Reset()
        return taken

    def GetUri(self) -> TString:
        """``GetUri``: the components put together again."""
        scheme = f"{self._parts['scheme']}:" if self.HasScheme() else ""
        query = f"?{self._parts['query']}" if self.HasQuery() else ""
        fragment = f"#{self._parts['fragment']}" if self.HasFragment() else ""
        return TString(f"{scheme}{self._hierarchy()}{query}{fragment}")

    def _hierarchy(self) -> str:
        """The authority and the path, or the path alone if it cannot follow an authority."""
        path = self._part("path")
        if self.HasAuthority() and _matches("PathAbempty", path):
            return f"//{self._authority()}{path}"
        return path

    def _authority(self) -> str:
        user, port = self._part("userinfo"), self._part("port")
        return (f"{user}@" if user else "") + self._part("host") + (f":{port}" if port else "")

    def _part(self, name: str) -> str:
        return self._parts.get(name, "")

    # - components

    def GetScheme(self) -> TString:
        return TString(self._part("scheme"))

    def GetHierPart(self) -> TString:
        return TString(self._hierarchy())

    GetRelativePart = GetHierPart

    def GetAuthority(self) -> TString:
        return TString(self._authority() if self.HasAuthority() else "")

    def GetUserInfo(self) -> TString:
        return TString(self._part("userinfo"))

    def GetHost(self) -> TString:
        return TString(self._part("host"))

    def GetPort(self) -> TString:
        return TString(self._part("port"))

    def GetPath(self) -> TString:
        return TString(self._part("path"))

    def GetQuery(self) -> TString:
        return TString(self._part("query"))

    def GetFragment(self) -> TString:
        return TString(self._part("fragment"))

    def HasScheme(self) -> bool:
        return "scheme" in self._parts

    def HasHierPart(self) -> bool:
        return self.IsHierPart(self._hierarchy())

    def HasRelativePart(self) -> bool:
        return self.IsRelativePart(self._hierarchy())

    def HasAuthority(self) -> bool:
        return "host" in self._parts

    HasHost = HasAuthority

    def HasUserInfo(self) -> bool:
        return "userinfo" in self._parts

    def HasPort(self) -> bool:
        return "port" in self._parts

    def HasPath(self) -> bool:
        return "path" in self._parts

    def HasQuery(self) -> bool:
        return "query" in self._parts

    def HasFragment(self) -> bool:
        return "fragment" in self._parts

    def _refuse(self, method: str, production: str, text: str) -> bool:
        self.Error(method, '<%s> component "%s" of URI is not compliant with RFC 3986.',
                   production, text)  # fmt: skip
        return False

    def _set(self, method: str, name: str, value: Any, allowed: bool) -> bool:
        """Keep one component, or say that it is not allowed."""
        text = _text(value)
        if not allowed:
            return self._refuse(method, name, text)
        self._parts[name] = text
        return True

    def SetScheme(self, scheme: Any) -> bool:
        return self._set("SetScheme", "scheme", scheme, self.IsScheme(scheme))

    def SetUserInfo(self, userinfo: Any) -> bool:
        return self._set("SetUserInfo", "userinfo", userinfo, self.IsUserInfo(userinfo))

    def SetHost(self, host: Any) -> bool:
        return self._set("SetHost", "host", host, self.IsHost(host))

    def SetPort(self, port: Any) -> bool:
        return self._set("SetPort", "port", port, self.IsPort(port))

    def SetPath(self, path: Any) -> bool:
        return self._set("SetPath", "path", path, self.IsPath(path))

    def SetQuery(self, query: Any) -> bool:
        return self._set("SetQuery", "query", query, self.IsQuery(query))

    def SetFragment(self, fragment: Any) -> bool:
        return self._set("SetFragment", "fragment", fragment, self.IsFragment(fragment))

    def SetAuthority(self, authority: Any) -> bool:
        """``SetAuthority``: the user, host and port in one; what it does not name is kept."""
        text = _text(authority)
        if not text:
            for name in ("userinfo", "host", "port"):
                self._parts.pop(name, None)
            return True
        user, host, port = _authority_parts(text)
        taken = [user is None or self.SetUserInfo(user), self.SetHost(host),
                 port is None or self.SetPort(port)]  # fmt: skip
        return all(taken)

    def SetHierPart(self, hier: Any) -> bool:
        """``SetHierPart``: the authority and the path, or a path that needs no authority."""
        text = _text(hier)
        if not _hierarchical(text, ("PathAbsolute", "PathRootless", "PathEmpty")):
            return self._refuse("SetHierPart", "hier-part", text)
        return self._take(text)

    def SetRelativePart(self, relative: Any) -> bool:
        """``SetRelativePart``: the same of a URI without a scheme, whose path may not seem one."""
        text = _text(relative)
        if not _hierarchical(text, ("PathAbsolute", "PathNoscheme", "PathEmpty")):
            return self._refuse("SetRelativePath", "relative-part", text)
        return self._take(text)

    def _take(self, text: str) -> bool:
        """Keep the authority and the path of a text that was found to have them."""
        if text.startswith("//"):
            end = text.find("/", 2)
            end = len(text) if end < 0 else end
            self.SetAuthority(text[2:end])
            text = text[end:]
        self._parts["path"] = text
        return True

    # - what it is

    def IsAbsolute(self) -> bool:
        """``IsAbsolute``: a URI without a fragment."""
        return self.IsUri() and not self.HasFragment()

    def IsRelative(self) -> bool:
        return not self.HasScheme() and self.HasRelativePart()

    def IsUri(self) -> bool:
        return self.HasScheme() and self.HasHierPart()

    def IsReference(self) -> bool:
        return self.IsUri() or self.IsRelative()

    def IsSortable(self) -> bool:
        return True

    def Normalise(self) -> None:
        """``Normalise``: one spelling for all that mean the same."""
        for name in ("userinfo", "host", "path", "query", "fragment"):
            if name in self._parts:
                self._parts[name] = _decoded(self._parts[name], every=False)
        for name in ("scheme", "host"):
            if name in self._parts:
                self._parts[name] = self._parts[name].lower()
        if self.HasPath():
            self._parts["path"] = _without_dots(self._parts["path"])

    def __eq__(self, other: object) -> bool:
        """Two are equal if they are when normalised; a text is the URI it is."""
        if not isinstance(other, (TUri, TString, str)):
            return NotImplemented
        spelled = []
        for each in (self, other):
            normal = TUri(each)
            normal.Normalise()
            spelled.append(str(normal.GetUri()))
        return spelled[0] == spelled[1]

    __hash__ = None  # type: ignore[assignment]

    def Print(self, option: Any = "") -> None:
        """``Print``: the URI; with ``"d"`` every component and what it is."""
        if str(option or "") != "d":
            print(self.GetUri())
            return
        print(f"URI: <{self.GetUri()}>")
        for given, branch, value in self._tree():
            print(f"{MARKS[given]} {branch}<{value}>")
        path = self._part("path")
        kinds = ("Abempty", "Absolute", "Rootless", "Empty")
        print("path flags:", *(k.lower() for k in kinds if _matches(f"Path{k}", path)), "")
        self._print_flags()

    def _print_flags(self) -> None:
        """The line of ``Print("d")`` that says what kind of reference this is."""
        flags = (("absolute-URI", self.IsAbsolute()), ("relative-ref", self.IsRelative()),
                 ("URI", self.IsUri()), ("URI-reference", self.IsReference()))  # fmt: skip
        print("URI flags:", *(name for name, holds in flags if holds), "")

    def _tree(self) -> list[tuple[bool | None, str, Any]]:
        """Each line of ``Print("d")``: whether the component is there, its branch, its text."""
        return [
            (self.HasScheme(), "|--scheme---------", self.GetScheme()),
            (None, "|--hier-----------", self.GetHierPart()),
            (self.HasAuthority(), "    |--authority------", self.GetAuthority()),
            (self.HasUserInfo(), "        |--userinfo---", self.GetUserInfo()),
            (self.HasHost(), "        |--host-------", self.GetHost()),
            (self.HasPort(), "        |--port-------", self.GetPort()),
            (self.HasPath(), "    |--path-------", self.GetPath()),
            (self.HasQuery(), "|--query------", self.GetQuery()),
            (self.HasFragment(), "|--fragment---", self.GetFragment()),
        ]

    # - the grammar

    @staticmethod
    def IsUnreserved(string: Any) -> bool:
        return _matches("Unreserved", _text(string))

    @staticmethod
    def IsScheme(string: Any) -> bool:
        return _matches("Scheme", _text(string))

    @staticmethod
    def IsHierPart(string: Any) -> bool:
        return TUri().SetHierPart(string)

    @staticmethod
    def IsRelativePart(string: Any) -> bool:
        return TUri().SetRelativePart(string)

    @staticmethod
    def IsAuthority(string: Any) -> bool:
        return _is_authority(_text(string))

    @staticmethod
    def IsUserInfo(string: Any) -> bool:
        return _matches("UserInfo", _text(string))

    @staticmethod
    def IsHost(string: Any) -> bool:
        return _matches("RegName", _text(string))  # whose characters an address has too

    @staticmethod
    def IsIpv4(string: Any) -> bool:
        return _matches("Ipv4", _text(string))

    @staticmethod
    def IsRegName(string: Any) -> bool:
        return _matches("RegName", _text(string))

    @staticmethod
    def IsPort(string: Any) -> bool:
        return _matches("Port", _text(string))

    @staticmethod
    def IsPath(string: Any) -> bool:
        text = _text(string)
        return _matches("PathAbempty", text) or _matches("PathRootless", text)

    @staticmethod
    def IsPathAbsolute(string: Any) -> bool:
        return _matches("PathAbsolute", _text(string))

    @staticmethod
    def IsPathAbempty(string: Any) -> bool:
        return _matches("PathAbempty", _text(string))

    @staticmethod
    def IsPathNoscheme(string: Any) -> bool:
        return _matches("PathNoscheme", _text(string))

    @staticmethod
    def IsPathRootless(string: Any) -> bool:
        return _matches("PathRootless", _text(string))

    @staticmethod
    def IsPathEmpty(string: Any) -> bool:
        return not _text(string)

    @staticmethod
    def IsQuery(string: Any) -> bool:
        return _matches("Query", _text(string))

    @staticmethod
    def IsFragment(string: Any) -> bool:
        return _matches("Fragment", _text(string))

    # - escapes, dots and resolution

    @staticmethod
    def PctEncode(source: Any) -> TString:
        """``PctEncode``: every character that is not unreserved, as its escape."""
        return TString(quote(_text(source), safe="~"))

    @staticmethod
    def PctDecode(source: Any) -> TString:
        return TString(_decoded(_text(source), every=True))

    @staticmethod
    def PctDecodeUnreserved(source: Any) -> TString:
        return TString(_decoded(_text(source), every=False))

    @staticmethod
    def PctNormalise(source: Any) -> TString:
        return TString(ESCAPE.sub(lambda found: found[0].upper(), _text(source)))

    @staticmethod
    def RemoveDotSegments(path: Any) -> TString:
        return TString(_without_dots(_text(path)))

    @staticmethod
    def MergePaths(reference: Any, base: Any) -> TString:
        """``MergePaths``: the reference's path in the place of the last segment of the base's."""
        reference, base = TUri(reference), TUri(base)
        path = reference._part("path")
        if base.HasAuthority() and not base._part("path"):
            return TString(f"/{path}")
        return TString("".join(base._part("path").rpartition("/")[:2]) + path)

    @staticmethod
    def Transform(reference: Any, base: Any) -> TUri:
        """``Transform``: what a reference means beside the URI ``base`` (RFC 3986, 5.2.2)."""
        reference, base = TUri(reference), TUri(base)
        target = TUri(reference)
        if reference.HasScheme():
            target._parts["path"] = _without_dots(reference._part("path"))
            return target
        target._inherit(base, "scheme")
        if not reference.HasAuthority():
            target._inherit(base, "userinfo", "host", "port")
            if not reference._part("path"):
                target._inherit(base, *(() if reference.HasQuery() else ("query",)), "path")
                return target
            if not reference._part("path").startswith("/"):
                target._parts["path"] = str(TUri.MergePaths(reference, base))
        target._parts["path"] = _without_dots(target._part("path"))
        return target

    def _inherit(self, base: TUri, *names: str) -> None:
        """Take what ``base`` has of these components."""
        self._parts.update({name: base._parts[name] for name in names if name in base._parts})


def _authority_parts(text: str) -> tuple[str | None, str, str | None]:
    """The user, the host and the port of an authority, the first and the last if it has them."""
    user, at, place = text.rpartition("@")
    host, colon, port = place.partition(":")
    return user if at else None, host, port.lstrip(":") if colon else None


def _is_authority(text: str) -> bool:
    user, host, port = _authority_parts(text)
    return (_matches("UserInfo", user or "") and _matches("RegName", host)
            and _matches("Port", port or ""))  # fmt: skip


def _hierarchical(text: str, paths: tuple[str, ...]) -> bool:
    """Whether a text is ``//authority/path``, or one of the ``paths`` without an authority."""
    if text.startswith("//"):
        authority, slash, path = text[2:].partition("/")
        return _is_authority(authority) and _matches("PathAbempty", slash + path)
    return any(_matches(each, text) for each in paths)
