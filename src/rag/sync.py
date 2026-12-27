"""Synchronisation incrémentale de l'index.

Pour chaque source (fichier local de data/raw ou URL de data/sources.yaml) :
  - on calcule l'empreinte SHA-256 du contenu ;
  - nouvelle source  -> indexée ;
  - source modifiée (contenu ou segment) -> anciens chunks supprimés, nouvelle version indexée ;
  - source disparue  -> chunks supprimés ;
  - source inchangée -> rien.
L'état est conservé dans un manifeste JSON (source -> empreinte, ids des chunks, date), enregistré
après chaque document : une synchronisation interrompue reprend où elle s'était arrêtée. Un
document déplacé ou reclassé garde ses vecteurs, qui ne sont pas recalculés.
"""

import hashlib
import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from langchain_core.vectorstores import VectorStore

from src.rag.ingest import is_document, kind_from_suffix, parse_bytes, split_documents
from src.rag.segments import (
    TRANSVERSAL,
    segment_from_folder,
    segment_from_name,
    segment_from_path,
)
from src.rag.vectorstore import add_chunks, stored_vectors
from src.rag.web import FetchedDoc

BATCH = 64  # extraits indexés à la fois
MIN_PDF_CHUNKS = 3  # en dessous, un PDF est signalé comme illisible

# (rang du document, nombre de documents, clé, extraits faits, extraits à faire)
Progress = Callable[[int, int, str, int, int], None]


@dataclass
class RawSource:
    key: str  # identifiant stable : chemin relatif ou URL
    data: bytes
    kind: str
    metadata: dict


@dataclass
class SyncReport:
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    unchanged: int = 0
    errors: list[str] = field(default_factory=list)
    by_segment: dict[str, list[str]] = field(default_factory=dict)  # segment -> sources indexées
    chunks: dict[str, int] = field(default_factory=dict)  # source -> nombre d'extraits indexés

    def unreadable(self) -> list[str]:
        """PDF dont presque aucun texte n'a été extrait : sans doute des pages scannées."""
        return [
            key
            for key, n in self.chunks.items()
            if key.lower().endswith(".pdf") and n < MIN_PDF_CHUNKS
        ]

    def summary(self) -> str:
        return (
            f"{len(self.added)} ajoutée(s), {len(self.updated)} mise(s) à jour, "
            f"{len(self.removed)} supprimée(s), {self.unchanged} inchangée(s), "
            f"{len(self.errors)} erreur(s)"
        )


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def local_sources(root: Path) -> list[RawSource]:
    """Fichiers de data/raw, rattachés à leur segment.

    Un même document présent en vrac et dans un dossier de segment n'est gardé que dans le
    dossier : sinon ses extraits occuperaient plusieurs places parmi les résultats.
    """
    out = []
    if not root.exists():
        return out
    for path in sorted(root.rglob("*")):
        if is_document(path):
            key = path.relative_to(root).as_posix()
            out.append(
                RawSource(
                    key=key,
                    data=path.read_bytes(),
                    kind=kind_from_suffix(path.suffix),
                    metadata={
                        "source": path.name,
                        "title": path.stem.replace("_", " "),
                        "segment": segment_from_path(key),
                    },
                )
            )
    return _without_copies(out)


def _without_copies(sources: list[RawSource]) -> list[RawSource]:
    filed = {sha256(s.data) for s in sources if segment_from_folder(s.key)}
    seen: set[tuple[str, str]] = set()
    kept = []
    for s in sources:
        digest = sha256(s.data)
        if digest in filed and not segment_from_folder(s.key):
            continue
        if (digest, s.metadata["segment"]) in seen:
            continue
        seen.add((digest, s.metadata["segment"]))
        kept.append(s)
    return kept


def web_sources(docs: list[FetchedDoc]) -> list[RawSource]:
    return [
        RawSource(
            key=d.url,
            data=d.data,
            kind=d.kind,
            metadata={
                "source": d.url,
                "url": d.url,
                "title": d.title,
                "segment": d.segment
                or segment_from_name(f"{d.title} {d.institution or ''}")
                or TRANSVERSAL,
                **({"institution": d.institution} if d.institution else {}),
            },
        )
        for d in docs
    ]


class Manifest:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.entries: dict[str, dict] = {}
        if path.exists():
            self.entries = json.loads(path.read_text(encoding="utf-8"))

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Écriture puis remplacement : une coupure ne laisse jamais un manifeste à moitié écrit.
        tmp = self.path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(self.entries, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)


def _chunk_ids(key: str, version: str, n: int) -> list[str]:
    base = hashlib.sha1(key.encode()).hexdigest()[:16]
    return [f"{base}-{version[:12]}-{i}" for i in range(n)]


