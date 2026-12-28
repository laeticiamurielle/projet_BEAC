"""Accès à la base vectorielle (Chroma en local, mémoire pour les tests)."""

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore, VectorStore

from src.config import Settings

COLLECTION = "cemac_education_financiere"


class MemoryStore(InMemoryVectorStore):
    """Base en mémoire (tests) : le score renvoyé est déjà une similarité cosinus."""

    def _select_relevance_score_fn(self):
        return lambda score: score


def segment_filter(store: VectorStore, segments: list[str]):
    """Filtre sur la métadonnée `segment`, dans le format attendu par la base."""
    if isinstance(store, InMemoryVectorStore):
        return lambda doc: doc.metadata.get("segment") in segments
    return {"segment": {"$in": segments}}


def stored_vectors(store: VectorStore, ids: list[str]) -> dict[str, list[float]]:
    """Vecteurs déjà calculés, par texte. Les ids absents de l'index sont ignorés."""
    if isinstance(store, InMemoryVectorStore):
        found = [store.store[i] for i in ids if i in store.store]
        return {d["text"]: d["vector"] for d in found}
    if not ids:
        return {}
    got = store.get(ids=ids, include=["documents", "embeddings"])
    return dict(zip(got["documents"], got["embeddings"], strict=True))


def add_chunks(
    store: VectorStore, chunks: list[Document], ids: list[str], known: dict[str, list[float]]
) -> None:
    """Indexe des extraits en ne calculant que les vecteurs absents de `known`."""
    if isinstance(store, InMemoryVectorStore):
        store.add_documents(chunks, ids=ids)
        return
    texts = [c.page_content for c in chunks]
    missing = list(dict.fromkeys(t for t in texts if t not in known))
    computed = store.embeddings.embed_documents(missing) if missing else []
    vectors = {**known, **dict(zip(missing, computed, strict=True))}
    # langchain-chroma ne sait pas recevoir des vecteurs déjà calculés : on passe par Chroma.
    store._collection.upsert(
        ids=ids,
        documents=texts,
        embeddings=[vectors[t] for t in texts],
        metadatas=[c.metadata for c in chunks],
    )


def build_vectorstore(settings: Settings, embeddings: Embeddings) -> VectorStore:
    if settings.vector_store == "memory":
        return MemoryStore(embedding=embeddings)
    from langchain_chroma import Chroma

    return Chroma(
        collection_name=COLLECTION,
        embedding_function=embeddings,
        persist_directory=settings.chroma_dir,
        collection_metadata={"hnsw:space": "cosine"},
    )
