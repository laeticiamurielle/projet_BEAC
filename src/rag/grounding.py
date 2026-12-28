"""Contrôle des réponses : rien de vérifiable ne doit manquer aux extraits.

Un petit modèle invente volontiers un numéro de règlement ou attribue un texte à la mauvaise
institution. On vérifie donc que chaque nombre et chaque sigle de la réponse figure dans les
extraits fournis ou dans la question. Le contrôle ne juge pas le sens des phrases.
"""

import re

from src.rag.segments import normalize

_NUMBER = re.compile(r"\d+(?:[ \u00a0\u202f.]\d{3})*(?!\d)")
_ACRONYM = re.compile(r"\b[A-Z]{3,}\b")
_LIST_MARKER = re.compile(r"^\s*\d+[.)]\s", re.M)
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


def drop_unknown_citations(answer: str, titles: list[str]) -> str:
    """Retire les sources entre crochets qui ne sont pas parmi les extraits fournis."""
    known = [normalize(t) for t in titles]

    def keep(match: re.Match[str]) -> str:
        cited = normalize(match.group(1))
        return match.group() if cited and any(t in cited or cited in t for t in known) else ""

    return _BRACKETS.sub(keep, answer).strip()


def quote(text: str, max_chars: int = 450) -> str:
    """Début d'un extrait, coupé à une fin de phrase si possible."""
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars]
    end = max(cut.rfind(". "), cut.rfind("; "))
    return cut[: end + 1] if end > max_chars // 3 else cut.rsplit(" ", 1)[0] + "…"
