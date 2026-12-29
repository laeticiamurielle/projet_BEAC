"""Recherche par mots (BM25) et sigles, en complément de la recherche par le sens.

Le modèle d'embeddings ne connaît pas les sigles de la zone CEMAC (« SBMG ») et confond des textes
au vocabulaire proche. La recherche par mots retrouve, elle, les termes exacts.
"""

import math
import re
from collections import Counter, defaultdict

from langchain_core.documents import Document
from langchain_core.vectorstores import InMemoryVectorStore, VectorStore

from src.rag.segments import normalize

GLOSSARY = {
    "beac": "Banque des États de l'Afrique centrale",
    "bic": "bureau d'information sur le crédit",
    "bvmac": "Bourse des valeurs mobilières de l'Afrique centrale",
    "cima": "Conférence interafricaine des marchés d'assurances",
    "cip": "centrale des incidents de paiement",
    "cipres": "Conférence interafricaine de la prévoyance sociale",
    "cobac": "Commission bancaire de l'Afrique centrale",
    "cosumaf": "Commission de surveillance du marché financier de l'Afrique centrale",
    "crca": "Commission régionale de contrôle des assurances",
    "emf": "établissement de microfinance",
    "gimac": "Groupement interbancaire monétique de l'Afrique centrale",
    "sbmg": "service bancaire minimum garanti",
    "srif": "stratégie régionale d'inclusion financière",
    "teg": "taux effectif global",
}

# Autres façons de nommer un sigle : les SBMG sont les services que la banque doit offrir sans frais
# (article 5 du règlement 01/20/CEMAC/UMAC/COBAC).
_ALIASES = [
    ({"service", "bancaire", "gratuit"}, "sbmg"),
    ({"service", "banking", "free"}, "sbmg"),
]

_STOPWORDS = set(
    "a ai au aux avec c ce ces cette comment d dans de des du elle en est et eux il ils j je l la "
    "le les leur lui ma mais me mes moi mon n ne nos notre nous on ou par pas pour qu que quel "
    "quelle quelles quels qui quoi s sa se ses si son sont sur t ta te tes toi ton tu un une vos "
    "votre vous y the of and to in is are what how my can do does i it for on an".split()
)
_K1, _B = 1.5, 0.75
_PAGE = 1000  # lecture de la base par lots


def replace_aliases(words: set[str]) -> set[str]:
    """{"service", "bancaire", "gratuit"} -> {"sbmg"}."""
    for alias, acronym in _ALIASES:
        if alias <= words:
            words = (words - alias) | {acronym}
    return words


def expand_acronyms(question: str) -> str:
    """« les SBMG ? » -> « les SBMG ? (SBMG : service bancaire minimum garanti) »."""
    text = normalize(question)
    words = {w for word in text.split() for w in (word, word.removesuffix("s"))}
    words = replace_aliases(words)
    found = [
        f"{key.upper()} : {meaning}"
        for key, meaning in GLOSSARY.items()
        if key in words and normalize(meaning) not in text
    ]
    return f"{question} ({' ; '.join(found)})" if found else question


def tokenize(text: str) -> list[str]:
    # Pluriel réduit au singulier : « services bancaires » = « service bancaire ».
    return [
        re.sub(r"(?<=\w{3})[sx]$", "", word)
        for word in normalize(text).split()
        if word not in _STOPWORDS
    ]


def _count(store: VectorStore) -> int:
    if isinstance(store, InMemoryVectorStore):
        return len(store.store)
    return store._collection.count()


def _all_documents(store: VectorStore) -> list[Document]:
    if isinstance(store, InMemoryVectorStore):
        return [Document(d["text"], metadata=d["metadata"]) for d in store.store.values()]
    docs = []
    for offset in range(0, _count(store), _PAGE):
        page = store.get(limit=_PAGE, offset=offset, include=["documents", "metadatas"])
        docs += [
            Document(text, metadata=meta or {})
            for text, meta in zip(page["documents"], page["metadatas"], strict=True)
        ]
    return docs


class LexicalIndex:
    """Index BM25 en mémoire, construit depuis la base vectorielle au premier usage."""

    def __init__(self, store: VectorStore) -> None:
        self.store = store
        self._size = -1

    def refresh(self) -> None:
        self.docs = _all_documents(self.store)
        self._size = len(self.docs)
        self._postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self._lengths = []
        self._by_position: dict[tuple, Document] = {}
        for i, doc in enumerate(self.docs):
            # Le titre compte aussi : c'est souvent là que figure l'objet du texte.
            text = doc.page_content.removeprefix("passage: ")
            words = tokenize(f"{doc.metadata.get('title', '')} {text}")
            self._lengths.append(len(words))
            for word, n in Counter(words).items():
                self._postings[word].append((i, n))
            if position := _position(doc):
                self._by_position[position] = doc

    def _ensure_fresh(self) -> None:
        if self._size != _count(self.store):
            self.refresh()

    def search(self, question: str, k: int, segments: list[str] | None = None) -> list[Document]:
        """Meilleurs extraits contenant au moins la moitié, en poids, des mots de la question."""
        self._ensure_fresh()
        if not self.docs:
            return []
        average = sum(self._lengths) / len(self.docs) or 1
        scores: dict[int, float] = defaultdict(float)
        covered: dict[int, float] = defaultdict(float)
        total = 0.0
        for word in set(tokenize(question)):
            postings = self._postings.get(word, [])
            idf = math.log(1 + (len(self.docs) - len(postings) + 0.5) / (len(postings) + 0.5))
            total += idf
            for i, n in postings:
                norm = _K1 * (1 - _B + _B * self._lengths[i] / average)
                scores[i] += idf * n * (_K1 + 1) / (n + norm)
                covered[i] += idf
        kept = [
            i
            for i in scores
            if covered[i] * 2 >= total
            and (not segments or self.docs[i].metadata.get("segment") in segments)
        ]
        kept.sort(key=lambda i: scores[i], reverse=True)
        return [self.docs[i] for i in kept[:k]]

    def following(self, doc: Document) -> Document | None:
        """Extrait qui suit immédiatement dans le même document."""
        position = _position(doc)
        return self._at(position, position[-1] + 1) if position else None

    def beginning(self, doc: Document) -> Document | None:
        """Premier extrait du même document, où figure le titre officiel."""
        position = _position(doc)
        return self._at(position, 0) if position else None

    def _at(self, position: tuple, chunk_id: int) -> Document | None:
        self._ensure_fresh()
        return self._by_position.get((*position[:-1], chunk_id))


def _position(doc: Document) -> tuple | None:
    meta = doc.metadata
    if "chunk_id" not in meta:
        return None
    return (meta.get("source"), meta.get("sha256"), meta.get("segment"), meta["chunk_id"])
