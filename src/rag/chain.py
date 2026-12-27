"""Pipeline RAG : question -> recherche -> prompt -> LLM -> réponse sourcée."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.vectorstores import VectorStore

from src.config import Lang
from src.rag.prompts import SYSTEM_PROMPT, USER_TEMPLATE, no_answer
from src.rag.segments import LABELS, TRANSVERSAL, route_question
from src.rag.vectorstore import segment_filter
from src.schemas import Source


@dataclass
class RagAnswer:
    answer: str
    sources: list[Source] = field(default_factory=list)
    grounded: bool = True
    segments: list[str] = field(default_factory=list)


def _strip_prefix(text: str) -> str:
    return text.removeprefix("passage: ")


class RagPipeline:
    def __init__(
        self, store: VectorStore, llm: BaseChatModel, top_k: int = 4, min_score: float = 0.3
    ) -> None:
        self.store = store
        self.llm = llm
        self.top_k = top_k
        self.min_score = min_score

    def retrieve(
        self, question: str, segments: list[str] | None = None
    ) -> list[tuple[Document, float]]:
        """Cherche dans les segments donnés, ou dans toute la base si la liste est vide.

        Les documents transversaux, volumineux et généraux, occupent au plus un quart des
        places, et seulement s'ils sont plus pertinents que l'extrait du segment remplacé.
        """
        hits = self._search(question, segments) if segments else []
        if hits:
            shared = self._search(question, [TRANSVERSAL])[: self.top_k // 4]
            # Le tri garde les meilleurs : un extrait transversal moins pertinent est écarté.
            hits = sorted(hits + shared, key=lambda hit: hit[1], reverse=True)[: self.top_k]
        else:  # pas de segment, ou segment encore absent de l'index
            hits = self._search(question)
        return [(d, s) for d, s in hits if s >= self.min_score]

    def _search(
        self, question: str, segments: list[str] | None = None
    ) -> list[tuple[Document, float]]:
        where = {"filter": segment_filter(self.store, segments)} if segments else {}
        return self.store.similarity_search_with_relevance_scores(question, k=self.top_k, **where)

    @staticmethod
    def _format_context(hits: list[tuple[Document, float]]) -> str:
        parts = []
        for doc, _ in hits:
            page = doc.metadata.get("page")
            ref = doc.metadata.get("title", doc.metadata.get("source", "?"))
            ref += f", p. {page}" if page else ""
            parts.append(f"[{ref}]\n{_strip_prefix(doc.page_content)}")
        return "\n---\n".join(parts)

    @staticmethod
    def _format_history(history: list[tuple[str, str]]) -> str:
        return "\n".join(f"U: {q}\nA: {a}" for q, a in history) or "-"

    @staticmethod
    def _sources(hits: list[tuple[Document, float]]) -> list[Source]:
        return [
            Source(
                title=d.metadata.get("title", d.metadata.get("source", "?")),
                url=d.metadata.get("url"),
                page=d.metadata.get("page"),
                segment=d.metadata.get("segment"),
                excerpt=_strip_prefix(d.page_content)[:300],
                score=round(s, 3),
            )
            for d, s in hits
        ]

    def _messages(self, question: str, lang: Lang, hits, history, segments) -> list:
        return [
            SystemMessage(SYSTEM_PROMPT[lang]),
            HumanMessage(
                USER_TEMPLATE.format(
                    domain=", ".join(LABELS[s][lang] for s in segments) or "-",
                    context=self._format_context(hits),
                    history=self._format_history(history),
                    question=question,
                )
            ),
        ]

    async def answer(
        self,
        question: str,
        lang: Lang,
        history: list[tuple[str, str]] | None = None,
        segment: str | None = None,
    ) -> RagAnswer:
        """segment : imposé par l'appelant ; sinon déduit de la question."""
        segments = [segment] if segment else route_question(question, history)
        hits = self.retrieve(question, segments)
        if not hits:
            return RagAnswer(answer=no_answer(lang, segments), grounded=False, segments=segments)
        msg = await self.llm.ainvoke(self._messages(question, lang, hits, history or [], segments))
        return RagAnswer(
            answer=str(msg.content).strip(), sources=self._sources(hits), segments=segments
        )

    async def stream(
        self,
        question: str,
        lang: Lang,
        history: list[tuple[str, str]] | None = None,
        segment: str | None = None,
    ) -> AsyncIterator[str | list[Source]]:
        """Produit d'abord la liste des sources, puis les morceaux de texte."""
        segments = [segment] if segment else route_question(question, history)
        hits = self.retrieve(question, segments)
        if not hits:
            yield []
            yield no_answer(lang, segments)
            return
        yield self._sources(hits)
        messages = self._messages(question, lang, hits, history or [], segments)
        async for chunk in self.llm.astream(messages):
            if chunk.content:
                yield str(chunk.content)
