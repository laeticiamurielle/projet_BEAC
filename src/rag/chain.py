"""Pipeline RAG : question -> recherche -> prompt -> LLM -> réponse sourcée."""

import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.vectorstores import VectorStore

from src.config import Lang
from src.rag.grounding import drop_unknown_citations, quote, unsupported_facts
from src.rag.lexical import LexicalIndex, expand_acronyms
from src.rag.listing import is_open, matching_list, official_heading
from src.rag.prompts import LIST_ANSWER, QUOTE_ANSWER, SYSTEM_PROMPT, USER_TEMPLATE, no_answer
from src.rag.segments import LABELS, TRANSVERSAL, route_question
from src.rag.vectorstore import segment_filter
from src.schemas import Source

log = logging.getLogger("assistant")

_RRF = 60  # constante usuelle de la fusion par rang (reciprocal rank fusion)
_MAX_CONTINUATION = 3000  # caractères ajoutés au plus : le contexte du modèle est limité


@dataclass
class RagAnswer:
    answer: str
    sources: list[Source] = field(default_factory=list)
    grounded: bool = True
    segments: list[str] = field(default_factory=list)
    suggested_segment: str | None = None


def _strip_prefix(text: str) -> str:
    return text.removeprefix("passage: ")


def _join(first: str, second: str) -> str:
    """Assemble deux extraits successifs sans répéter leur partie commune."""
    for size in range(min(len(first), len(second), 400), 0, -1):
        if first.endswith(second[:size]):
            return first + second[size:]
    return f"{first}\n{second}"


