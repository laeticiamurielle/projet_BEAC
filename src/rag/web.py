"""Collecte de documents en ligne depuis une LISTE BLANCHE d'URL validées.

Pas de recherche web libre : seules les URL déclarées dans data/sources.yaml (et, si demandé,
les PDF liés depuis ces pages sur les mêmes domaines) sont téléchargées et indexées.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin, urlparse

import yaml

from src.rag.segments import LABELS

USER_AGENT = "assistant-vocal-cemac/0.1 (education financiere)"
MAX_BYTES = 30 * 1024 * 1024


@dataclass
class WebSource:
    url: str
    title: str | None = None
    institution: str | None = None
    segment: str | None = None  # sinon déduit du titre et de l'institution
    follow_pdfs: bool = False  # indexer aussi les PDF liés depuis la page
    max_pdfs: int = 30


@dataclass
class FetchedDoc:
    url: str
    data: bytes
    kind: str  # 'pdf' | 'html' | 'text'
    title: str
    institution: str | None = None
    segment: str | None = None
    extra: dict = field(default_factory=dict)


# (url) -> (contenu, content-type). Injectable pour les tests.
Fetcher = Callable[[str], tuple[bytes, str]]


def http_fetch(url: str) -> tuple[bytes, str]:
    import httpx

    with httpx.Client(
        follow_redirects=True, timeout=30, headers={"User-Agent": USER_AGENT}
    ) as client:
        r = client.get(url)
        r.raise_for_status()
        if len(r.content) > MAX_BYTES:
            raise ValueError(f"Document trop volumineux : {url}")
        return r.content, r.headers.get("content-type", "")


def load_sources(path: Path) -> tuple[list[WebSource], set[str]]:
    """Lit data/sources.yaml -> (sources, domaines autorisés)."""
    if not path.exists():
        return [], set()
    cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    sources = [WebSource(**s) for s in cfg.get("sources", []) or []]
    for s in sources:
        if s.segment and s.segment not in LABELS:
            raise ValueError(f"Segment inconnu pour {s.url} : {s.segment}")
    domains = set(cfg.get("allowed_domains", []) or [])
    domains |= {urlparse(s.url).hostname or "" for s in sources}
    return sources, domains


def _kind(url: str, content_type: str) -> str:
    ct = content_type.lower()
    if "pdf" in ct or url.lower().endswith(".pdf"):
        return "pdf"
    if "html" in ct:
        return "html"
    return "text"


def _allowed(url: str, domains: set[str]) -> bool:
    host = urlparse(url).hostname or ""
    return any(host == d or host.endswith("." + d) for d in domains)


def _pdf_links(html: bytes, base_url: str) -> list[tuple[str, str]]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html.decode("utf-8", errors="ignore"), "html.parser")
    seen, links = set(), []
    for a in soup.find_all("a", href=True):
        href = urljoin(base_url, a["href"]).split("#")[0]
        if href.lower().endswith(".pdf") and href not in seen:
            seen.add(href)
            links.append((href, a.get_text(" ", strip=True)))
    return links


def collect(
    sources: list[WebSource], domains: set[str], fetch: Fetcher = http_fetch
) -> tuple[list[FetchedDoc], list[str]]:
    """Télécharge les sources. Renvoie (documents, erreurs). Une erreur n'arrête pas la collecte."""
    docs: list[FetchedDoc] = []
    errors: list[str] = []
    for src in sources:
        if not _allowed(src.url, domains):
            errors.append(f"Domaine non autorisé : {src.url}")
            continue
        try:
            data, ct = fetch(src.url)
        except Exception as exc:  # réseau, 404, etc.
            errors.append(f"{src.url} : {exc}")
            continue
        kind = _kind(src.url, ct)
        title = src.title or Path(urlparse(src.url).path).stem or src.url
        docs.append(FetchedDoc(src.url, data, kind, title, src.institution, src.segment))

        if src.follow_pdfs and kind == "html":
            for link, text in _pdf_links(data, src.url)[: src.max_pdfs]:
                if not _allowed(link, domains):
                    continue
                try:
                    pdf, pct = fetch(link)
                except Exception as exc:
                    errors.append(f"{link} : {exc}")
                    continue
                pdf_title = text or Path(urlparse(link).path).stem.replace("_", " ")
                docs.append(
                    FetchedDoc(link, pdf, _kind(link, pct), pdf_title, src.institution, src.segment)
                )
    return docs, errors
