"""Listes des textes officiels, recopiées telles quelles.

Un petit modèle résume une liste de 22 services en 3 lignes, ou en ajoute. Quand la question porte
exactement sur ce qu'une liste énumère, on la restitue donc sans passer par le modèle.
"""

import re
from dataclasses import dataclass

from src.rag.lexical import GLOSSARY, replace_aliases, tokenize
from src.rag.segments import normalize

MIN_ITEMS = 3

# « a) », « 1) », « 1. », « - » en début de ligne.
_MARKER = re.compile(r"^[ \t]*(?:[a-z]\)|\d{1,2}[.)](?!\d)|[-–•][_ \t])[ \t]*", re.M)
_SENTENCE_END = re.compile(r"\.\s*(?:\n|$)")
_ARTICLE = re.compile(r"\bArticle\s+(?:\d+|premier)\s*(?:er)?\s*[-–:.]*\s*")
# Mots d'une demande de liste, qui ne disent rien de son objet.
_ASKING = set(
    tokenize(
        "liste lister donne donner cite citer inclut incluent comprend comprennent compose "
        "composent contient contiennent fait partie signifie definition list which include "
        "includes mean means"
    )
)
# « X comprend : », « X sont : » énumèrent X ; « X doivent : » énumère autre chose.
_ENUMERATES = re.compile(
    r"\b(?:compren\w+|inclu\w+|sont|est|compos\w+|constitu\w+)(?:\s+(?:les|des|de|par)?\s*"
    r"(?:\w+\s+)?suivant\w*)?$"
)
_HEADING = re.compile(
    r"^(?:R[EÈ]GLEMENT|INSTRUCTION|D[EÉ]CISION)[ \t]+[A-Z]{4,}[ \t]+[A-Z]-?\d{4}/\d+\b.*"
    r"(?:\n[^a-z\n]{4,})*",
    re.M,
)


@dataclass
class OfficialList:
    intro: str
    items: list[str]


def _tidy(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    return re.sub(r"^[\s_]+|[\s;:.,|%*_]+$", "", text)


def is_open(text: str) -> bool:
    """Vrai si le texte s'arrête au milieu d'une liste."""
    markers = list(_MARKER.finditer(text))
    if not markers:
        return text.rstrip().endswith(":")
    introduced = markers[0].start() == 0 or ":" in text[: markers[0].start()]
    return introduced and not _SENTENCE_END.search(text, markers[-1].end())


def find_lists(text: str) -> list[OfficialList]:
    """Listes complètes : une phrase finissant par « : », puis des points jusqu'au point final."""
    found: list[OfficialList] = []
    markers = list(_MARKER.finditer(text))
    start = None  # premier point de la liste en cours
    for i, marker in enumerate(markers):
        before = text[markers[i - 1].end() if i else 0 : marker.start()]
        if re.search(r":\s*$", before):
            start = i
        if start is None:
            continue
        end = markers[i + 1].start() if i + 1 < len(markers) else len(text)
        stop = _SENTENCE_END.search(text, marker.end(), end)
        if not stop:
            continue
        ends = [m.start() for m in markers[start + 1 : i + 1]] + [stop.start()]
        items = [
            _tidy(text[m.end() : e]) for m, e in zip(markers[start : i + 1], ends, strict=True)
        ]
        head = text[: markers[start].start()]
        articles = list(_ARTICLE.finditer(head))
        sentences = [m.end() for m in _SENTENCE_END.finditer(head)]
        begin = max([0, *(a.end() for a in articles[-1:]), *sentences[-1:]])
        found.append(OfficialList(_tidy(head[begin:]), [item for item in items if item]))
        start = None
    return found


def _subject(question: str) -> set[str]:
    """Mots qui disent sur quoi porte la question, sigles développés."""
    subject: set[str] = set()
    for word in replace_aliases(set(tokenize(question))):
        subject.update(tokenize(GLOSSARY[word]) if word in GLOSSARY else [word])
    return subject - _ASKING


def matching_list(question: str, text: str) -> OfficialList | None:
    """Liste qui énumère exactement l'objet de la question : « objet… comprend : »."""
    subject = _subject(question)
    if len(subject) < 2:
        return None
    for candidate in find_lists(text):
        opening = set(tokenize(candidate.intro)[: len(subject)])
        if (
            len(candidate.items) >= MIN_ITEMS
            and opening == subject
            and _ENUMERATES.search(candidate.intro)
        ):
            return candidate
    return None


def official_heading(first_excerpt: str) -> str | None:
    """« REGLEMENT COBAC R-2020/04 RELATIF AU… » -> « Règlement COBAC R-2020/04 relatif au… »."""
    match = _HEADING.search(first_excerpt)
    if not match:
        return None
    words = re.sub(r"\s+", " ", match.group()).strip().split(" ")
    known = {*GLOSSARY, "cemac", "umac"}
    heading = " ".join(
        w if re.search(r"\d", w) or normalize(w) in known else w.lower() for w in words
    )
    heading = heading.replace("reglement", "règlement")
    return heading[0].upper() + heading[1:]
