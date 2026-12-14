"""Who may ask a ``THttpServer`` for what, what it asks the browser for, and the files it serves.

What is expected of ``Restrict``, of the arguments of a command and of the fields that go with
them is what ROOT 6.40.04's own server answered the same requests with.
"""

from __future__ import annotations

import hashlib
import json
import os
import socket
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.web import access, httpserver
from xrdroot.pyroot.web.commands import asked_for, filled, written_arguments
from xrdroot.pyroot.web.httpserver import THttpServer

#: A server on a port the system picks, on the loopback.
ANYWHERE = "http:127.0.0.1:0"


def _named(name: str) -> Any:
    return ROOT.TNamed(name, f"title of {name}")


def _asked(server: THttpServer, path: str, user: str = "") -> Any:
    """What a request of ``user``'s is answered with: a status, and the JSON or the text."""
    reply = server.answer(path, user=user)
    try:
        return reply.status, json.loads(reply.body)
    except ValueError:
        return reply.status, reply.body.decode()


def _listed(server: THttpServer, user: str = "") -> list[str]:
    held = _asked(server, "/h.json", user)[1]
    return [child["_name"] for child in held.get("_childs", [])]


# -- what a command asks the browser for --------------------------------------------------


@pytest.mark.parametrize(("method", "count"), [
    ("/hpx/->Reset()", 0), ("/hpx/->Rebin(%arg1%);", 1),
    ('/hpx/->SetTitle("%arg1%-%arg2%");', 2), ('/hpx/->SetTitle("%arg5%");', 0),
])  # fmt: skip
def test_a_browser_is_told_how_many_arguments_to_ask_for(method, count):
    assert asked_for(method) == count
    with THttpServer(ANYWHERE) as server:
        server.RegisterCommand("/Do", method)
        told = _asked(server, "/h.json")[1]["_childs"][0]
    assert told.get("_numargs") == (str(count) if count else None)


@pytest.mark.parametrize(("typed", "put"), [
    ("2", "2"), ("-3e5", "-3e5"), (".5", ".5"), ("1.", "1."),
    ("abc", '"abc"'), ('"abc"', '"abc"'), ("'x'", '"x"'), ("true", '"true"'), ("0x10", '"0x10"'),
    ('a"b', r'"a\042b"'), ("a\\", r'"a\134"'), ("a\nb", r'"a\012b"'), ('"', r'"\042"'),
    ("1);gSystem->Exit(1", '"1);gSystem->Exit(1"'), ('a");b("c', r'"a\042);b(\042c"'),
])  # fmt: skip
def test_what_is_typed_is_a_number_or_text_and_never_a_statement(typed, put):
    assert filled("f(%arg1%);", {"arg1": typed}) == f"f({put});"


def test_what_is_typed_goes_inside_a_text_the_command_has_already():
    """And one answer that looks like the place of another is not filled in turn."""
    both = 'f("%arg1%-%arg2%", %arg2%, "%arg4%", %arg4%)'
    assert filled(both, {"arg1": '%arg2%"', "arg2": "7"}) == (
        r'f("%arg2%\042-7", 7, "%arg4%", %arg4%)'
    )


@pytest.mark.parametrize("sent", [{}, {"arg1": "2"}, {"arg1": "2", "arg2": ""}])
def test_a_command_not_given_all_it_asks_for_does_not_run(sent):
    assert filled("f(%arg1%, %arg2%)", sent) is None


def test_the_arguments_written_in_a_call_are_its_numbers_and_its_texts():
    assert written_arguments(' 2 , -1.5,"a, b)", kRed') == [2, -1.5, "a, b)", "kRed"]
    assert written_arguments(r'"a\042b\\c"') == ['a"b\\c']
    assert written_arguments("") == written_arguments("  ") == []


def test_a_browser_rebins_and_names_a_histogram_with_what_is_typed():
    hist = ROOT.TH1F("hpx", "px", 12, 0, 1)
    with THttpServer(ANYWHERE) as server:
        server.Register("/", hist)
        server.RegisterCommand("/Rebin", "/hpx/->Rebin(%arg1%);", "button;ed_execute.png")
        server.RegisterCommand("/Name", '/hpx/->SetTitle("%arg1% (cm)");')
        assert _asked(server, "/Rebin/cmd.json") == (200, False)
        assert hist.GetNbinsX() == 12
        assert _asked(server, "/Rebin/cmd.json?arg1=3") == (200, 0)
        assert _asked(server, "/Name/cmd.json?arg1=p%20%22x%22") == (200, 0)
    assert (hist.GetNbinsX(), hist.GetTitle()) == (4, 'p "x" (cm)')


