from pathlib import Path

import pytest
import yaml
from langchain_core.documents import Document

from src.rag.chain import RagPipeline
from src.rag.embeddings import HashEmbeddings
from src.rag.llm import ExtractiveFakeLLM
from src.rag.segments import route_question, segment_from_path
from src.rag.sync import run_full_sync
from src.rag.vectorstore import MemoryStore

EVALUATION = Path(__file__).parents[1] / "data" / "evaluation_segments.yaml"


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        # Le dossier décide, quel que soit le nom du fichier ou du sous-dossier.
        ("banque_microfinance/texte.pdf", "banque_microfinance"),
        ("Banque et microfinance/CIP/instruction paiement.pdf", "banque_microfinance"),
        ("Marché financier/COSUMAF/texte.pdf", "marche_financier"),
        ("organisme de prévoyance sociale/texte.pdf", "prevoyance_sociale"),
        ("organisme de paiement/Etablissement de Paiement/x.pdf", "organismes_paiement"),
        ("SEGMENT ASSURANCE/x.pdf", "assurance"),
        ("SEGMENT BANCAIRE ET MICROFINANCE/x.pdf", "banque_microfinance"),
        ("SEGMENT DES ORGANISMES DE PREVOYANCE SOCIALE/x.pdf", "prevoyance_sociale"),
        ("SEGMENT DU MARCHER FINANCIER/FOND D'INVESTISSEMENT/x.pdf", "marche_financier"),
        ("SEGMENT ETABLISSEMENT DE PAIEMENT/x.pdf", "organismes_paiement"),
        ("transversal/CODE-CIMA-2019.pdf", "transversal"),
        # En vrac : le nom du fichier.
        ("CODE-CIMA-2019.pdf", "assurance"),
        ("Statut CRCA.txt", "assurance"),
        ("CIPRES-Traite-institutif-1993-revise-2014.pdf", "prevoyance_sociale"),
        ("LE-REGLEMENT-GENERAL-DE-LA-BVMAC.pdf", "marche_financier"),
        ("reglement_cobac_r-201901_relatif_a_lagrement.pdf", "organismes_paiement"),
        ("REGLEMENT-N-04-18-CEMAC-UMAC-COBAC-du.pdf", "organismes_paiement"),
        ("Instruction_du_GR_001_GR_2018-1.pdf", "organismes_paiement"),
        ("rglt cemac n02-03 syst paiements min.pdf", "organismes_paiement"),
        ("Instruction-N°001-GR-2021-sur-la-CIP_4.pdf", "banque_microfinance"),
        ("Convention portant creation de la COBAC.pdf", "banque_microfinance"),
        ("REGLEMENT-02-18-CEMAC-UMAC-CM_001.pdf", "banque_microfinance"),
        ("service_bancaire_minimum_garantie (1).pdf", "banque_microfinance"),
        ("traite-revise-de-la-CEMAC.pdf", "transversal"),
    ],
)
def test_segment_from_path(key, expected):
    assert segment_from_path(key) == expected


@pytest.mark.parametrize("case", yaml.safe_load(EVALUATION.read_text(encoding="utf-8")), ids=str)
def test_reference_questions_never_reach_a_wrong_segment(case):
    # Sans indice suffisant, chercher partout est permis ; se tromper de segment, non.
    allowed = [[], [case["segment"]]] if case["segment"] else [[]]
    assert route_question(case["question"]) in allowed


@pytest.mark.parametrize(
    "question",
    ["Qu'est-ce que ça change pour moi ?", "Qui peut m'assurer que mon argent est en lieu sûr ?"],
)
def test_ambiguous_words_do_not_pick_a_segment(question):
    assert route_question(question) == []


def test_question_can_target_two_segments():
    assert set(route_question("L'assurance de mon crédit bancaire est-elle obligatoire ?")) == {
        "assurance",
        "banque_microfinance",
    }


def test_short_follow_up_keeps_previous_segment():
    history = [("Quel est le rôle de la CIMA ?", "...")]
    assert route_question("et combien ça coûte ?", history) == ["assurance"]
    long_question = "Quels sont les pays membres de la communauté économique régionale ?"
    assert route_question(long_question, history) == []


def _doc(text: str, segment: str | None) -> Document:
    return Document(text, metadata={"title": text, **({"segment": segment} if segment else {})})


def _pipeline(*docs: Document) -> RagPipeline:
    store = MemoryStore(embedding=HashEmbeddings())
    store.add_documents(list(docs))
    return RagPipeline(store, ExtractiveFakeLLM(messages=iter([])), min_score=0.0)


def test_retrieve_excludes_other_segments_but_keeps_transversal():
    rag = _pipeline(
        _doc("délai de réclamation", "banque_microfinance"),
        _doc("délai de déclaration", "assurance"),
        _doc("délai régional", "transversal"),
    )
    found = {d.metadata["segment"] for d, _ in rag.retrieve("délai de réclamation", ["assurance"])}
    assert found == {"assurance", "transversal"}


