import asyncio
import json
import sys
import time
from email.utils import formatdate

import httpx
import pytest
from fastapi.testclient import TestClient

from scripts import lancer, partager
from src.partage import create_app


@pytest.fixture
def gateway(tmp_path):
    """Fabrique une passerelle devant une fausse API ; renvoie aussi les appels relayés."""
    (tmp_path / "index.html").write_text("interface", "utf-8")
    calls = []

    def make(status=200, delay=0.0, heartbeat_s=5.0):
        async def api(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            await asyncio.sleep(delay)
            return httpx.Response(status, json={"answer": "oui"})

        return TestClient(create_app(tmp_path, httpx.MockTransport(api), heartbeat_s)), calls

    return make


def test_serves_interface_and_relays_questions(gateway):
    client, calls = gateway()
    with client:
        assert client.get("/").text == "interface"
        assert client.post("/api/chat", json={"question": "q"}).json() == {"answer": "oui"}
        assert client.get("/api/documents/0123456789ab").status_code == 200
    assert json.loads(calls[0].content) == {"question": "q"}


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/api/admin/sync"),
        ("POST", "/api/chat/../admin/sync"),
        ("POST", "/api/chat%2F..%2Fadmin%2Fsync"),
        ("POST", "/api//admin/sync"),
        ("GET", "/api/docs"),
        ("GET", "/api/openapi.json"),
        ("GET", "/api/documents/..%2F..%2F.env"),
        ("GET", "/docs"),
        ("GET", "/openapi.json"),
        ("GET", "/..%2F.env"),
    ],
)
def test_everything_else_stays_private(gateway, method, path):
    client, calls = gateway()
    with client:
        response = client.request(method, path, headers={"X-Admin-Token": "x"})
    assert response.status_code in (404, 405)
    assert calls == []


def test_admin_token_is_not_forwarded(gateway):
    client, calls = gateway()
    with client:
        client.post("/api/chat", json={}, headers={"X-Admin-Token": "x"})
    assert "x-admin-token" not in calls[0].headers


def test_errors_keep_their_status(gateway):
    client, _ = gateway(status=422)
    with client:
        assert client.post("/api/voice", content=b"x").status_code == 422


def test_large_upload_is_refused(gateway):
    client, calls = gateway()
    with client:
        assert client.post("/api/voice", content=b"x" * (12 * 1024 * 1024)).status_code == 413
    assert calls == []


def test_slow_answer_is_kept_alive_and_stays_valid_json(gateway):
    client, _ = gateway(delay=0.3, heartbeat_s=0.05)
    with client:
        response = client.post("/api/chat", json={})
    assert response.content.startswith(b"  ")
    assert response.json() == {"answer": "oui"}


def test_slow_failure_breaks_the_connection(gateway):
    client, _ = gateway(status=500, delay=0.2, heartbeat_s=0.05)
    with client, pytest.raises(httpx.HTTPStatusError):
        client.post("/api/chat", json={})


def test_emails():
    assert partager.parse_emails(" a.b@beac.int, c@x.org ") == ["a.b@beac.int", "c@x.org"]
    # Un domaine entier ou une option de cloudflared ne doivent pas passer.
    for bad in ("", "*@beac.int", "nom", "--url", "a@b"):
        assert partager.parse_emails(bad) is None


def test_link_is_never_public(tmp_path):
    with pytest.raises(ValueError):
        partager.tunnel_command(tmp_path, [])
    command = partager.tunnel_command(tmp_path, ["a@x.org", "b@x.org"])
    assert command.count("--allowed-mail") == 2


def test_last_email_is_offered_again(tmp_path, monkeypatch):
    answers = iter(["pas une adresse", "a@x.org", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    state = lancer.State(tmp_path / "s.json")
    assert partager.ask_emails(state) == ["a@x.org"]
    assert partager.ask_emails(lancer.State(tmp_path / "s.json")) == ["a@x.org"]


def fake_tunnel(text):
    code = f"import time; print({text!r}, flush=True); time.sleep(30)"
    return [sys.executable, "-c", code]


def test_link_is_read_from_the_tunnel():
    process, link = partager.open_tunnel(
        fake_tunnel("https://api.trycloudflare.com\n|  https://un-deux-3.trycloudflare.com  |")
    )
    lancer.stop([process])
    assert link == "https://un-deux-3.trycloudflare.com"


def test_blocked_network_is_explained(monkeypatch):
    monkeypatch.setattr(partager, "LINK_TIMEOUT_S", 1)
    with pytest.raises(SystemExit, match="partage de connexion"):
        partager.open_tunnel(fake_tunnel("failed to dial"))


# Phrases écrites par cloudflared 2026.12.2 (paquet quicktunnelauth).
@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        ("broker assertion identity is not authorized", "l'adresse"),
        ("validate broker assertion: fetch broker JWKS: request broker JWKS: timeout", "ne joint"),
        ("validate broker assertion: broker assertion has expired", "horloge"),
        (
            "validate broker assertion: validate broker assertion standard claims: "
            "validation failed, token issued in the future (iat)",
            "horloge",
        ),
        ("verify authentication-state cookie: request contains 0 cookies", "Rouvre le lien"),
    ],
)
def test_refusal_is_explained(reason, expected):
    line = f'WRN HTTP request authorization failed before origin selection error="{reason}"'
    assert expected in partager.explain_refusal(line)
    assert partager.explain_refusal("INF Registered tunnel connection") is None


def test_refusal_is_shown_while_sharing(capfd):
    line = "WRN HTTP request authorization failed error=identity is not authorized"
    process, _ = partager.open_tunnel(fake_tunnel(f"https://a-b.trycloudflare.com\n{line}"))
    deadline = time.monotonic() + 5
    shown = ""
    while "Visiteur refusé" not in shown and time.monotonic() < deadline:
        time.sleep(0.05)
        shown += capfd.readouterr().out
    lancer.stop([process])
    assert "Visiteur refusé : l'adresse" in shown


@pytest.mark.parametrize(("offset", "warned"), [(0, False), (90, True), (-90, True)])
def test_wrong_clock_is_reported(monkeypatch, capsys, offset, warned):
    class Response:
        headers = {"Date": formatdate(time.time() + offset, usegmt=True)}

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

    class Opener:
        def open(self, *_, **__):
            return Response()

    monkeypatch.setattr(lancer, "http_without_proxy", Opener())
    partager.check_login_service()
    assert ("horloge" in capsys.readouterr().out) == warned