# -- Restrict ----------------------------------------------------------------------------

#: Restrictions of an item, and what ROOT lets the user ``admin``, then ``guest`` and then
#: someone who was not asked for a name do with it: not see it (-1), read it (0, or 1 where a
#: restriction is why), or call any of its methods (2).
RESTRICTED = [
    (["hidden=all"], -1, -1, 0), (["visible=all"], 0, 0, 0),
    (["readonly=all"], 1, 1, 0), (["allow=all"], 2, 2, 0),
    (["hidden=guest"], 0, -1, 0), (["visible=admin"], 0, -1, 0),
    (["readonly=guest"], 2, 1, 0), (["allow=admin"], 2, 1, 0), (["allow=admin,guest"], 2, 2, 0),
    (["hidden=guest", "allow=admin"], 0, -1, 0), (["allow=admin", "hidden=guest"], 2, 1, 0),
    (["visible=admin&allow=admin"], 2, -1, 0), (["hidden=admin&visible=admin"], 0, 0, 0),
    (["nonsense"], 0, 0, 0), (["hidden"], 0, 0, 0),
]  # fmt: skip


def _may(server: THttpServer, user: str) -> int:
    """What the server lets a user do with ``/held/a``, as one of the numbers above."""
    if _asked(server, "/held/a/item.json", user)[0] == 404:
        assert _asked(server, "/held/a/exe.json?method=GetName", user)[0] == 404
        return -1
    status, _ = _asked(server, "/held/a/exe.json?method=GetName", user)
    server.SetReadOnly(False)
    writable, _ = _asked(server, "/held/a/exe.json?method=GetName", user)
    server.SetReadOnly(True)
    return {(200, 200): 2, (403, 200): 0, (403, 403): 1}[status, writable]


def _in_tree(server: THttpServer, user: str) -> list[str]:
    top = _asked(server, "/h.json", user)[1].get("_childs", [])
    return [item["_name"] for held in top for item in held.get("_childs", [])]


@pytest.mark.parametrize("path", ["/held", "/held/a"])
@pytest.mark.parametrize(("rules", "admin", "guest", "nobody"), RESTRICTED)
def test_a_restriction_says_who_sees_an_item_and_who_may_do_what(
    rules, admin, guest, nobody, path
):
    with THttpServer(ANYWHERE) as server:
        server.Register("/held", _named("a"))
        for rule in rules:
            server.Restrict(path, rule)
        users = ("admin", "guest", "")
        assert [_may(server, user) for user in users] == [admin, guest, nobody]
        assert [_in_tree(server, user) for user in users] == [
            [] if may < 0 else ["a"] for may in (admin, guest, nobody)
        ]


def test_a_method_anyone_may_call_is_the_only_one_and_only_there():
    with THttpServer(ANYWHERE) as server:
        for name in ("a", "b"):
            server.Register("/", _named(name))
        server.Restrict("/a", "allow_method=Select,GetTitle")
        assert server.GetSniffer().HasRestriction("/a/below")
        assert not server.GetSniffer().HasRestriction("/b")
        assert _asked(server, "/a/exe.json?method=GetTitle") == (200, "title of a")
        assert _asked(server, "/a/exe.json?method=GetName")[0] == 403
        assert _asked(server, "/b/exe.json?method=GetTitle")[0] == 403
        server.SetReadOnly(False)
        assert _asked(server, "/b/exe.json?method=GetTitle") == (200, "title of b")


def test_a_command_runs_only_for_those_who_may_see_it_and_use_it():
    """ROOT runs a hidden one for whoever knows its address; its own tutorial says that
    only admin can execute it."""
    held = _named("a")
    with THttpServer(ANYWHERE) as server:
        server.Register("/", held)
        for name, rule in (("Any", ""), ("Adm", "allow=admin"), ("Hid", "visible=admin")):
            server.RegisterCommand(f"/{name}", f'/a/->SetTitle("{name}")')
            server.Restrict(f"/{name}", rule)
        assert _listed(server, "guest") == ["a", "Any", "Adm"]
        assert _listed(server, "admin") == ["a", "Any", "Adm", "Hid"]
        assert _asked(server, "/h.json", "guest")[1]["_username"] == "guest"
        ran = {(user, name): _asked(server, f"/{name}/cmd.json", user)[1] is not False
               for user in ("admin", "guest", "") for name in ("Any", "Adm", "Hid")}  # fmt: skip
        assert [who for who, did in ran.items() if not did] == [("guest", "Adm"), ("guest", "Hid")]
        server.GetSniffer().user = "guest"
        assert server.GetSniffer().CheckRestriction("/Adm") == 1
    assert held.GetTitle() == "Hid"


