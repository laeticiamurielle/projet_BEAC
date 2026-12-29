"""Reconstitue, à partir des extraits de l'index, le texte continu d'un document et ses articles.

L'index contient des morceaux de 900 caractères. Pour répondre et citer, il faut l'article entier
et sa référence exacte : ils sont retrouvés ici, sans réindexer.
"""

import re
from bisect import bisect_right
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass

_HEADER = re.compile(
    r"^[^\w\n]{0,4}(?:\d{1,3}[ \t]+)?(?:Article|ARTICLE|Art\.)[ \t]+"
    r"(?!\d+[ \t]+(?:du|de|des|et|ou|à|ci)\b)"
    r"(?P<label>premier|\d{1,4}(?:er)?(?:-\d{1,3})?(?:[ \t](?:bis|ter|quater))?(?=[\s.:,;—–(-]|$)"
    r"|\d{0,3}[^\s\w.:,;(-]{1,2}\d{0,2}(?=[\s.:-])|[A-Z]{1,2}(?=[\s.:-]))",
    re.M,
)
_SENTENCE = re.compile(r"[.;:!?][ \t]*\n|\.[ \t]+(?=[A-ZÀÉÈÊÎÔ])|\n\n")
_MAX_LIST = 6000  # longueur parcourue pour trouver la fin d'une liste
_REPEATED = 10  # une ligne présente autant de fois est un pied de page
_MIN_OVERLAP = 12  # en dessous, une ressemblance entre deux extraits est un hasard


_LEADERS = re.compile(r"\.{6,}")  # « Article 12 ........ 41 » : ligne de sommaire
# Titre du chapitre suivant, collé à la fin d'un article.
_NEXT_TITLE = re.compile(
    r"\n\W{0,3}(?:TITRE|CHAPITRE|SECTION|Titre|Chapitre|Section|PARTIE|LIVRE)[ \t]+[\dIVXLivxl]+\b"
    r"[^\n]{0,120}(?:\n[^a-z\n]{3,})*\s*$"
)
_MIN_ARTICLES = 3  # à partir de là, le document est un texte réglementaire


_HEADING = re.compile(
    r"^(?:R[EÈ]GLEMENT|INSTRUCTION|D[EÉ]CISION)[ \t]+[A-Z]{4,}[ \t]+[A-Z]-?\d{4}/\d+\b.*"
    r"(?:\n[^a-z\n]{4,})*",
    re.M,
)


@dataclass(frozen=True)
class Passage:
    text: str
    page: int | None
    article: str | None  # « 12 », « 13-1 » ; None si absent ou mal lu
    complete: bool  # True si le texte est l'article entier
    start: int  # position dans le document
    end: int


@dataclass(frozen=True)
class _Article:
    start: int
    end: int
    label: str | None


def _number(label: str) -> int | None:
    if label.startswith("premier"):
        return 1
    digits = re.match(r"\d+", label)
    return int(digits.group()) if digits else None


