"""Fabrique d'embeddings."""

import hashlib
import math

from langchain_core.embeddings import Embeddings

from src.config import Settings


class HashEmbeddings(Embeddings):
    """Embeddings déterministes par sac de mots hachés, sans téléchargement.

    Pour les tests et la CI uniquement : la qualité sémantique est très faible.
    """

    def __init__(self, dim: int = 256) -> None:
        self.dim = dim

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for token in text.lower().split():
            h = int(hashlib.md5(token.strip(".,;:!?()«»\"'").encode()).hexdigest(), 16)
            vec[h % self.dim] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


def build_embeddings(settings: Settings) -> Embeddings:
    if settings.embedding_provider == "fake":
        return HashEmbeddings()
    from langchain_huggingface import HuggingFaceEmbeddings

    # Les modèles e5 attendent les préfixes "query: " / "passage: ".
    is_e5 = "e5" in settings.embedding_model
    return HuggingFaceEmbeddings(
        model_name=settings.embedding_model,
        encode_kwargs={"normalize_embeddings": True},
        query_encode_kwargs={"prompt": "query: "} if is_e5 else {},
        # passage: ajouté à l'ingestion, voir ingest.py
    )
