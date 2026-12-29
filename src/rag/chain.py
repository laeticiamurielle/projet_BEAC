"""Pipeline RAG : question -> recherche -> prompt -> LLM -> réponse sourcée."""

import logging
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.vectorstores import VectorStore

from src.config import Lang
from src.rag.frequent import SURE, FrequentQuestions, Topic
from src.rag.grounding import Verifier, unsupported_facts
from src.rag.lexical import LexicalIndex, expand_acronyms
from src.rag.listing import matching_list
from src.rag.prompts import (
    ARTICLE,
    LIST_ANSWER,
    NEAREST_INTRO,
    QUOTE,
    QUOTE_INTRO,
    SOURCE_LINE,
    SYSTEM_PROMPT,
    TRANSLATE,
    TRANSLATED,
    USER_TEMPLATE,
    no_answer,
)
from src.rag.segments import LABELS, TRANSVERSAL, route_question
from src.rag.vectorstore import segment_filter
from src.schemas import Source

log = logging.getLogger("assistant")

_FILE_MARKS = re.compile(r"(?:[\s_-]+(?:compress\w*|\(?\d\)?))+$", re.I)
_RRF = 60  # constante usuelle de la fusion par rang (reciprocal rank fusion)
_MAX_CONTEXT = 6500  # caractères de textes officiels transmis au modèle
_MIN_COVERAGE = 0.5  # part de la question dont un passage doit parler pour être cité en réponse

# Part de la question dont la réponse du modèle doit parler. Mesuré : 0,71 et plus pour les réponses
# justes, 0,54 et moins pour des phrases exactes mais hors sujet.
_MIN_ANSWER_COVERAGE = 0.6


@dataclass
class RagAnswer:
    answer: str
    sources: list[Source] = field(default_factory=list)
    grounded: bool = True
    segments: list[str] = field(default_factory=list)
    suggested_segment: str | None = None


def _title(doc: Document) -> str:
    meta = doc.metadata
    if heading := meta.get("heading"):
        return heading
    # « Reglement-n°01_…_compressed (1) » : marques laissées par les outils, sans intérêt ici.
    return _FILE_MARKS.sub("", meta.get("title") or meta.get("source", "?"))


def reference(doc: Document, lang: Lang = "fr") -> str:
    """« Règlement COBAC R-2020/04 relatif au…, article 2, p. 1 »."""
    parts = [_title(doc)]
    if article := doc.metadata.get("article"):
        parts.append(ARTICLE[lang].format(article=article))
    if page := doc.metadata.get("page"):
        parts.append(f"p. {page}")
    return ", ".join(parts)


