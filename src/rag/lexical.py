"""Recherche par mots (BM25) et sigles, en complément de la recherche par le sens.

Le modèle d'embeddings ne connaît pas les sigles de la zone CEMAC (« SBMG ») et confond des textes
au vocabulaire proche. La recherche par mots retrouve, elle, les termes exacts.
"""

import math
import re
from collections import Counter, defaultdict

from langchain_core.documents import Document
from langchain_core.vectorstores import InMemoryVectorStore, VectorStore

from src.rag.articles import DocumentText, official_heading
from src.rag.frequent import names_document
from src.rag.segments import normalize
from src.rag.vocabulary import legal_terms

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

_ACRONYMS = {*GLOSSARY, "cemac", "umac"}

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
    "votre vous y the of and to in is are what how my can do does i it for on an "
    "faire fait passe passer puis peux peut dois doit veux est il elle temps combien pourquoi "
    "quand risque difference entre cas when who which with from should could would me if there "
    "be".split()
)
_NUMBER_WORDS = {
    word: number
    for number, words in {
        "1": "premier premiere",
        "2": "deux deuxieme second seconde",
        "3": "trois troisieme",
        "4": "quatre quatrieme",
        "5": "cinq",
        "6": "six",
        "7": "sept",
        "8": "huit",
        "9": "neuf",
        "10": "dix",
        "12": "douze",
        "15": "quinze",
        "20": "vingt",
        "30": "trente",
        "40": "quarante",
        "50": "cinquante",
        "60": "soixante",
    }.items()
    for word in words.split()
}
_TITLE_WEIGHT = 3  # l'intitulé d'un article dit de quoi il parle
# Part des mots de la question, en poids, que doit contenir un passage.
_MIN_COVERED = 0.5
_MIN_COVERED_WITH_ADDED = 0.35
_ADDED_WEIGHT = 0.5  # mots ajoutés à la question : moins sûrs que les siens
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


