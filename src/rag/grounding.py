"""Contrôle des réponses : chaque phrase doit être confirmée par un passage officiel.

Un petit modèle invente volontiers un numéro de règlement ou attribue un texte à la mauvaise
institution. On vérifie donc que chaque nombre et chaque sigle de la réponse figure dans les
extraits fournis ou dans la question. On vérifie ensuite chaque phrase : ses mots doivent se
trouver ensemble dans une même phrase du texte, sinon la réponse est refusée. Le modèle ne peut
donc pas associer le délai d'un alinéa au sujet d'un autre.
"""

import re
from collections.abc import Callable

from src.rag.lexical import expand_acronyms, stem, tokenize
from src.rag.segments import normalize
from src.rag.vocabulary import legal_terms

_NUMBER = re.compile(r"\d+(?:[ \u00a0\u202f.]\d{3})*(?!\d)")
_ACRONYM = re.compile(r"\b[A-Z]{3,}\b")
_LIST_MARKER = re.compile(r"^\s*\d+[.)]\s", re.M)
_ARTICLE_LABEL = re.compile(
    r"^\W*(?:Article|ARTICLE|Art\.)\s+(?P<number>[\w$°]+(?:-\d+)?)"
    r"(?:\s+(?:bis|ter|quater))?(?:\s*\(nouveau\))?[\s.:,;—–-]*"
)
_CITED_ARTICLE = re.compile(
    r"^\W*(?:Selon|D['’]après|Conformément à|En vertu de) l['’]article (?P<number>\d+(?:-\d+)?)\b"
    r"[^,]{0,150},\s*"
)
_BRACKETS = re.compile(r"\s*\[([^\]]*)\]")
_ALWAYS_ALLOWED = {"CEMAC", "FCFA", "CFA", "XAF", "PIN", "SMS"}


def _numbers(text: str) -> set[str]:
    """Nombres sans séparateur de milliers ni zéro initial : « 25 000 » -> « 25000 »."""
    found = set()
    for match in _NUMBER.finditer(text):
        found.add(re.sub(r"\D", "", match.group()).lstrip("0") or "0")
        # « 13 000 » peut aussi être deux nombres voisins dans un tableau.
        found.update(part.lstrip("0") or "0" for part in re.findall(r"\d+", match.group()))
    return found


def unsupported_facts(answer: str, evidence: str) -> list[str]:
    """Nombres et sigles de la réponse absents de `evidence` (extraits et question)."""
    allowed_numbers = _numbers(evidence)
    allowed_words = set(normalize(evidence).split())
    facts = _LIST_MARKER.sub("", answer)
    numbers = {
        m.group()
        for m in _NUMBER.finditer(facts)
        if (re.sub(r"\D", "", m.group()).lstrip("0") or "0") not in allowed_numbers
    }
    acronyms = {
        a
        for a in _ACRONYM.findall(facts)
        if a not in _ALWAYS_ALLOWED and a.lower() not in allowed_words
    }
    return sorted(numbers | acronyms)


# Tournures de rédaction, sans contenu à vérifier.
_NEUTRAL = set(
    tokenize(
        "selon article texte officiel contexte extrait signifie indique precise "
        "prevoit stipule donc ainsi aussi egalement cela dire doit doivent peut peuvent faut "
        "avez etes sera seront ete etre avoir suivant suivante voici cas"
    )
)
_CLAIM_END = re.compile(r"(?<=[.!?])\s+(?=[A-ZÀÂÉÈÊÎÔ*\-•])|\n+")
_PART_END = re.compile(r"(?<=[.;])\s+|\n(?=[ \t]*(?:[a-z]\)|\d{1,2}[.)°]|[-–•]))")
_TEXT_NAMES = {stem(w) for w in tokenize("reglement instruction convention traite acte code")}
_MIN_SUPPORT = 0.7  # part des mots d'une phrase, en poids, à retrouver dans une phrase du texte
_MIN_WHOLE_SUPPORT = 0.9  # idem, dans l'article entier


def _stems(text: str) -> set[str]:
    return {stem(w) for w in tokenize(text) if w not in _NEUTRAL and (len(w) > 1 or w.isdigit())}


