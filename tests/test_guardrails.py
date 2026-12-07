from src.guardrails import check_question, redact
from src.voice.tts import clean_for_speech


def test_detects_card_number():
    assert check_question("ma carte 4970 1234 5678 9012") == "sensitive"


def test_detects_investment_advice():
    assert check_question("Dans quoi dois-je investir mon argent ?") == "out_of_scope"
    assert check_question("Should I buy bitcoin?") == "out_of_scope"


def test_normal_question_passes():
    assert check_question("Quels sont mes droits en cas de frais abusifs ?") is None


def test_redact():
    assert "1234 5678" not in redact("compte 1234 5678 9012 3456")


def test_clean_for_speech():
    text = "Coût : 500 FCFA [Guide, p. 3] **gras**"
    assert clean_for_speech(text) == "Coût : 500 francs CFA gras"
