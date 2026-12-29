"""Questions fréquentes : les articles qui y répondent sont désignés à la main et validés."""

from dataclasses import dataclass
from pathlib import Path

import yaml
from langchain_core.embeddings import Embeddings

from src.rag.segments import normalize

# Avec multilingual-e5-small, deux questions de sens différent atteignent parfois 0,93. Au-dessus de
# SURE, les articles désignés passent en tête ; entre les deux, ils sont proposés avec les autres.
INSTITUTIONS = {"beac", "bvmac", "cima", "cipres", "cobac", "cosumaf", "gimac"}
SURE = 0.945
POSSIBLE = 0.905


@dataclass
class Topic:
    questions: list[str]
    texts: list[
        tuple[str, list[str]]
    ]  # (morceau du nom de fichier, articles) ; vide : sujet absent


def load_topics(path: Path) -> list[Topic]:
    if not path.exists():
        return []
    return [
        Topic(
            questions=entry["questions"],
            texts=[
                (t["document"], [str(a) for a in t["articles"]]) for t in entry.get("textes", [])
            ],
        )
        for entry in yaml.safe_load(path.read_text(encoding="utf-8")) or []
    ]


class FrequentQuestions:
    def __init__(self, topics: list[Topic], embeddings: Embeddings | None) -> None:
        self.topics = topics if embeddings else []
        self.embeddings = embeddings
        self._vectors: list[tuple[int, list[float], set[str]]] | None = None

    def match(self, question: str) -> tuple[Topic, float] | None:
        """Thème dont une question est proche de celle posée, et leur similarité."""
        if not self.topics:
            return None
        if self._vectors is None:
            self._vectors = [
                (i, self.embeddings.embed_query(q), _acronyms(q))
                for i, topic in enumerate(self.topics)
                for q in topic.questions
            ]
        asked = self.embeddings.embed_query(question)
        # « Rôle de la CIMA » et « rôle de la COBAC » se ressemblent trop : le sigle doit coïncider.
        names = _acronyms(question)
        scores = [
            (_cosine(asked, vector), i) for i, vector, known in self._vectors if known == names
        ]
        score, best = max(scores, default=(0.0, 0))
        return (self.topics[best], score) if score >= POSSIBLE else None

    def is_absent(self, question: str) -> bool:
        """Question connue à laquelle aucun document de la base ne répond."""
        matched = self.match(question)
        return bool(matched and not matched[0].texts and matched[1] >= SURE)


def _acronyms(question: str) -> set[str]:
    return set(normalize(question).split()) & INSTITUTIONS


def names_document(fragment: str, source: str) -> bool:
    return normalize(fragment) in normalize(source)


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norms = (sum(x * x for x in a) * sum(y * y for y in b)) ** 0.5
    return dot / norms if norms else 0.0