def stem(word: str) -> str:
    """Début du mot (« déclarer » = « déclaration ») ; « quinze » et « 15 » sont équivalents."""
    word = _NUMBER_WORDS.get(word, word)
    return (word.lstrip("0") or "0") if word.isdigit() else word[:6]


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
    """Index BM25 en mémoire, construit depuis la base vectorielle au premier usage.

    Il porte sur des articles entiers, reconstitués à partir des extraits de la base.
    """

    def __init__(self, store: VectorStore) -> None:
        self.store = store
        self._size = -1

    def refresh(self) -> None:
        chunks = _all_documents(self.store)
        self._size = len(chunks)
        self.docs: list[Document] = []
        self._passages: dict[tuple, list[Document]] = {}  # extrait de la base -> passages
        self._texts: dict[tuple, DocumentText] = {}
        by_document: dict[tuple, list[Document]] = defaultdict(list)
        for i, chunk in enumerate(chunks):
            by_document[_document_key(chunk) or (i,)].append(chunk)
        for key, parts in by_document.items():
            self._add_document(key, parts)

        self._postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self._lengths = []
        for i, doc in enumerate(self.docs):
            # Le titre compte aussi : c'est souvent là que figure l'objet du texte.
            text = f"{doc.metadata.get('title', '')} {doc.page_content}"
            words = [stem(w) for w in tokenize(text)]
            self._lengths.append(len(words))
            lines = doc.page_content.split("\n")[:2]
            opening = " ".join(line for line in lines if len(line) < 90)
            words += [stem(w) for w in tokenize(opening)] * (_TITLE_WEIGHT - 1)
            for word, n in Counter(words).items():
                self._postings[word].append((i, n))

    def _add_document(self, key: tuple, parts: list[Document]) -> None:
        parts.sort(key=lambda d: d.metadata.get("chunk_id", 0))
        contents = [d.page_content.removeprefix("passage: ") for d in parts]
        text = DocumentText(
            [(c, d.metadata.get("page")) for c, d in zip(contents, parts, strict=True)]
        )
        self._texts[key] = text
        shared = {k: v for k, v in parts[0].metadata.items() if k not in ("chunk_id", "page")}
        if heading := official_heading(contents[0], _ACRONYMS):
            shared["heading"] = heading
        made = {}
        for passage in text.passages:
            meta = {**shared, "position": (key, passage), "complete": passage.complete}
            if passage.page is not None:
                meta["page"] = passage.page
            if passage.article is not None:
                meta["article"] = passage.article
            made[passage] = Document(passage.text, metadata=meta)
        self.docs += made.values()
        for i, part in enumerate(parts):
            self._passages[_chunk_key(part)] = [made[p] for p in text.passages_of(i)]

    def _ensure_fresh(self) -> None:
        if self._size != _count(self.store):
            self.refresh()

    def search(self, question: str, k: int, segments: list[str] | None = None) -> list[Document]:
        """Meilleurs passages contenant au moins la moitié, en poids, des mots de la question."""
        self._ensure_fresh()
        if not self.docs:
            return []
        average = sum(self._lengths) / len(self.docs) or 1
        scores: dict[int, float] = defaultdict(float)
        covered: dict[int, float] = defaultdict(float)
        total = 0.0
        asked = {stem(w) for w in tokenize(question)}
        added = {stem(w) for w in tokenize(legal_terms(question))} - asked
        for word in asked | added:
            idf = self.rarity(word) * (_ADDED_WEIGHT if word in added else 1)
            # Un mot absent de la base (anglais, langage courant) ne compte pas s'il est traduit.
            if word in asked and (word in self._postings or not added):
                total += idf
            for i, n in self._postings.get(word, []):
                norm = _K1 * (1 - _B + _B * self._lengths[i] / average)
                scores[i] += idf * n * (_K1 + 1) / (n + norm)
                covered[i] += idf
        kept = [
            i
            for i in scores
            if covered[i] >= total * (_MIN_COVERED_WITH_ADDED if added else _MIN_COVERED)
            and (not segments or self.docs[i].metadata.get("segment") in segments)
        ]
        kept.sort(key=lambda i: scores[i], reverse=True)
        return [self.docs[i] for i in kept[:k]]

    def rarity(self, stem_: str) -> float:
        """Poids d'une racine de mot : plus elle est rare dans la base, plus elle compte."""
        self._ensure_fresh()
        n = len(self._postings.get(stem_, []))
        return math.log(1 + (len(self.docs) - n + 0.5) / (n + 0.5))

    def passage_of(self, chunk: Document) -> Document | None:
        """Article auquel appartient un extrait de la base ; None pour un sommaire ou des visas."""
        self._ensure_fresh()
        found = self._passages.get(_chunk_key(chunk))
        return found[0] if found else None

    def article(self, document: str, wanted: str) -> Document | None:
        """Article désigné par un morceau du nom de fichier et « 12 » ou « 12 p. 41 ».

        « p. 4 » désigne l'article dont le numéro est illisible à cette page.
        """
        self._ensure_fresh()
        number, _, page = wanted.partition("p. ")
        return next(
            (
                d
                for d in self.docs
                if d.metadata.get("article", "") == number.strip()
                and (not page or d.metadata.get("page") == int(page))
                and names_document(document, d.metadata.get("source", ""))
            ),
            None,
        )

    def whole_article(self, doc: Document) -> str:
        key, passage = doc.metadata["position"]
        return self._texts[key].whole_article(passage)


def _document_key(doc: Document) -> tuple | None:
    meta = doc.metadata
    if "chunk_id" not in meta:
        return None
    return (meta.get("source"), meta.get("sha256"), meta.get("segment"))


def _chunk_key(doc: Document) -> tuple:
    meta = doc.metadata
    return (meta.get("source"), meta.get("segment"), meta.get("chunk_id"), doc.page_content)