# -- the login ---------------------------------------------------------------------------


def _accounts(directory: Path) -> str:
    """An ``htdigest`` file of two accounts of the domain ``root``, and one of another."""
    known = (("admin", "root"), ("guest", "root"), ("other", "else"))
    lines = [f"{name}:{realm}:" + hashlib.md5(f"{name}:{realm}:{name}pw".encode()).hexdigest()
             for name, realm in known]  # fmt: skip
    (directory / "auth.txt").write_text("\n".join([*lines, "", "broken"]))
    return str(directory / "auth.txt")


def _opened(server: THttpServer, path: str, *account: str) -> tuple[int, Any, bytes]:
    """A request over the socket, with Python's own client answering the challenge."""
    root = f"http://127.0.0.1:{server.GetPort()}"
    known = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    if account:
        known.add_password(None, root, *account)
    client = urllib.request.build_opener(urllib.request.HTTPDigestAuthHandler(known))
    try:
        with client.open(root + path, timeout=10) as answer:
            return answer.status, answer.headers, answer.read()
    except urllib.error.HTTPError as refused:
        with refused:
            return refused.code, refused.headers, refused.read()


def test_a_server_with_a_login_answers_only_those_who_give_their_password(tmp_path):
    with THttpServer(f"{ANYWHERE}?auth_file={_accounts(tmp_path)}&auth_domain=root") as server:
        server.Register("/", _named("a"))
        server.Restrict("/a", "allow=admin")
        status, headers, body = _opened(server, "/h.json")
        assert status == 401
        assert headers["WWW-Authenticate"].startswith('Digest qop="auth", realm="root", nonce="')
        assert b"_childs" not in body
        assert _opened(server, "/h.json", "other", "otherpw")[0] == 401
        status, _, body = _opened(server, "/h.json?compact=3", "guest", "guestpw")
        assert (status, json.loads(body)["_username"]) == (200, "guest")
        assert _opened(server, "/a/exe.json?method=GetName", "guest", "guestpw")[0] == 403
        assert _opened(server, "/a/exe.json?method=GetName", "admin", "adminpw")[2] == b'"a"'


def test_a_web_socket_of_a_server_with_a_login_needs_it_too(tmp_path):
    with THttpServer(f"{ANYWHERE}?auth_file={_accounts(tmp_path)}&auth_domain=root") as server:
        server.Register("/", ROOT.THttpWSHandler("ws", "a handler"))
        with socket.create_connection(("127.0.0.1", server.GetPort()), timeout=10) as raw:
            raw.sendall(b"GET /ws/root.websocket HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\n\r\n")
            assert raw.recv(4096).split(b"\r\n")[0].split()[1] == b"401"


def _answer(digest: access.Digest, **changed: str) -> str:
    """A right answer to a challenge of the server's for ``GET /h.json``, as ``admin``, but for
    the fields that are changed after it was worked out."""
    given = access._fields(digest.challenge(None))
    said = {"username": "admin", "realm": "root", "nonce": given["nonce"], "uri": "/h.json",
            "qop": "auth", "nc": "00000001", "cnonce": "ab"}  # fmt: skip
    asked = hashlib.md5(b"GET:/h.json").hexdigest()
    words = [digest.accounts["admin"], said["nonce"], said["nc"], said["cnonce"], "auth", asked]
    said["response"] = hashlib.md5(":".join(words).encode()).hexdigest()
    return "Digest " + ", ".join(f'{name}="{value}"' for name, value in (said | changed).items())


def test_an_answer_counts_for_its_request_and_its_account_alone(tmp_path):
    digest = access.Digest(_accounts(tmp_path), "root")
    assert digest.user("GET", "/h.json", _answer(digest)) == "admin"
    assert digest.user("HEAD", "/h.json", _answer(digest)) is None
    assert digest.user("GET", "/a/item.json", _answer(digest)) is None
    for wrong in ({"username": "guest"}, {"username": "nobody"}, {"nonce": "1-2"}, {"qop": ""},
                  {"nonce": ""}, {"cnonce": ""}, {"response": ""}, {"uri": "/"}):  # fmt: skip
        assert digest.user("GET", "/h.json", _answer(digest, **wrong)) is None
    for header in (None, "", "Basic YWRtaW46YWRtaW5wdw==", "Digest", "Digest ,,"):
        assert digest.user("GET", "/h.json", header) is None
    another = access.Digest(_accounts(tmp_path), "root")
    assert another.user("GET", "/h.json", _answer(digest)) is None


