from langchain_core.documents import Document

from src.rag.articles import official_heading
from src.rag.listing import find_lists, matching_list
from tests.test_reliability import _rag

# Textes de TEST : ils ne reproduisent aucun texte officiel.
_PAGES = [
    "REGLEMENT COBAC R-1999/77 RELATIF AU SERVICE BANCAIRE \nMINIMUM GARANTI \nLa Commission, \n"
    "Vu la Convention ;",
    "Article 2- Le service bancaire minimum garanti prévu à l'article 5, \ncomprend : \n"
    "a) un premier service ; \nb) un deuxième \nservice ; |",
    "c) un troisième service ; \n1) un quatrième service ;",
    "m)un dernier service. \n%",
    "Article 3- Autre sujet.",
]


def _doc(i, text):
    meta = {"title": "texte sbmg", "source": "s.pdf", "segment": "banque_microfinance"}
    return Document(text, metadata={**meta, "chunk_id": i, "page": i + 1})


async def test_list_cut_by_pages_is_returned_whole_with_its_authority():
    rag = _rag(*[_doc(i, text) for i, text in enumerate(_PAGES)], answer="Un seul service.")
    for question in ("Que sont les SBMG ?", "Quels services bancaires sont gratuits ?"):
        result = await rag.answer(question, "fr")
        assert "Règlement COBAC R-1999/77 relatif au service bancaire minimum" in result.answer
        assert "5 éléments" in result.answer
        assert "- un deuxième service ;\n- un troisième service ;" in result.answer
        assert "- un dernier service. [1]" in result.answer and "Autre sujet" not in result.answer
        assert result.sources[0].title.startswith("Règlement COBAC R-1999/77")


async def test_question_about_something_else_goes_to_the_model():
    rag = _rag(*[_doc(i, text) for i, text in enumerate(_PAGES)], answer="Réponse du modèle.")
    result = await rag.answer("Quand les SBMG entrent-ils en vigueur ?", "fr")
    assert "liste officielle" not in result.answer


def test_list_without_end_is_not_presented_as_complete():
    cut = "Le service bancaire minimum garanti comprend :\na) un ;\nb) deux ;\nc) trois ;"
    assert find_lists(cut) == []
    assert matching_list("Que sont les SBMG ?", cut) is None


def test_official_heading():
    assert official_heading(_PAGES[0], {"cobac"}).startswith("Règlement COBAC R-1999/77 relatif")
    assert official_heading("COMMUNAUTE ECONOMIQUE \nVu le Traité", set()) is None


def test_only_a_list_of_the_subject_itself_matches():
    items = "\na) un ;\nb) deux ;\nc) trois."
    question = "Qu'est-ce qu'un établissement de paiement ?"
    assert matching_list(question, f"Les établissements de paiement sont :{items}")
    assert not matching_list(question, f"Les établissements de paiement doivent :{items}")
    assert not matching_list(question, f"Les fonds d'un établissement de paiement sont :{items}")
