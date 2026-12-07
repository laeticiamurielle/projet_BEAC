"""Pipeline RAG : question -> recherche -> prompt -> LLM -> réponse sourcée."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.vectorstores import VectorStore

from src.config import Lang
from src.rag.prompts import NO_ANSWER, SYSTEM_PROMPT, USER_TEMPLATE
from src.schemas import Source


@dataclass
class RagAnswer:
    answer: str
    sources: list[Source] = field(default_factory=list)
    grounded: bool = True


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

    def retrieve(self, question: str) -> list[tuple[Document, float]]:
        hits = self.store.similarity_search_with_relevance_scores(question, k=self.top_k)
        return [(d, s) for d, s in hits if s >= self.min_score]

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
                excerpt=_strip_prefix(d.page_content)[:300],
                score=round(s, 3),
            )
            for d, s in hits
        ]

    def _messages(self, question: str, lang: Lang, hits, history) -> list:
        return [
            SystemMessage(SYSTEM_PROMPT[lang]),
            HumanMessage(
                USER_TEMPLATE.format(
                    context=self._format_context(hits),
                    history=self._format_history(history),
                    question=question,
                )
            ),
        ]

    async def answer(
        self, question: str, lang: Lang, history: list[tuple[str, str]] | None = None
    ) -> RagAnswer:
        hits = self.retrieve(question)
        if not hits:
            return RagAnswer(answer=NO_ANSWER[lang], grounded=False)
        msg = await self.llm.ainvoke(self._messages(question, lang, hits, history or []))
        return RagAnswer(answer=str(msg.content).strip(), sources=self._sources(hits))

    async def stream(
        self, question: str, lang: Lang, history: list[tuple[str, str]] | None = None
    ) -> AsyncIterator[str | list[Source]]:
        """Produit d'abord la liste des sources, puis les morceaux de texte."""
        hits = self.retrieve(question)
        if not hits:
            yield []
            yield NO_ANSWER[lang]
            return
        yield self._sources(hits)
        async for chunk in self.llm.astream(self._messages(question, lang, hits, history or [])):
            if chunk.content:
                yield str(chunk.content)