class Verifier:
    """Rattache chaque phrase d'une réponse au passage qui la confirme."""

    def __init__(self, question: str, passages: list[str], weight: Callable[[str], float]) -> None:
        self._question = _stems(expand_acronyms(question))
        self._legal = _stems(legal_terms(question))
        self._weight = weight
        self._passages = [_stems(p) for p in passages]
        self._articles = {m["number"] for p in passages if (m := _ARTICLE_LABEL.match(p))}
        self._parts = []  # (rang, mots de la phrase, mots de l'intitulé, parle du texte)
        for rank, passage in enumerate(passages):
            opening, _, _ = passage.partition("\n")
            title = _stems(opening) if len(opening) < 120 else set()
            for part in _PART_END.split(passage):
                about_text = "present" in normalize(part).split()[:4]
                self._parts.append((rank, _stems(part), title, about_text))

    def _share(self, words: set[str], found: set[str]) -> float:
        total = sum(self._weight(w) for w in words)
        return sum(self._weight(w) for w in words & found) / total if total else 0.0

    def source_of(self, claim: str) -> int | None:
        """Rang du passage dont une phrase confirme celle-ci."""
        claim = _BRACKETS.sub("", claim)
        cited = _CITED_ARTICLE.match(claim)
        if cited and cited["number"] in self._articles:
            claim = claim[cited.end() :]  # « Selon l'article 12 du Code…, » : article bien fourni
        words = _stems(claim)
        if not words:
            return None
        numbers = {w for w in words if w.isdigit()}
        best, source = _MIN_SUPPORT, None
        for rank, part, title, about_text in self._parts:
            # « Le présent règlement a pour objet… » ne dit rien de l'institution elle-même.
            if about_text and not words & _TEXT_NAMES:
                continue
            if not numbers <= part | title:
                continue
            # Un délai ou un montant doit porter, dans le texte, sur l'objet de la question.
            if numbers and not (words & self._question) <= part | title:
                continue
            share = self._share(words, part | title)
            if share > best:
                best, source = share, rank
        speaks_of_text = any(about for _, _, _, about in self._parts)
        if source is None and not numbers and not speaks_of_text:
            # Une phrase peut résumer plusieurs points d'une liste : on compare à tout l'article.
            shares = [self._share(words, found) for found in self._passages]
            if shares and max(shares) >= _MIN_WHOLE_SUPPORT:
                source = shares.index(max(shares))
        return source

    def closeness(self, passage: str, answer: str) -> float:
        """Proximité d'un passage avec la question et avec ce que le modèle en a retenu."""
        return self.coverage(passage) + self._share(_stems(answer), _stems(passage))

    def coverage(self, passage: str) -> float:
        """Part des mots de la question présents dans un passage, traduits si besoin."""
        found = _stems(passage)
        return max(self._share(self._question, found), self._share(self._legal, found))

    def with_sources(self, answer: str) -> tuple[str, set[int]]:
        """Réponse où chaque phrase porte le numéro de sa source, et rangs de ces sources.

        Une seule phrase non confirmée et la réponse est refusée (texte vide) : en retirer une
        partie pourrait supprimer la règle et ne laisser que l'exception.
        """
        kept, used = [], set()
        for claim in _CLAIM_END.split(answer):
            claim = _BRACKETS.sub("", claim).strip()
            if not _stems(claim):
                continue
            source = self.source_of(claim)
            if source is None:
                return "", set()
            used.add(source)
            kept.append(f"{claim} [{source + 1}]")
        return "\n".join(kept), used

    def quote(self, passage: str, max_chars: int = 1500) -> str:
        """Passage à citer : l'article entier s'il est court, sinon les phrases qui répondent."""
        text = _ARTICLE_LABEL.sub("", passage).strip()
        title, _, rest = text.partition("\n")
        if rest and len(title) < 90 and not re.search(r"[.;:,]\s*$", title) and rest[0].isupper():
            text = rest  # intitulé de l'article, déjà visible dans la source
        if len(text) <= max_chars:
            return re.sub(r"\s+", " ", text)
        ends = [0, *(m.end() for m in _PART_END.finditer(text)), len(text)]
        parts = [text[a:b] for a, b in zip(ends, ends[1:], strict=False) if text[a:b].strip()]
        wanted = self._question | self._legal
        weights = [sum(self._weight(w) for w in wanted & _stems(part)) for part in parts]
        first = weights.index(max(weights))
        last, size = first, len(parts[first])
        while last + 1 < len(parts) and size + len(parts[last + 1]) <= max_chars:
            last += 1
            size += len(parts[last])
        while first and size + len(parts[first - 1]) <= max_chars:
            first -= 1
            size += len(parts[first])
        chosen = re.sub(r"\s+", " ", "".join(parts[first : last + 1])).strip()
        if len(chosen) > max_chars:
            chosen = chosen[:max_chars].rsplit(" ", 1)[0] + " […]"
        elif last + 1 < len(parts):
            chosen += " […]"
        return f"[…] {chosen}" if first else chosen
