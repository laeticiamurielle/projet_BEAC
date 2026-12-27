"""Synchronise l'index avec data/raw et la liste blanche d'URL (data/sources.yaml).

Usage :
  python scripts/sync.py                # incrémental : ajoute / met à jour / supprime
  python scripts/sync.py --reset        # reconstruit l'index depuis zéro
  python scripts/sync.py --local-only   # ignore les sources en ligne
  python scripts/sync.py --threads 2    # ménage le processeur (plus lent)

Interrompue, la synchronisation reprend où elle s'était arrêtée : relancer la même commande.

Code de sortie 1 si des erreurs ont eu lieu (utile pour un cron ou une CI).
"""

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import get_settings  # noqa: E402
from src.rag.embeddings import build_embeddings  # noqa: E402
from src.rag.segments import LABELS, TRANSVERSAL  # noqa: E402
from src.rag.sync import run_full_sync  # noqa: E402
from src.rag.vectorstore import build_vectorstore  # noqa: E402


def show_progress(rank: int, total: int, key: str, done: int, chunks: int) -> None:
    name = Path(key).name[:45]  # une ligne plus large que le terminal ne s'efface pas
    end = "\n" if done == chunks else ""
    print(f"\r[{rank}/{total}] {name} : {done}/{chunks} extraits", end=end, flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="Vide l'index avant de synchroniser")
    parser.add_argument("--local-only", action="store_true", help="Ignore data/sources.yaml")
    parser.add_argument("--threads", type=int, help="Nombre maximal de cœurs pour les embeddings")
    args = parser.parse_args()

    s = get_settings()
    if args.threads and s.embedding_provider == "huggingface":
        import torch

        torch.set_num_threads(args.threads)
    if args.reset and Path(s.chroma_dir).exists():
        shutil.rmtree(s.chroma_dir)

    store = build_vectorstore(s, build_embeddings(s))
    report = run_full_sync(
        store,
        raw_dir=Path(s.raw_dir),
        sources_file=None if args.local_only else Path(s.sources_file),
        manifest_path=Path(s.manifest_path),
        chunk_size=s.chunk_size,
        chunk_overlap=s.chunk_overlap,
        e5_prefix="e5" in s.embedding_model,
        progress=show_progress,
    )
    for label, keys in (("+", report.added), ("~", report.updated), ("-", report.removed)):
        for k in keys:
            print(f"  {label} {k}")
    for e in report.errors:
        print(f"  ! {e}", file=sys.stderr)
    print(report.summary())
    print("\nDocuments par segment :")
    for seg, label in LABELS.items():
        keys = report.by_segment.get(seg, [])
        extracts = sum(report.chunks[k] for k in keys)
        print(f"  {label['fr']} : {len(keys)} documents, {extracts} extraits")
    if unfiled := report.by_segment.get(TRANSVERSAL):
        print("\nTransversaux (consultés pour toutes les questions, à ranger si besoin) :")
        for k in unfiled:
            print(f"  - {k}")
    if unreadable := report.unreadable():
        print(
            "\nATTENTION, PDF presque sans texte lisible (pages scannées ?), donc inutilisables :"
        )
        for k in unreadable:
            print(f"  - {k} : {report.chunks[k]} extrait(s)")
    sys.exit(1 if report.errors else 0)


if __name__ == "__main__":
    main()
