def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_chat_returns_sources(client):
    r = client.post("/chat", json={"question": "Comment ouvrir un compte bancaire ?"})
    body = r.json()
    assert r.status_code == 200
    assert body["grounded"] is True
    assert body["sources"][0]["title"] == "document test ouverture compte"
    assert body["session_id"]


def test_chat_unknown_topic_says_it_does_not_know(client):
    r = client.post("/chat", json={"question": "xyzzy quux", "lang": "en"})
    body = r.json()
    assert body["grounded"] is False
    assert body["sources"] == []


def test_chat_refuses_sensitive_data(client):
    r = client.post("/chat", json={"question": "Mon code PIN est 1234, est-ce bien ?"})
    assert r.json()["refused"] is True


def test_session_is_kept(client):
    sid = client.post("/chat", json={"question": "réclamation banque"}).json()["session_id"]
    r = client.post("/chat", json={"question": "et ensuite ?", "session_id": sid})
    assert r.json()["session_id"] == sid


def test_voice_pipeline(client):
    files = {"audio": ("q.webm", "Comment faire une réclamation à ma banque ?".encode())}
    r = client.post("/voice", files=files, data={"lang": "fr"})
    body = r.json()
    assert r.status_code == 200
    assert body["transcript"].startswith("Comment faire")
    assert body["word_timings"]


def test_voice_rejects_empty_audio(client):
    r = client.post("/voice", files={"audio": ("q.webm", b"")})
    assert r.status_code == 400


def test_websocket_streams(client):
    with client.websocket_connect("/ws/chat") as ws:
        ws.send_json({"question": "ouvrir un compte", "lang": "fr"})
        types = []
        while True:
            msg = ws.receive_json()
            types.append(msg["type"])
            if msg["type"] == "done":
                break
    assert types[0] == "sources" and "token" in types


def test_admin_sync_disabled_without_token(client):
    assert client.post("/admin/sync").status_code == 404


def test_admin_sync_requires_valid_token(client, monkeypatch, tmp_path):
    from src.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "admin_token", "secret")
    monkeypatch.setattr(s, "raw_dir", str(tmp_path))
    monkeypatch.setattr(s, "sources_file", str(tmp_path / "none.yaml"))
    monkeypatch.setattr(s, "chroma_dir", str(tmp_path / "chroma"))
    (tmp_path / "guide_test.md").write_text("Texte de test.", encoding="utf-8")

    assert client.post("/admin/sync", headers={"X-Admin-Token": "faux"}).status_code == 401
    r = client.post("/admin/sync", headers={"X-Admin-Token": "secret"})
    assert r.status_code == 200 and r.json()["added"] == ["guide_test.md"]


def test_official_document_is_served_only_if_indexed(client, tmp_path, monkeypatch):
    from app import get_settings
    from src.rag.sync import Manifest

    settings = get_settings()
    monkeypatch.setattr(settings, "raw_dir", str(tmp_path / "raw"))
    monkeypatch.setattr(settings, "chroma_dir", str(tmp_path))
    (tmp_path / "raw").mkdir()
    (tmp_path / "raw" / "texte.pdf").write_bytes(b"%PDF-test")
    manifest = Manifest(tmp_path / "manifest.json")
    manifest.entries["texte.pdf"] = {"sha256": "a" * 64, "ids": []}
    manifest.save()
    r = client.get("/documents/" + "a" * 12)
    assert r.content == b"%PDF-test" and r.headers["content-disposition"].startswith("inline")
    assert client.get("/documents/" + "b" * 12).status_code == 404