class RagPipeline:
    def __init__(
        self,
        store: VectorStore,
        llm: BaseChatModel,
        top_k: int = 4,
        min_score: float = 0.3,
        topics: list[Topic] | None = None,
    ) -> None:
        self.store = store
        self.lexical = LexicalIndex(store)
        self.frequent = FrequentQuestions(topics or [], store.embeddings)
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
        asked, question = question, expand_acronyms(question)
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
        by_meaning = self._passages([(d, s) for d, s in by_meaning if s >= min_score])

        # Fusion par rang : les deux recherches n'ont pas la même échelle de score.
        fused: dict[tuple, float] = {}
        found: dict[tuple, tuple[Document, float | None]] = {}
        for ranking in (by_meaning, [(d, None) for d in by_words]):
            for rank, (doc, score) in enumerate(ranking):
                key = (doc.metadata.get("source"), doc.page_content)
                # Le premier de chaque liste compte double : sinon un très bon passage, trouvé par
                # une seule des deux recherches, passe derrière des passages moyens dans les deux.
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
        return self._with_designated(asked, hits)

    def _designated(self, question: str) -> tuple[list, bool]:
        """Articles désignés pour une question fréquente proche ; True si elle est très proche."""
        matched = self.frequent.match(question)
        if matched is None:
            return [], False
        topic, score = matched
        articles = [self.lexical.article(name, n) for name, numbers in topic.texts for n in numbers]
        return [(doc, score) for doc in articles if doc is not None], score >= SURE

    def _with_designated(self, question: str, hits: list) -> list:
        chosen, sure = self._designated(question)
        others = [h for h in hits if all(h[0] is not doc for doc, _ in chosen)]
        if sure:
            return [*chosen, *others][: max(self.top_k, len(chosen))]
        return [*others[: self.top_k - len(chosen[:2])], *chosen[:2]]

    def _passages(self, chunks: list) -> list[tuple[Document, float]]:
        """Remplace chaque extrait par l'article dont il vient, sans doublon."""
        found: dict[tuple, tuple[Document, float]] = {}
        for chunk, score in chunks:
            passage = self.lexical.passage_of(chunk)
            if passage is not None:
                key = (passage.metadata.get("source"), passage.page_content)
                found.setdefault(key, (passage, score))
        return list(found.values())

    def _search(
        self, question: str, k: int, segments: list[str] | None = None
    ) -> list[tuple[Document, float]]:
        where = {"filter": segment_filter(self.store, segments)} if segments else {}
        return self.store.similarity_search_with_relevance_scores(question, k=k, **where)

    def _official_list(self, question: str, lang: Lang, hits: list) -> tuple[int, str] | None:
        """Rang du passage et réponse, si une liste officielle répond exactement."""
        for rank, (doc, _) in enumerate(hits):
            found = matching_list(question, self.lexical.whole_article(doc))
            if found:
                answer = LIST_ANSWER[lang].format(
                    count=len(found.items),
                    reference=expand_acronyms(reference(doc, lang)),
                    intro=found.intro,
                    items=" ;\n".join(f"- {item}" for item in found.items) + ".",
                )
                return rank, answer
        return None

    @staticmethod
    def _format_context(hits: list[tuple[Document, float]]) -> str:
        parts, room = [], _MAX_CONTEXT
        for doc, _ in hits:
            if parts and len(doc.page_content) > room:
                continue
            room -= len(doc.page_content)
            parts.append(f"[{reference(doc)}]\n{doc.page_content}")
        return "\n---\n".join(parts)

    @staticmethod
    def _format_history(history: list[tuple[str, str]]) -> str:
        # Les questions seulement : une erreur dans une réponse passée se propagerait aux suivantes.
        return "\n".join(q for q, _ in history) or "-"

    @staticmethod
    def _sources(hits: list[tuple[Document, float]]) -> list[Source]:
        return [
            Source(
                title=_title(d),
                url=d.metadata.get("url"),
                page=d.metadata.get("page"),
                segment=d.metadata.get("segment"),
                article=d.metadata.get("article"),
                excerpt=d.page_content,
                complete=d.metadata.get("complete", False),
                document=d.metadata.get("sha256"),
                score=None if s is None else round(s, 3),
            )
            for d, s in hits
        ]

    def _messages(self, question: str, hits, history, segments) -> list:
        return [
            SystemMessage(SYSTEM_PROMPT),
            HumanMessage(
                USER_TEMPLATE.format(
                    domain=", ".join(LABELS[s]["fr"] for s in segments) or "-",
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
        # Sujet signalé comme absent des documents : citer un texte voisin induirait en erreur.
        absent = self.frequent.is_absent(question)
        hits = [] if absent else self.retrieve(question, segments)
        if not hits:
            return RagAnswer(
                no_answer(lang, segments),
                grounded=False,
                segments=segments,
                suggested_segment=suggested,
            )
        if listed := self._official_list(question, lang, hits):
            rank, text = listed
            hits = [hits[rank], *hits[:rank], *hits[rank + 1 :]]
        else:
            msg = await self.llm.ainvoke(self._messages(question, hits, history, segments))
            text, hits = await self._composed(str(msg.content), question, lang, hits)
        return RagAnswer(
            text or no_answer(lang, segments),
            sources=self._sources(hits),
            grounded=bool(text),
            segments=segments,
            suggested_segment=suggested,
        )

    def _verified(
        self, answer: str, question: str, lang: Lang, hits: list, known: list
    ) -> tuple[str, list]:
        """Garde une réponse entièrement confirmée par les textes.

        Renvoie aussi les passages, ceux qui la confirment en tête. Réponse vide : une phrase
        n'est pas confirmée, ou les textes trouvés parlent d'autre chose que la question.
        """
        verifier = Verifier(question, [d.page_content for d, _ in hits], self.lexical.rarity)
        text, used = verifier.with_sources(answer)
        # Inutile pour un article désigné (`known`), impossible en anglais : les mots de la question
        # ne se retrouvent pas dans un texte français.
        on_topic = lang == "en" or any(
            any(hits[i][0] is doc for doc in known)
            or (
                verifier.coverage(hits[i][0].page_content) >= _MIN_COVERAGE
                and verifier.coverage(answer) >= _MIN_ANSWER_COVERAGE
            )
            for i in used
        )
        if not text or not on_topic:
            return "", hits
        order = sorted(range(len(hits)), key=lambda i: (i not in used, i))
        for new, old in enumerate(order, 1):
            text = text.replace(f"[{old + 1}]", f"[#{new}]")
        return text.replace("[#", "["), [hits[i] for i in order]

    async def _translated(self, text: str) -> str:
        """Traduction anglaise d'une réponse vérifiée ; vide si un nombre ou un sigle change."""
        plain = re.sub(r" \[\d+\]", "", text)
        msg = await self.llm.ainvoke([SystemMessage(TRANSLATE), HumanMessage(plain)])
        english = str(msg.content).strip()
        same = english and not unsupported_facts(english, plain)
        return f"{english} [1]\n{TRANSLATED}" if same else ""

    async def _composed(
        self, answer: str, question: str, lang: Lang, hits: list
    ) -> tuple[str, list]:
        """Réponse vérifiée et sa source ; sinon, citation du texte officiel lui-même."""
        chosen, sure = self._designated(question)
        known = [doc for doc, _ in chosen] if sure else []
        text, hits = self._verified(answer, question, lang, hits, known)
        if any(hits[0][0] is doc for doc in known[1:]):
            text = ""  # n'a retenu qu'un cas particulier, pas l'article principal du thème
        if text:
            designated = any(hits[0][0] is doc for doc, _ in chosen)
            if lang == "en":
                text = await self._translated(text)
            # Confirmée par un article désigné : on cite aussi les autres articles du thème, qui
            # portent la règle générale ou l'exception.
            if text and not designated and lang == "fr":
                source = SOURCE_LINE[lang].format(reference=reference(hits[0][0], lang))
                return f"{text}\n{source}", hits
            quoted = [doc for doc, _ in chosen] if designated else [hits[0][0]]
        else:
            log.warning("Réponse du modèle remplacée par le texte officiel : %s", answer[:200])
            quoted = known

        verifier = Verifier(question, [d.page_content for d, _ in hits], self.lexical.rarity)
        if not quoted:
            scores = [
                verifier.closeness(d.page_content, answer) - 0.05 * rank
                for rank, (d, _) in enumerate(hits)
            ]
            best = hits[scores.index(max(scores))][0]
            if lang == "fr" and verifier.coverage(best.page_content) < _MIN_COVERAGE:
                return "", hits
            theme = [doc for doc, _ in chosen]
            quoted = theme if any(best is doc for doc in theme) else [best]
        first = [next((h for h in hits if h[0] is doc), (doc, None)) for doc in quoted]
        if text and hits[0] in first:  # l'article qui confirme la réponse porte le numéro 1
            first.sort(key=lambda hit: hit is not hits[0])
        hits = [*first, *(h for h in hits if all(h[0] is not doc for doc in quoted))]
        text = (
            text or (QUOTE_INTRO if chosen and quoted[0] is chosen[0][0] else NEAREST_INTRO)[lang]
        )
        quotes = [
            QUOTE[lang].format(
                reference=reference(doc, lang), excerpt=verifier.quote(doc.page_content), number=n
            )
            for n, (doc, _) in enumerate(first, 1)
        ]
        return "\n".join([text, *quotes]), hits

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