def sync(
    store: VectorStore,
    sources: list[RawSource],
    manifest: Manifest,
    chunk_size: int,
    chunk_overlap: int,
    e5_prefix: bool = False,
    prune_keys: set[str] | None = None,
    progress: Progress | None = None,
) -> SyncReport:
    """Met l'index à jour.

    prune_keys : clés connues du manifeste qu'on a le droit de supprimer si elles sont absentes
    de `sources`. Par défaut, toutes. Permet par ex. de ne pas effacer une page web dont le
    téléchargement a échoué temporairement.
    """
    report = SyncReport()
    now = datetime.now(UTC).isoformat(timespec="seconds")
    seen: set[str] = set()

    for rank, src in enumerate(sources, 1):
        seen.add(src.key)
        digest = sha256(src.data)
        previous = manifest.entries.get(src.key)
        segment = src.metadata.get("segment", TRANSVERSAL)
        if previous and previous["sha256"] == digest and previous.get("segment") == segment:
            report.unchanged += 1
            continue
        try:
            docs = parse_bytes(src.data, src.kind, {**src.metadata, "updated_at": now})
            docs = [d for d in docs if d.page_content]
            chunks = split_documents(docs, chunk_size, chunk_overlap)
        except Exception as exc:
            report.errors.append(f"{src.key} : {exc}")
            continue
        for c in chunks:
            c.metadata["sha256"] = digest[:12]
            if e5_prefix:
                c.page_content = f"passage: {c.page_content}"
        # Le segment entre dans l'identifiant : reclasser un document crée de nouveaux ids, que
        # la suppression de l'ancienne version ci-dessous n'efface donc pas.
        ids = _chunk_ids(src.key, sha256(f"{digest}|{segment}".encode()), len(chunks))

        # Ajout de la nouvelle version AVANT suppression de l'ancienne : pas de trou.
        same_content = [
            i for e in manifest.entries.values() if e["sha256"] == digest for i in e["ids"]
        ]
        for start in range(0, len(chunks), BATCH):
            part = slice(start, start + BATCH)
            # Vecteurs déjà là : reprise après coupure, ou même document à un autre endroit.
            known = stored_vectors(store, ids[part] + same_content[part])
            add_chunks(store, chunks[part], ids[part], known)
            if progress:
                done = min(start + BATCH, len(chunks))
                progress(rank, len(sources), src.key, done, len(chunks))
        if previous and previous.get("ids"):
            store.delete(ids=previous["ids"])
            report.updated.append(src.key)
        else:
            report.added.append(src.key)
        manifest.entries[src.key] = {
            "sha256": digest,
            "segment": segment,
            "ids": ids,
            "indexed_at": now,
        }
        manifest.save()

    candidates = set(manifest.entries) if prune_keys is None else prune_keys
    for key in sorted(candidates - seen):
        entry = manifest.entries.pop(key, None)
        if entry and entry.get("ids"):
            store.delete(ids=entry["ids"])
        report.removed.append(key)

    for key, entry in sorted(manifest.entries.items()):
        report.by_segment.setdefault(entry.get("segment", TRANSVERSAL), []).append(key)
        report.chunks[key] = len(entry.get("ids", []))

    manifest.save()
    return report


def _is_url(key: str) -> bool:
    return key.startswith(("http://", "https://"))


def run_full_sync(
    store: VectorStore,
    raw_dir: Path,
    sources_file: Path | None,
    manifest_path: Path,
    chunk_size: int,
    chunk_overlap: int,
    e5_prefix: bool = False,
    fetch=None,
    progress: Progress | None = None,
) -> SyncReport:
    """Synchronise fichiers locaux + liste blanche d'URL.

    sources_file=None : mode local uniquement, les entrées web du manifeste sont conservées.
    """
    from src.rag.web import collect, http_fetch, load_sources

    manifest = Manifest(manifest_path)
    if sources_file is None:
        fetched, errors = [], []
    else:
        web_list, domains = load_sources(sources_file)
        fetched, errors = collect(web_list, domains, fetch or http_fetch)

    # Suppression des sources disparues : toujours pour les fichiers locaux ; pour les URL,
    # seulement si toute la collecte web a réussi (une panne réseau ou un site
    # temporairement indisponible ne doit pas vider l'index).
    prune = {k for k in manifest.entries if not _is_url(k)}
    if sources_file is not None and not errors:
        prune |= {k for k in manifest.entries if _is_url(k)}

    report = sync(
        store,
        local_sources(raw_dir) + web_sources(fetched),
        manifest,
        chunk_size,
        chunk_overlap,
        e5_prefix=e5_prefix,
        prune_keys=prune,
        progress=progress,
    )
    report.errors = errors + report.errors
    return report
