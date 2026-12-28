"""Mesure l'effet de la segmentation sur les extraits trouvés, avec l'index réel.

Usage : python scripts/evaluer_segments.py     (après python scripts/sync.py)

Pour chaque question de data/evaluation_segments.yaml, compare la part des extraits issus du
segment attendu quand on cherche dans toute la base et quand on cherche par segment. Mesure la
recherche, pas la réponse rédigée par le LLM. Les questions sans segment ne servent qu'à
vérifier que l'orientation n'en invente pas.
"""

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import get_settings  # noqa: E402
from src.rag.chain import RagPipeline  # noqa: E402
from src.rag.embeddings import build_embeddings  # noqa: E402
from src.rag.segments import route_question  # noqa: E402
from src.rag.vectorstore import build_vectorstore  # noqa: E402


def share(hits, segment: str) -> float:
    """Part des extraits venant du segment attendu (0 si aucun extrait)."""
    return sum(d.metadata.get("segment") == segment for d, _ in hits) / len(hits) if hits else 0.0


def main() -> None:
    s = get_settings()
    rag = RagPipeline(
        build_vectorstore(s, build_embeddings(s)),
        llm=None,  # seule la recherche est mesurée
        top_k=s.rag_top_k,
        min_score=s.rag_min_similarity,
    )
    path = ROOT / "data" / "evaluation_segments.yaml"
    cases = yaml.safe_load(path.read_text(encoding="utf-8"))

    routed, before, after = 0, [], []
    print("Avant  Après  Question")
    for case in cases:
        question, expected = case["question"], case["segment"]
        segments = route_question(question)
        ok = segments == ([expected] if expected else [])
        routed += ok
        note = "" if ok else f"   [orientée vers : {', '.join(segments) or 'toute la base'}]"
        if expected is None:
            print(f"    -      -  {question}{note}")
            continue
        before.append(share(rag.retrieve(question), expected))
        after.append(share(rag.retrieve(question, segments), expected))
        print(f"{before[-1]:5.0%}  {after[-1]:5.0%}  {question}{note}")

    print(f"\nQuestions bien orientées : {routed}/{len(cases)}")
    print("Extraits issus du bon segment, en moyenne :")
    print(f"  avant (toute la base) : {sum(before) / len(before):.0%}")
    print(f"  après (par segment)   : {sum(after) / len(after):.0%}")


if __name__ == "__main__":
    main()