def test_a_challenge_runs_out_and_the_browser_is_told_so(tmp_path, monkeypatch):
    digest = access.Digest(_accounts(tmp_path), "root")
    monkeypatch.setattr(access.time, "time", lambda: 1000.0)
    answer = _answer(digest)
    assert "stale" not in digest.challenge(answer)
    monkeypatch.setattr(access.time, "time", lambda: 1000.0 + access.LIFETIME)
    assert digest.user("GET", "/h.json", answer) is None
    assert digest.challenge(answer).endswith(", stale=true")
    assert "stale" not in digest.challenge('Digest nonce="1-2"')


@pytest.mark.parametrize("options", ["auth_file=auth.txt", "auth_domain=root"])
def test_half_a_login_is_refused_rather_than_left_out(options):
    with pytest.raises(UnsupportedFeatureError, match="both auth_file= and auth_domain="):
        THttpServer(f"{ANYWHERE}?{options}")


def test_a_login_whose_accounts_cannot_be_read_does_not_start(tmp_path):
    with pytest.raises(UnsupportedFeatureError, match="does not start without one"):
        THttpServer(f"{ANYWHERE}?auth_file={tmp_path / 'none.txt'}&auth_domain=root")


def test_a_server_without_a_login_has_nothing_to_ask():
    with THttpServer(ANYWHERE) as server:
        assert (server.admitted("GET", "/", None), server.challenge(None)) == ("", "")
    assert httpserver._Gone().admitted("GET", "/", None) == ""


# -- the files it serves -----------------------------------------------------------------


def test_the_files_of_a_place_the_program_names_are_served_and_no_others(tmp_path):
    served = tmp_path / "www"
    (served / "deep").mkdir(parents=True)
    (served / "a.mjs").write_text("export {};")
    (served / "deep" / "b").write_bytes(b"\0\1")
    (served / ".hidden").write_text("no")
    (tmp_path / "secret.txt").write_text("no")
    os.symlink(tmp_path / "secret.txt", served / "link.txt")
    with THttpServer(ANYWHERE) as server:
        server.AddLocation("mydir/", str(served))
        reply = server.answer("/mydir/a.mjs")
        assert (reply.status, reply.body) == (200, b"export {};")
        assert "javascript" in reply.content_type
        assert server.answer("/mydir/deep/b").content_type == "application/octet-stream"
        for other in (".hidden", "link.txt", "../secret.txt", "%2e%2e/secret.txt", "", "none"):
            assert server.answer(f"/mydir/{other}").status == 404
        assert server.answer("/mydirs/a.mjs").status == 404
        server.AddLocation("/", str(served))
        assert server.answer("/deep/b").status == 200


def test_the_scripts_to_load_are_named_with_the_tree_and_served_from_the_directory(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    for name in ("log.mjs", "other.txt"):
        (tmp_path / name).write_text(name)
    with THttpServer(ANYWHERE) as server:
        assert "_autoload" not in _asked(server, "/h.json")[1]
        server.GetSniffer().SetAutoLoad("/currentdir/log.mjs;/other.txt;/currentdir/none.mjs")
        assert server.GetSniffer().GetAutoLoad().startswith("/currentdir/log.mjs;")
        assert _asked(server, "/h.json")[1]["_autoload"] == server.GetSniffer().GetAutoLoad()
        assert _asked(server, "/currentdir/log.mjs") == (200, "log.mjs")
        for other in ("currentdir/other.txt", "other.txt", "currentdir/none.mjs"):
            assert server.answer(f"/{other}").status == 404


def test_a_program_is_told_who_asks_for_what_it_answers_itself():
    class Mine(THttpServer):
        def MissedRequest(self, arg: Any) -> None:
            arg.SetTextContent(f"for {arg.GetUserName()}")

    class Page(ROOT.THttpWSHandler):
        def GetDefaultPageContent(self) -> str:
            return "a page"

    with Mine(ANYWHERE) as server:
        assert _asked(server, "/what", "guest") == (200, "for guest")
        server.Register("/", Page("page", "a page"))
        server.Restrict("/page", "hidden=guest")
        assert _asked(server, "/page/", "admin") == (200, "a page")
        assert _asked(server, "/page/", "guest") == (200, "for guest")
