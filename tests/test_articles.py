from langchain_core.documents import Document
from langchain_core.language_models import FakeListChatModel

from src.rag.articles import DocumentText
from src.rag.chain import reference
from src.rag.frequent import Topic
from tests.test_reliability import _rag

# Textes de TEST : ils ne reproduisent aucun texte officiel.
_PAGES = [
    ("CODE FICTIF\nVu le traité ;\nArticle 1\nObjet\nLe présent code régit les contrats.", 1),
    ("Article 2\nObligations de l'assuré\nL'assuré est obligé :\n1°) de payer la prime ;", 1),
    (
        "- 2 2°) de déclarer les circonstances nouvelles dans un délai de quinze jours ;\n"
        "3°) de donner avis à l'assureur de tout sinistre dans le délai fixé par le contrat.",
        2,
    ),
    ("Article 3\nRésiliation\nLe contrat est résilié par lettre recommandée.", 2),
]


def _docs():
    meta = {"title": "Code fictif", "source": "code.pdf", "segment": "assurance", "sha256": "abc"}
    return [
        Document(text, metadata={**meta, "chunk_id": i, "page": page})
        for i, (text, page) in enumerate(_PAGES)
    ]


def test_articles_are_rebuilt_across_pages_without_page_numbers():
    text = DocumentText(_PAGES)
    assert [(p.article, p.page, p.complete) for p in text.passages] == [
        ("1", 1, True),
        ("2", 1, True),
        ("3", 2, True),
    ]
    assert "prime ;\n2°) de déclarer" in text.passages[1].text
    assert text.passages_of(2)[0].article == "2"


def test_misread_article_number_is_not_cited():
    pages = [
        (
            "Article 9 - A.\nArticle 10 - B.\nArticle 1 - C.\nArticle 12 - D.\nArticle 13 - E.",
            1,
        )
    ]
    assert [p.article for p in DocumentText(pages).passages] == ["9", "10", None, "12", "13"]


def test_long_article_is_split_and_said_incomplete():
    body = "Une phrase assez longue pour le test. " * 40
    text = DocumentText([(f"Article 1 - {body}\nArticle 2 - B.\nArticle 3 - C.", 1)], 500)
    first = [p for p in text.passages if p.article == "1"]
    assert len(first) > 2 and not any(p.complete for p in first)
    assert all(p.text.endswith(".") for p in first)


async def test_time_limit_of_another_paragraph_is_rejected():
    wrong = "L'assuré doit déclarer le sinistre dans un délai de quinze jours."
    result = await _rag(*_docs(), answer=wrong).answer("Délai pour déclarer un sinistre ?", "fr")
    assert "plus proche de votre question.\nCode fictif, article 2, p. 1 : «" in result.answer
    assert "tout sinistre dans le délai fixé par le contrat" in result.answer
    assert result.sources[0].article == "2" and result.sources[0].complete


async def test_question_out_of_the_texts_gets_no_answer():
    rag = _rag(*_docs(), answer="La retraite est à 60 ans.")
    result = await rag.answer(
        "À quel âge toucher ma pension de retraite ?", "fr", segment="assurance"
    )
    assert not result.grounded and "60" not in result.answer


async def test_english_answer_is_checked_in_french_then_translated():
    french = "Le contrat est résilié par lettre recommandée."
    question = "How do I cancel my insurance policy?"

    async def ask(*replies):
        rag = _rag(*_docs())
        rag.llm = FakeListChatModel(responses=list(replies))
        return (await rag.answer(question, "en")).answer

    official = "Code fictif, Article 3, p. 2 (official text in French): “"
    good = await ask(french, "The contract is cancelled by registered letter.")
    assert good.startswith("The contract is cancelled by registered letter. [1]\n(Automatic")
    assert official in good
    # Traduction qui ajoute un nombre, ou réponse que le texte ne confirme pas : texte seul.
    assert "30" not in await ask(french, "The contract is cancelled within 30 days.")
    assert "fee" not in await ask("Il n'y a pas de frais.", "There is no fee.")


async def test_answer_limited_to_a_special_case_gives_way_to_the_main_article():
    question = "Quelles sont les règles du contrat ?"
    rag = _rag(*_docs(), answer="Le contrat est résilié par lettre recommandée.")
    rag.frequent.topics = [Topic([question], [("code", ["1", "3"])])]
    answer = (await rag.answer(question, "fr", segment="assurance")).answer
    assert answer.startswith("Voici ce que dit le texte officiel.\nCode fictif, article 1")
    assert "article 3" in answer


async def test_exact_sentence_that_does_not_answer_the_question_is_not_given_as_an_answer():
    # Phrase confirmée par l'article 2, qui répond bien, mais à propos d'autre chose.
    rag = _rag(*_docs(), answer="L'assuré est obligé de payer la prime.")
    question = "Dans quel délai déclarer les circonstances nouvelles ?"
    result = await rag.answer(question, "fr", segment="assurance")
    assert not result.answer.startswith("L'assuré est obligé")
    assert "article 2" in result.answer and "quinze jours" in result.answer


async def test_subject_known_to_be_absent_gets_no_answer():
    question = "Comment résilier un contrat de travail ?"
    rag = _rag(*_docs(), answer="Le contrat est résilié par lettre recommandée.")
    rag.frequent.topics = [Topic([question], [])]
    result = await rag.answer(question, "fr", segment="assurance")
    assert not result.grounded and not result.sources


async def test_confirmed_answer_about_another_subject_is_refused():
    rag = _rag(*_docs(), answer="Le contrat est résilié par lettre recommandée.")
    question = "Mon employeur ne verse pas mes cotisations, que faire ?"
    assert not (await rag.answer(question, "fr", segment="assurance")).grounded


def test_designated_articles_come_first():
    question = "Comment arrêter mon contrat ?"
    rag = _rag(*_docs())
    rag.frequent.topics = [Topic([question], [("code", ["3 p. 2", "99"])])]
    assert reference(rag.retrieve(question)[0][0]) == "Code fictif, article 3, p. 2"


async def test_frequent_question_quotes_every_designated_article():
    question = "Quelles sont les règles du contrat ?"
    rag = _rag(*_docs(), answer="Le contrat est résilié par lettre recommandée.")
    rag.frequent.topics = [Topic([question], [("code", ["3", "1"])])]
    answer = (await rag.answer(question, "fr", segment="assurance")).answer
    assert answer.startswith("Le contrat est résilié par lettre recommandée. [1]\n")
    assert "article 3, p. 2 : « Le contrat est résilié par lettre recommandée. » [1]" in answer
    assert "article 1, p. 1 : « Le présent code régit les contrats. » [2]" in answer


async def test_article_number_cited_by_the_model_is_accepted_only_if_provided():
    said = "Selon l'article {} du Code fictif, le contrat est résilié par lettre recommandée."
    question = "Comment résilier un contrat ?"
    good = await _rag(*_docs(), answer=said.format(3)).answer(question, "fr", segment="assurance")
    assert good.answer.startswith("Selon l'article 3")
    bad = await _rag(*_docs(), answer=said.format(27)).answer(question, "fr", segment="assurance")
    assert "27" not in bad.answer
