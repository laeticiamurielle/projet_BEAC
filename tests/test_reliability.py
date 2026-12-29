from langchain_core.documents import Document
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from src.rag.chain import RagPipeline
from src.rag.embeddings import HashEmbeddings
from src.rag.grounding import Verifier, unsupported_facts
from src.rag.lexical import LexicalIndex, expand_acronyms
from src.rag.vectorstore import MemoryStore

# Textes de TEST : ils ne reproduisent aucun texte officiel.
SBMG = Document(
    "Règlement COBAC fictif R-1999/77 : le service bancaire minimum garanti comprend 3 services.",
    metadata={"title": "texte sbmg", "source": "sbmg.pdf", "segment": "banque_microfinance"},
)
UMAC = Document(
    "Règlement UMAC fictif : les services des établissements.",
    metadata={"title": "texte umac", "source": "umac.pdf", "segment": "banque_microfinance"},
)


class ConstantEmbeddings(HashEmbeddings):
    """Tous les textes se ressemblent : seule la recherche par mots peut les départager."""

    def _embed(self, text):
        return [1.0, 0.0]


def _rag(*docs, answer="Réponse.", embeddings=None, **kw) -> RagPipeline:
    store = MemoryStore(embedding=embeddings or HashEmbeddings())
    store.add_documents(list(docs))
    llm = GenericFakeChatModel(messages=iter([AIMessage(answer)]))
    return RagPipeline(store, llm, min_score=0.0, **kw)


def test_acronym_is_expanded_once():
    assert "service bancaire minimum garanti" in expand_acronyms("Que sont les SBMG ?")
    full = "Le service bancaire minimum garanti (SBMG)"
    assert expand_acronyms(full) == full
    assert expand_acronyms("Bonjour") == "Bonjour"


def test_sbmg_question_finds_the_right_text_first():
    others = [
        Document(f"Règlement UMAC numéro {i}.", metadata={**UMAC.metadata, "source": f"{i}"})
        for i in range(30)
    ]
    rag = _rag(*others, SBMG, embeddings=ConstantEmbeddings())
    assert rag.retrieve("Que sont les SBMG ?")[0][0].metadata["title"] == "texte sbmg"


def test_lexical_index_follows_the_store():
    store = MemoryStore(embedding=HashEmbeddings())
    index = LexicalIndex(store)
    assert index.search("minimum garanti", 3) == []
    store.add_documents([SBMG])
    assert len(index.search("minimum garanti", 3)) == 1
    assert index.search("minimum garanti", 3, ["assurance"]) == []


def test_invented_facts_are_detected():
    context = "Règlement COBAC R-2020/04 : 22 services, plafond de 25 000 FCFA."
    assert unsupported_facts("La COBAC prévoit 22 services et 25000 FCFA.", context) == []
    assert unsupported_facts("L'UMAC prévoit 48 services.", context) == ["48", "UMAC"]
    assert unsupported_facts("1. Ouvrir un compte\n2. Le tenir", "rien") == []


async def test_answer_with_wrong_institution_is_replaced_by_a_quote():
    rag = _rag(SBMG, answer="Les SBMG sont définis par le règlement UMAC 12/34.")
    result = await rag.answer("Que sont les SBMG ?", "fr")
    assert "UMAC" not in result.answer
    assert "« Règlement COBAC fictif" in result.answer


async def test_supported_answer_is_kept_with_its_source():
    answer = "Le service bancaire minimum garanti comprend 3 services."
    result = await _rag(SBMG, answer=answer).answer("Que sont les SBMG ?", "fr")
    assert result.answer == f"{answer} [1]\nSource : texte sbmg."


async def test_one_unsupported_sentence_rejects_the_whole_answer():
    answer = "Le service bancaire minimum garanti comprend 3 services. Il coûte 500 francs."
    result = await _rag(SBMG, answer=answer).answer("Que sont les SBMG ?", "fr")
    assert "500" not in result.answer
    assert result.answer.startswith("Je n'ai pas de réponse sûre")


def test_history_does_not_repeat_past_answers():
    text = RagPipeline._format_history([("Quel est le rôle de la CIMA ?", "Réponse fausse")])
    assert "CIMA" in text and "fausse" not in text


def test_quote_is_whole_when_short_and_marked_when_cut():
    verifier = Verifier("Quel délai pour un sinistre ?", [], weight=lambda word: 1.0)
    assert verifier.quote("Article 3 - Une phrase.") == "Une phrase."
    long = "Autre sujet sans rapport. " * 5 + "Le sinistre a un délai. " + "La suite du texte. " * 5
    assert verifier.quote(long, 60) == "[…] Le sinistre a un délai. La suite du texte. […]"


async def test_other_tab_is_suggested():
    rag = _rag(SBMG, UMAC)
    question = "Comment ouvrir un compte dans une banque ?"
    assert (await rag.answer(question, "fr", segment="assurance")).suggested_segment == (
        "banque_microfinance"
    )
    rag = _rag(SBMG, UMAC)
    result = await rag.answer(question, "fr", segment="banque_microfinance")
    assert result.suggested_segment is None


def test_best_hit_by_meaning_survives_common_words():
    best = Document("définition exacte", metadata={"source": "best"})
    others = [
        Document(f"accès commun {i}", metadata={"source": f"o{i}", "title": "accès"})
        for i in range(8)
    ]
    rag = _rag(best, *others)
    ranked = [(best, 0.9), *[(d, 0.85) for d in others]]
    rag._search = lambda question, k, segments=None: ranked
    assert "best" in [d.metadata["source"] for d, _ in rag.retrieve("accès commun")]


def test_threshold_only_filters_questions_without_domain_words():
    rag = _rag(SBMG)
    rag.min_score = 2.0
    assert rag.retrieve("Can my bank charge fees to close my account?")
    assert rag.retrieve("Who won the world cup?") == []
