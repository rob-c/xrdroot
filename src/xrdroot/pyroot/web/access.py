"""Who may ask a ``THttpServer`` for what: its login, and what ``Restrict`` keeps from whom.

``auth_file=auth.txt&auth_domain=root`` in the server's URL has every request give a name and
a password, by HTTP's *digest* scheme (RFC 7616): the file has a line ``name:domain:hash`` for
each account, as Apache's ``htdigest`` writes them, and neither the file nor a request holds a
password. ``Restrict`` then says, for an item or everything in a folder, whom it is hidden
from, who may call its methods and which methods anyone may.

The names in a restriction mean something only once a name has been given, so they restrict
nothing on a server with no login, as in ROOT. Two things are kept tighter than ROOT keeps
them: a command hidden from someone is not run for them either, which ROOT does for whoever
knows its address, and a method allowed on one object is not thereby allowed on the next.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from collections.abc import Iterator

from ...errors import UnsupportedFeatureError

__all__ = ["Digest", "Restrictions", "login"]

#: How many seconds a challenge may be answered for. A browser whose challenge has run out is
#: told so and answers the next one by itself, with no one asked for the password again.
LIFETIME = 3600

#: One field of an ``Authorization`` header, its value quoted or bare.
_FIELD = re.compile(r'(\w+)\s*=\s*(?:"((?:\\.|[^"\\])*)"|([^\s,"]+))')


def _md5(text: str) -> str:
    """The hash the digest scheme and ``htdigest``'s files are made of."""
    return hashlib.md5(text.encode(), usedforsecurity=False).hexdigest()


class Digest:
    """The accounts of one domain, and the challenges this server has given out."""

    def __init__(self, filename: str, realm: str) -> None:
        self.realm = realm
        self.accounts = dict(_accounts(filename, realm))
        self._secret = secrets.token_bytes(32)

    def _nonce(self, stamp: str) -> str:
        """A challenge that says when it was given, signed so that only this server's pass."""
        return f"{stamp}-{hmac.new(self._secret, stamp.encode(), 'sha256').hexdigest()}"

    def challenge(self, header: str | None) -> str:
        """What a request without a good answer is told to answer: ``WWW-Authenticate``."""
        given = _fields(header).get("nonce", "")
        stale = ", stale=true" if self._issued(given) and not self._fresh(given) else ""
        return f'Digest qop="auth", realm="{self.realm}", nonce="{self._nonce(_now())}"{stale}'

    def _issued(self, nonce: str) -> bool:
        return hmac.compare_digest(nonce.encode(), self._nonce(nonce.partition("-")[0]).encode())

    def _fresh(self, nonce: str) -> bool:
        return self._issued(nonce) and int(_now()) - int(nonce.partition("-")[0]) < LIFETIME

    def user(self, method: str, address: str, header: str | None) -> str | None:
        """Whose request this is, or ``None`` where it does not show that it is anyone's."""
        said = _fields(header)
        account = self.accounts.get(said.get("username", ""))
        if account is None or said.get("uri") != address or not self._fresh(said.get("nonce", "")):
            return None
        asked = _md5(f"{method}:{address}")
        between = [said.get(name, "") for name in ("nonce", "nc", "cnonce", "qop")]
        if between[3] != "auth" or not all(between):
            return None
        right = _md5(":".join([account, *between, asked]))
        answered = hmac.compare_digest(right.encode(), said.get("response", "").encode())
        return said["username"] if answered else None


def _now() -> str:
    return str(int(time.time()))


def _fields(header: str | None) -> dict[str, str]:
    """The fields of a digest ``Authorization``; none for another scheme, or for no header."""
    scheme, _, rest = (header or "").partition(" ")
    if scheme.lower() != "digest":
        return {}
    return {name.lower(): re.sub(r"\\(.)", r"\1", quoted) or bare
            for name, quoted, bare in _FIELD.findall(rest)}  # fmt: skip


def _accounts(filename: str, realm: str) -> Iterator[tuple[str, str]]:
    """Each name of the domain in an ``htdigest`` file, with its hash."""
    try:
        with open(filename, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except (OSError, ValueError) as wrong:
        raise UnsupportedFeatureError(
            f"THttpServer cannot read the accounts of auth_file={filename}: {wrong}. It names a "
            "file of lines name:domain:hash, as htdigest writes them, and a server that was "
            "asked for a login does not start without one"
        ) from None
    for line in lines:
        name, _, rest = line.strip().partition(":")
        domain, _, hashed = rest.partition(":")
        if domain == realm and hashed:
            yield name, hashed.lower()


def login(options: dict[str, str]) -> Digest | None:
    """The login an engine's URL asks for, if it does."""
    filename, realm = options.get("auth_file"), options.get("auth_domain")
    if filename and realm:
        return Digest(filename, realm)
    if filename is None and realm is None:
        return None
    raise UnsupportedFeatureError(
        "THttpServer needs both auth_file= and auth_domain= for a login: the file holds "
        "accounts of several domains, and ROOT's server, given one without the other, starts "
        "with no login at all. Write 'http:8080?auth_file=auth.txt&auth_domain=root', with the "
        "domain the file's lines name"
    )


def _says(options: dict[str, str], word: str, user: str) -> int:
    """Whether a restriction names a user after ``word``: 1 if it does, -1 if it names others
    and 0 where it says nothing of it, or nobody has said who they are."""
    named = options.get(word)
    if not named or not user:
        return 0
    return 1 if named == "all" or user in named.split(",") else -1


class Restrictions:
    """What ``Restrict`` was told, of which the first that covers an item decides."""

    def __init__(self) -> None:
        self._rules: list[tuple[list[str], dict[str, str]]] = []

    def add(self, parts: list[str], options: dict[str, str]) -> None:
        self._rules.append((parts, options))

    def _of(self, parts: list[str]) -> dict[str, str]:
        covering = (options for path, options in self._rules if parts[: len(path)] == path)
        return next(covering, {})

    def covers(self, parts: list[str]) -> bool:
        return bool(self._of(parts))

    def hidden(self, parts: list[str], user: str) -> bool:
        options = self._of(parts)
        return _says(options, "hidden", user) > _says(options, "visible", user)

    def access(self, parts: list[str], user: str) -> int:
        """ROOT's number for what may be done with an item: 1 read it only, 2 anything, and 0
        for what the server does with its items anyway."""
        options = self._of(parts)
        more = _says(options, "allow", user) - _says(options, "readonly", user)
        return 0 if more == 0 else 2 if more > 0 else 1

    def allows(self, parts: list[str], method: str) -> bool:
        """May anyone call this method of the item, whatever else they may not?"""
        return method in self._of(parts).get("allow_method", "").split(",")