class RagPipeline:
    def __init__(
        self, store: VectorStore, llm: BaseChatModel, top_k: int = 4, min_score: float = 0.3
    ) -> None:
        self.store = store
        self.lexical = LexicalIndex(store)
        self.llm = llm
        self.top_k = top_k
        self.min_score = min_score

    def retrieve(
        self, question: str, segments: list[str] | None = None
    ) -> list[tuple[Document, float | None]]:
        """Combine la recherche par le sens et la recherche par mots.

        Cherche dans les segments donnés, ou dans toute la base si la liste est vide. Les documents
        transversaux, volumineux et généraux, occupent alors au plus un quart des places. Le score
        est la similarité de sens ; None si l'extrait n'a été trouvé que par ses mots.
        """
        # Le seuil écarte les hors sujet. Il ne sert à rien quand les mots de la question désignent
        # un segment, et il nuit en anglais, où les similarités avec des textes français baissent.
        min_score = 0.0 if route_question(question) else self.min_score
        question = expand_acronyms(question)
        n = self.top_k * 5
        by_meaning = self._search(question, n, segments) if segments else []
        if by_meaning:
            by_meaning += self._search(question, n, [TRANSVERSAL])
            by_meaning.sort(key=lambda hit: hit[1], reverse=True)
            by_words = self.lexical.search(question, n, [*segments, TRANSVERSAL])
        else:  # pas de segment, ou segment encore absent de l'index
            segments = None
            by_meaning = self._search(question, n)
            by_words = self.lexical.search(question, n)
        by_meaning = [(d, s) for d, s in by_meaning if s >= min_score]

        # Fusion par rang : les deux recherches n'ont pas la même échelle de score.
        fused: dict[str, float] = {}
        found: dict[str, tuple[Document, float | None]] = {}
        for ranking in (by_meaning, [(d, None) for d in by_words]):
            for rank, (doc, score) in enumerate(ranking):
                key = f"{doc.metadata.get('source')}|{doc.page_content}"
                # Le premier de chaque liste compte double : sinon un très bon extrait, trouvé par
                # une seule des deux recherches, passe derrière des extraits moyens dans les deux.
                fused[key] = fused.get(key, 0.0) + (2 if rank == 0 else 1) / (_RRF + rank)
                found.setdefault(key, (doc, score))

        hits, n_transversal = [], 0
        for key in sorted(fused, key=fused.__getitem__, reverse=True):
            if segments and found[key][0].metadata.get("segment") == TRANSVERSAL:
                if n_transversal >= self.top_k // 4:
                    continue
                n_transversal += 1
            hits.append(found[key])
            if len(hits) == self.top_k:
                break
        # Un texte du domaine passe avant une stratégie ou un rapport qui ne fait que le citer.
        if segments:
            hits.sort(key=lambda hit: hit[0].metadata.get("segment") == TRANSVERSAL)
        return hits

    def _search(
        self, question: str, k: int, segments: list[str] | None = None
    ) -> list[tuple[Document, float]]:
        where = {"filter": segment_filter(self.store, segments)} if segments else {}
        return self.store.similarity_search_with_relevance_scores(question, k=k, **where)

    def _with_continuation(self, hits: list) -> list:
        """Prolonge le premier extrait par sa suite, et toute liste coupée jusqu'à sa fin.

        Le découpage suit les pages : une liste d'articles à cheval sur deux pages est coupée.
        """
        extended, added, budget = [], set(), _MAX_CONTINUATION
        for rank, (doc, score) in enumerate(hits):
            text, last = _strip_prefix(doc.page_content), doc
            while (rank == 0 and last is doc) or is_open(text):
                last = self.lexical.following(last)
                if last is None or len(last.page_content) > budget:
                    break
                budget -= len(last.page_content)
                added.add(last.page_content)
                text = _join(text, _strip_prefix(last.page_content))
            extended.append((Document(text, metadata=doc.metadata), score))
        kept = [e for e, (d, _) in zip(extended, hits, strict=True) if d.page_content not in added]
        return kept or extended

    def _heading(self, doc: Document) -> str | None:
        first = self.lexical.beginning(doc)
        return official_heading(_strip_prefix(first.page_content)) if first else None

    def _official_list(self, question: str, lang: Lang, hits: list) -> tuple[int, str] | None:
        """Rang de l'extrait et réponse, si une liste officielle répond exactement."""
        for rank, (doc, _) in enumerate(hits):
            found = matching_list(question, doc.page_content)
            if found is None:
                continue
            title = doc.metadata.get("title", doc.metadata.get("source", "?"))
            answer = LIST_ANSWER[lang].format(
                count=len(found.items),
                heading=expand_acronyms(self._heading(doc) or title),
                intro=found.intro,
                items=" ;\n".join(f"- {item}" for item in found.items) + ".",
                title=title,
            )
            return rank, answer
        return None

    def _format_context(self, hits: list[tuple[Document, float]]) -> str:
        parts = []
        for doc, _ in hits:
            page = doc.metadata.get("page")
            ref = doc.metadata.get("title", doc.metadata.get("source", "?"))
            ref += f", p. {page}" if page else ""
            heading = self._heading(doc)
            origin = f"Texte : {heading}\n" if heading else ""
            parts.append(f"[{ref}]\n{origin}{_strip_prefix(doc.page_content)}")
        return "\n---\n".join(parts)

    @staticmethod
    def _format_history(history: list[tuple[str, str]]) -> str:
        # Les questions seulement : une erreur dans une réponse passée se propagerait aux suivantes.
        return "\n".join(q for q, _ in history) or "-"

    @staticmethod
    def _sources(hits: list[tuple[Document, float]]) -> list[Source]:
        return [
            Source(
                title=d.metadata.get("title", d.metadata.get("source", "?")),
                url=d.metadata.get("url"),
                page=d.metadata.get("page"),
                segment=d.metadata.get("segment"),
                excerpt=_strip_prefix(d.page_content)[:300],
                score=None if s is None else round(s, 3),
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
                    question=expand_acronyms(question),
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
        """segment : imposé par l'appelant (onglet) ; sinon déduit de la question."""
        history = history or []
        routed = route_question(question, history)
        segments = [segment] if segment else routed
        # Question posée dans un onglet alors que ses mots désignent un autre segment.
        suggested = routed[0] if segment and routed and segment not in routed else None
        hits = self.retrieve(question, segments)
        if not hits:
            return RagAnswer(
                no_answer(lang, segments),
                grounded=False,
                segments=segments,
                suggested_segment=suggested,
            )
        extended = self._with_continuation(hits)
        if listed := self._official_list(question, lang, extended):
            rank, text = listed
            # Le texte cité passe en tête des sources affichées.
            shown = [extended[rank], *extended[:rank], *extended[rank + 1 :]]
            return RagAnswer(
                text,
                sources=self._sources(shown),
                segments=segments,
                suggested_segment=suggested,
            )
        msg = await self.llm.ainvoke(self._messages(question, lang, extended, history, segments))
        return RagAnswer(
            self._checked(str(msg.content), question, lang, extended),
            sources=self._sources(hits),
            segments=segments,
            suggested_segment=suggested,
        )

    def _checked(self, answer: str, question: str, lang: Lang, hits: list) -> str:
        """Remplace par une citation toute réponse contenant un fait absent des extraits."""
        titles = [d.metadata.get("title", d.metadata.get("source", "?")) for d, _ in hits]
        answer = drop_unknown_citations(answer, titles)
        evidence = f"{self._format_context(hits)}\n{expand_acronyms(question)}"
        invented = unsupported_facts(answer, evidence)
        if answer and not invented:
            return answer
        log.warning("Réponse remplacée par une citation ; absents des extraits : %s", invented)
        excerpt = quote(_strip_prefix(hits[0][0].page_content))
        return QUOTE_ANSWER[lang].format(excerpt=excerpt, title=titles[0])

    async def stream(
        self,
        question: str,
        lang: Lang,
        history: list[tuple[str, str]] | None = None,
        segment: str | None = None,
    ) -> AsyncIterator[str | list[Source]]:
        """Produit la liste des sources, puis le texte, envoyé d'un bloc une fois vérifié."""
        result = await self.answer(question, lang, history, segment)
        yield result.sources
        yield result.answer
