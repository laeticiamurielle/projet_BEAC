"""Reprise après coupure et réutilisation des vecteurs, avec une vraie base Chroma."""

import pytest

from src.config import Settings
from src.rag.embeddings import HashEmbeddings
from src.rag.sync import run_full_sync
from src.rag.vectorstore import build_vectorstore


class CountingEmbeddings(HashEmbeddings):
    """Compte les textes calculés ; peut simuler une coupure après `fail_after` textes."""

    def __init__(self) -> None:
        super().__init__()
        self.count = 0
        self.fail_after: int | None = None

    def embed_documents(self, texts):
        if self.fail_after is not None and self.count + len(texts) > self.fail_after:
            raise KeyboardInterrupt
        self.count += len(texts)
        return super().embed_documents(texts)


@pytest.fixture
def env(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    emb = CountingEmbeddings()
    store = build_vectorstore(
        Settings(vector_store="chroma", chroma_dir=str(tmp_path / "chroma")), emb
    )

    def run():
        return run_full_sync(store, raw, None, tmp_path / "manifest.json", 60, 0)

    def write(name: str, n: int) -> None:
        text = "\n\n".join(f"Phrase numéro {i} du document {name} pour le test." for i in range(n))
        (raw / name).write_text(text, encoding="utf-8")

    return raw, store, emb, run, write


def test_interrupted_sync_resumes_without_recomputing(env):
    _, store, emb, run, write = env
    write("a.md", 100)
    write("b.md", 150)
    emb.fail_after = 200  # coupure au milieu de b.md
    with pytest.raises(KeyboardInterrupt):
        run()
    assert 100 < emb.count < 250

    emb.fail_after = None
    report = run()
    assert report.unchanged == 1 and report.added == ["b.md"]
    assert emb.count == 250  # aucun extrait calculé deux fois
    assert store._collection.count() == 250


def test_moved_document_reuses_its_vectors(env):
    raw, store, emb, run, write = env
    write("a.md", 100)
    run()
    folder = raw / "SEGMENT ASSURANCE"
    folder.mkdir()
    (raw / "a.md").rename(folder / "a.md")
    report = run()
    assert report.added == ["SEGMENT ASSURANCE/a.md"] and report.removed == ["a.md"]
    assert emb.count == 100
    metadatas = store.get(include=["metadatas"])["metadatas"]
    assert len(metadatas) == 100 and {m["segment"] for m in metadatas} == {"assurance"}
