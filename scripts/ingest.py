"""Indexe les documents de data/raw dans la base vectorielle.

Usage : python scripts/ingest.py --source data/raw [--reset]
"""

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import get_settings  # noqa: E402
from src.rag.embeddings import build_embeddings  # noqa: E402
from src.rag.ingest import index_chunks, load_directory, split_documents  # noqa: E402
from src.rag.vectorstore import build_vectorstore  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="data/raw")
    parser.add_argument("--reset", action="store_true", help="Vide la base avant d'indexer")
    args = parser.parse_args()

    settings = get_settings()
    if args.reset and Path(settings.chroma_dir).exists():
        shutil.rmtree(settings.chroma_dir)

    docs = load_directory(Path(args.source))
    if not docs:
        sys.exit(f"Aucun document trouvé dans {args.source}")
    chunks = split_documents(docs, settings.chunk_size, settings.chunk_overlap)
    store = build_vectorstore(settings, build_embeddings(settings))
    n = index_chunks(store, chunks, e5_prefix="e5" in settings.embedding_model)
    print(f"{len(docs)} pages/documents -> {n} chunks indexés dans {settings.chroma_dir}")


if __name__ == "__main__":
    main()
