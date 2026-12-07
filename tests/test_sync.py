from pathlib import Path

import pytest

from src.rag.embeddings import HashEmbeddings
from src.rag.sync import Manifest, run_full_sync
from src.rag.vectorstore import MemoryStore
from src.rag.web import WebSource, collect

PAGE = b"""<html><body><nav>menu</nav><h1>Guide</h1>
<p>Le client peut adresser une reclamation ecrite a sa banque.</p>
<a href="/docs/guide_compte.pdf">Guide ouverture de compte</a>
<a href="https://autre-site.example/x.pdf">externe</a>
</body></html>"""


def _pdf_bytes(text: str) -> bytes:
    """Petit PDF valide contenant `text`."""
    content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return bytes(out)


class FakeWeb:
    def __init__(self) -> None:
        self.pages = {
            "https://www.banque.example/guide": (PAGE, "text/html; charset=utf-8"),
            "https://www.banque.example/docs/guide_compte.pdf": (
                _pdf_bytes("Ouverture de compte : piece d identite requise"),
                "application/pdf",
            ),
        }
        self.calls: list[str] = []

    def __call__(self, url: str):
        self.calls.append(url)
        if url not in self.pages:
            raise RuntimeError("404")
        return self.pages[url]


@pytest.fixture
def env(tmp_path: Path):
    raw = tmp_path / "raw"
    raw.mkdir()
    sources = tmp_path / "sources.yaml"
    sources.write_text(
        "sources:\n  - url: https://www.banque.example/guide\n    title: Guide test\n"
        "    institution: TEST\n    follow_pdfs: true\n",
        encoding="utf-8",
    )
    store = MemoryStore(embedding=HashEmbeddings())
    web = FakeWeb()

    def run(**kw):
        return run_full_sync(
            store,
            raw,
            kw.get("sources", sources),
            tmp_path / "manifest.json",
            300,
            30,
            fetch=web,
        )

    return raw, store, web, run, tmp_path


def _count(store) -> int:
    return len(store.store)


def test_collect_follows_pdfs_on_allowed_domains_only():
    web = FakeWeb()
    src = WebSource(url="https://www.banque.example/guide", follow_pdfs=True)
    docs, errors = collect([src], {"www.banque.example"}, web)
    assert [d.kind for d in docs] == ["html", "pdf"]
    assert docs[1].title == "Guide ouverture de compte"
    assert "https://autre-site.example/x.pdf" not in web.calls
    assert errors == []


def test_collect_rejects_unlisted_domain():
    docs, errors = collect([WebSource(url="https://evil.example/")], {"www.banque.example"})
    assert docs == [] and "non autorisé" in errors[0]


def test_first_sync_indexes_local_and_web(env):
    raw, store, _, run, _ = env
    (raw / "faq_test.md").write_text("Question test sur les frais bancaires.", encoding="utf-8")
    report = run()
    assert len(report.added) == 3  # fichier local + page + PDF lié
    hits = store.similarity_search("reclamation ecrite banque", k=1)
    assert hits[0].metadata["url"] == "https://www.banque.example/guide"
    assert hits[0].metadata["institution"] == "TEST"


def test_second_sync_without_changes_does_nothing(env):
    _, store, _, run, _ = env
    run()
    before = _count(store)
    report = run()
    assert report.added == report.updated == report.removed == []
    assert report.unchanged == 2
    assert _count(store) == before


def test_modified_document_replaces_old_version(env):
    raw, store, _, run, _ = env
    f = raw / "faq_test.md"
    f.write_text("Ancienne version : les frais sont de dix.", encoding="utf-8")
    run()
    f.write_text("Nouvelle version : les frais sont de vingt.", encoding="utf-8")
    report = run()
    assert report.updated == ["faq_test.md"]
    texts = [d["text"] for d in store.store.values()]
    assert not any("Ancienne" in t for t in texts)
    assert any("Nouvelle" in t for t in texts)


def test_deleted_file_is_removed_from_index(env):
    raw, store, _, run, _ = env
    f = raw / "faq_test.md"
    f.write_text("Document temporaire.", encoding="utf-8")
    run()
    f.unlink()
    report = run()
    assert report.removed == ["faq_test.md"]
    assert not any("temporaire" in d["text"] for d in store.store.values())


def test_web_outage_does_not_wipe_web_documents(env):
    _, store, web, run, _ = env
    run()
    before = _count(store)
    web.pages.clear()  # site indisponible
    report = run()
    assert report.errors and report.removed == []
    assert _count(store) == before


def test_url_removed_from_whitelist_is_deleted(env):
    _, store, _, run, tmp = env
    run()
    empty = tmp / "empty.yaml"
    empty.write_text("sources: []\n", encoding="utf-8")
    report = run(sources=empty)
    assert len(report.removed) == 2
    assert _count(store) == 0


def test_manifest_is_persisted(env):
    _, _, _, run, tmp = env
    run()
    assert "https://www.banque.example/guide" in Manifest(tmp / "manifest.json").entries