def test_transversal_documents_do_not_crowd_out_the_segment():
    rag = _pipeline(
        *[_doc(f"délai de réclamation {i}", "transversal") for i in range(6)],
        *[_doc(f"article {i} sans rapport", "assurance") for i in range(6)],
    )
    found = [d.metadata["segment"] for d, _ in rag.retrieve("délai de réclamation", ["assurance"])]
    assert sorted(found) == ["assurance"] * 3 + ["transversal"]


def test_less_relevant_transversal_document_takes_no_place():
    rag = _pipeline(
        *[_doc(f"délai de réclamation {i}", "assurance") for i in range(4)],
        _doc("texte général sans rapport", "transversal"),
    )
    found = [d.metadata["segment"] for d, _ in rag.retrieve("délai de réclamation", ["assurance"])]
    assert found == ["assurance"] * 4


def test_retrieve_falls_back_when_index_has_no_segments():
    rag = _pipeline(_doc("compte bancaire", None))
    assert len(rag.retrieve("compte bancaire", ["banque_microfinance"])) == 1


async def test_no_answer_points_to_the_segment_authority():
    rag = _pipeline(_doc("texte", "assurance"))
    rag.min_score = 2.0
    result = await rag.answer("Quel est le délai ?", "fr", segment="assurance")
    assert not result.grounded and "CIMA" in result.answer and "COBAC" not in result.answer


def test_api_accepts_and_returns_segment(client):
    body = {"question": "Comment ouvrir un compte bancaire ?"}
    assert client.post("/chat", json=body).json()["segments"] == ["banque_microfinance"]
    forced = client.post("/chat", json={**body, "segment": "assurance"})
    assert forced.json()["segments"] == ["assurance"]
    assert client.post("/chat", json={**body, "segment": "inconnu"}).status_code == 422


@pytest.fixture
def raw_sync(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    store = MemoryStore(embedding=HashEmbeddings())

    def run():
        return run_full_sync(store, raw, None, tmp_path / "manifest.json", 300, 30)

    return raw, store, run


def test_filing_a_loose_document_replaces_it_without_duplicate(raw_sync):
    raw, store, run = raw_sync
    (raw / "texte.md").write_text("Texte de test.", encoding="utf-8")
    assert run().by_segment == {"transversal": ["texte.md"]}

    # La copie rangée remplace celle en vrac, même si cette dernière est restée en place.
    folder = raw / "Assurance"
    folder.mkdir()
    (folder / "texte.md").write_text("Texte de test.", encoding="utf-8")
    assert run().by_segment == {"assurance": ["Assurance/texte.md"]}
    assert [d["metadata"]["segment"] for d in store.store.values()] == ["assurance"]


def test_index_built_before_segmentation_is_upgraded(raw_sync, tmp_path):
    import json

    raw, store, run = raw_sync
    (raw / "CODE-CIMA.md").write_text("Texte de test.", encoding="utf-8")
    run()
    path = tmp_path / "manifest.json"
    entries = json.loads(path.read_text(encoding="utf-8"))
    del entries["CODE-CIMA.md"]["segment"]
    path.write_text(json.dumps(entries), encoding="utf-8")
    old_ids = entries["CODE-CIMA.md"]["ids"]
    store.store = {"ancien": store.store[old_ids[0]]}
    entries["CODE-CIMA.md"]["ids"] = ["ancien"]
    path.write_text(json.dumps(entries), encoding="utf-8")

    assert run().updated == ["CODE-CIMA.md"]
    assert len(store.store) == 1 and "ancien" not in store.store
    assert run().unchanged == 1


def test_raw_accepts_subfolders_pdf_and_txt_but_not_readme(raw_sync):
    from tests.test_sync import _pdf_bytes

    raw, _, run = raw_sync
    folder = raw / "Assurance" / "CIMA"
    folder.mkdir(parents=True)
    (folder / "code.pdf").write_bytes(_pdf_bytes("Texte de test"))
    (raw / "Assurance" / "page web.txt").write_text("Texte de test.", encoding="utf-8")
    (raw / "README.md").write_text("Mode d'emploi du dossier.", encoding="utf-8")
    assert run().by_segment == {"assurance": ["Assurance/CIMA/code.pdf", "Assurance/page web.txt"]}


def test_sync_reports_pdf_without_text_even_when_unchanged(raw_sync):
    from tests.test_sync import _pdf_bytes

    raw, _, run = raw_sync
    (raw / "CIPRES-scan.pdf").write_bytes(_pdf_bytes(""))
    (raw / "notice.txt").write_text("Texte court.", encoding="utf-8")
    assert run().unreadable() == ["CIPRES-scan.pdf"]
    report = run()
    assert report.unchanged == 2 and report.unreadable() == ["CIPRES-scan.pdf"]