class DocumentText:
    """Texte d'un document : extraits successifs (texte, page), sans leurs parties communes."""

    def __init__(self, chunks: list[tuple[str, int | None]], max_chars: int = 2400) -> None:
        self._starts: list[int] = []
        self._pages: list[int | None] = []
        parts: list[str] = []
        chunks = _without_page_marks(chunks)
        size, previous = 0, ""
        for i, (text, page) in enumerate(chunks):
            # Le découpage ne recouvre deux extraits qu'à l'intérieur d'une page.
            common = _overlap(previous, text) if i and page == self._pages[-1] else 0
            if i and not common:
                parts.append("\n")
                size += 1
            self._starts.append(size - common)
            self._pages.append(page)
            parts.append(text[common:])
            size += len(text) - common
            previous = text
        self.text = "".join(parts)
        self._articles = self._find_articles()
        self.passages = list(self._split(max_chars))
        self._passage_starts = [p.start for p in self.passages]

    def passages_of(self, chunk: int) -> list[Passage]:
        """Passages que recouvre un extrait, le mieux couvert en premier."""
        start = self._starts[chunk]
        end = self._starts[chunk + 1] if chunk + 1 < len(self._starts) else len(self.text)
        first = max(bisect_right(self._passage_starts, start) - 1, 0)
        found = []
        for passage in self.passages[first:]:
            if passage.start >= end:
                break
            if passage.end > start:
                found.append(passage)
        return sorted(found, key=lambda p: max(p.start, start) - min(p.end, end))

    def whole_article(self, passage: Passage) -> str:
        """Article entier, même très long (pour y chercher une liste complète)."""
        for article in self._articles:
            if article.start <= passage.start < article.end:
                return self.text[article.start : article.end]
        return self.text[passage.start : passage.end + _MAX_LIST]

    def _find_articles(self) -> list[_Article]:
        headers = list(_HEADER.finditer(self.text))
        if len(headers) < _MIN_ARTICLES:
            return []
        numbers = [_number(h["label"]) for h in headers]
        found = []
        for i, header in enumerate(headers):
            n = numbers[i]
            before = numbers[i - 1] if i else None
            after = numbers[i + 1] if i + 1 < len(headers) else None
            # Un scan peut transformer « 11 » en « 1 ». Un numéro n'est cité que s'il suit le
            # précédent ou précède le suivant : mieux vaut aucun numéro qu'un numéro faux.
            follows = n is not None and (
                (before is not None and n - before in (0, 1))
                or (after is not None and after - n in (0, 1))
            )
            end = headers[i + 1].start() if i + 1 < len(headers) else len(self.text)
            title = _NEXT_TITLE.search(self.text, header.start(), end)
            if title:
                end = title.start()
            found.append(
                _Article(header.start(), end, header["label"].rstrip("°*") if follows else None)
            )
        return found

    def _split(self, max_chars: int) -> Iterator[Passage]:
        """Découpe le document en articles. Un article trop long est coupé en fin de phrase.

        Le préambule (visas) et le sommaire ne répondent à aucune question : ils sont écartés.
        """
        if not self._articles:
            yield from self._windows(0, len(self.text), max_chars // 2, None)
        for article in self._articles:
            if _LEADERS.search(self.text, article.start, article.start + 400):
                continue
            if article.end - article.start <= max_chars:
                yield self._passage(article.start, article.end, article.label, True)
            else:
                yield from self._windows(article.start, article.end, max_chars, article.label)

    def _windows(
        self, start: int, limit: int, max_chars: int, label: str | None
    ) -> Iterator[Passage]:
        while start < limit:
            end = min(start + max_chars, limit)
            if end < limit:
                ends = [m.end() for m in _SENTENCE.finditer(self.text, start, end)]
                if ends and ends[-1] - start > max_chars // 2:
                    end = ends[-1]
            if self.text[start:end].strip():
                yield self._passage(start, end, label, False)
            start = end

    def _passage(self, start: int, end: int, label: str | None, complete: bool) -> Passage:
        page = self._pages[bisect_right(self._starts, start) - 1]
        return Passage(self.text[start:end].strip(), page, label, complete, start, end)


def _without_page_marks(chunks: list[tuple[str, int | None]]) -> list[tuple[str, int | None]]:
    """Retire les numéros de page et les pieds de page, qui coupent les phrases."""

    def shape(line: str) -> str:
        return re.sub(r"\d+", "0", line.strip())

    seen = Counter(shape(line) for text, _ in chunks for line in text.split("\n"))
    cleaned = []
    for text, page in chunks:
        lines = []
        for line in text.split("\n"):
            number = re.match(r"\W*(\d{1,3})(?:\W*$|(?=[ \t]))", line)
            at_margin = number and page and abs(int(number[1]) - page) <= 1
            if len(line) > 15 and seen[shape(line)] >= _REPEATED:
                continue
            if at_margin and (number.end() == len(line) or line.startswith("- ")):
                line = line[number.end() :].strip()
                if not line:
                    continue
            lines.append(line)
        cleaned.append(("\n".join(lines), page))
    return cleaned


def _overlap(first: str, second: str) -> int:
    for size in range(min(len(first), len(second), 400), _MIN_OVERLAP - 1, -1):
        if first.endswith(second[:size]):
            return size
    return 0


def official_heading(beginning: str, acronyms: set[str]) -> str | None:
    """« REGLEMENT COBAC R-2020/04 RELATIF AU… » -> « Règlement COBAC R-2020/04 relatif au… »."""
    match = _HEADING.search(beginning)
    if not match:
        return None
    words = re.sub(r"\s+", " ", match.group()).strip().split(" ")
    heading = " ".join(
        w if re.search(r"\d", w) or w.strip(",.;").lower() in acronyms else w.lower() for w in words
    )
    heading = heading.replace("reglement", "règlement")
    return heading[0].upper() + heading[1:]
