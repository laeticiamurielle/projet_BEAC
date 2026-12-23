"""Accès à la base vectorielle (Chroma en local, mémoire pour les tests)."""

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
