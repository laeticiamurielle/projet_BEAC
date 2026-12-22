"""Ingestion : chargement, nettoyage, découpage (chunking) et indexation des documents."""

import re
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.vectorstores import VectorStore
from langchain_text_splitters import RecursiveCharacterTextSplitter

SUPPORTED = {".pdf", ".txt", ".md", ".html", ".htm"}


def is_document(path: Path) -> bool:
    """Fichier à indexer. Les README décrivent les dossiers : ce ne sont pas des sources."""
    return path.is_file() and path.suffix.lower() in SUPPORTED and path.stem.lower() != "readme"


def clean_text(text: str) -> str:
    text = text.replace(" ", " ")
    text = re.sub(r"-\n(\w)", r"\1", text)  # mots coupés en fin de ligne
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def detect_lang(text: str) -> str:
    """Heuristique simple FR/EN sur les mots-outils."""
    sample = text[:3000].lower()
    fr = sum(sample.count(w) for w in (" le ", " la ", " les ", " des ", " est ", " et "))
    en = sum(sample.count(w) for w in (" the ", " and ", " is ", " of ", " to "))
    return "en" if en > fr else "fr"


def parse_bytes(data: bytes, kind: str, metadata: dict) -> list[Document]:
    """Extrait le texte d'un contenu brut. kind : 'pdf', 'html' ou 'text'."""
    if kind == "pdf":
        import io

        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return [
            Document(
                page_content=clean_text(page.extract_text() or ""),
                metadata={**metadata, "page": i + 1},
            )
            for i, page in enumerate(reader.pages)
        ]
    raw = data.decode("utf-8", errors="ignore")
    if kind == "html":
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(raw, "html.parser")
        for tag in soup(["script", "style", "nav", "header", "footer", "form"]):
            tag.decompose()
        raw = soup.get_text("\n")
    return [Document(page_content=clean_text(raw), metadata=dict(metadata))]


def kind_from_suffix(suffix: str) -> str:
    suffix = suffix.lower()
    if suffix == ".pdf":
        return "pdf"
    if suffix in {".html", ".htm"}:
        return "html"
    return "text"


def load_file(path: Path) -> list[Document]:
    meta = {"source": path.name, "title": path.stem.replace("_", " ")}
    return parse_bytes(path.read_bytes(), kind_from_suffix(path.suffix), meta)


def load_directory(source: Path) -> list[Document]:
    docs: list[Document] = []
    for path in sorted(source.rglob("*")):
        if is_document(path):
            docs.extend(load_file(path))
    return [d for d in docs if d.page_content]


def split_documents(docs: list[Document], chunk_size: int, chunk_overlap: int) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\nArticle ", "\n", ". ", " "],
    )
    chunks = splitter.split_documents(docs)
    for i, c in enumerate(chunks):
        c.metadata.setdefault("lang", detect_lang(c.page_content))
        c.metadata["chunk_id"] = i
    return chunks


def index_chunks(store: VectorStore, chunks: list[Document], e5_prefix: bool = False) -> int:
    if e5_prefix:
        for c in chunks:
            c.page_content = f"passage: {c.page_content}"
    store.add_documents(chunks)
    return len(chunks)
