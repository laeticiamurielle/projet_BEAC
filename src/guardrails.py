"""Garde-fous : périmètre, données personnelles, avertissement.

Règles volontairement simples et explicables (mémoire) ; à enrichir avec le DIIF.
"""

import re

from src.config import Lang

DISCLAIMER: dict[str, str] = {
    "fr": "Ces informations sont fournies à titre pédagogique et ne constituent pas un conseil "
    "financier personnalisé.",
    "en": "This information is provided for educational purposes and is not personalised "
    "financial advice.",
}

# Données sensibles : on ne doit jamais les demander ni les traiter.
_SENSITIVE_PATTERNS = [
    re.compile(r"\b(?:\d[ -]?){13,19}\b"),  # numéro de carte / compte long
    re.compile(r"\b(code\s*pin|pin\s*code|mot de passe|password|cvv|cvc)\b", re.I),
]

# Demandes hors périmètre : conseil d'investissement personnalisé, spéculation.
_OUT_OF_SCOPE_PATTERNS = [
    re.compile(r"\b(dans quoi|où|ou) (dois-je|je dois|devrais-je) investir\b", re.I),
    re.compile(r"\b(quelle|quelles) action[s]? acheter\b", re.I),
    re.compile(r"\bshould i (buy|invest)\b", re.I),
    re.compile(r"\bwhich (stock|crypto|coin)s? (should|to)\b", re.I),
    re.compile(r"\b(crypto|bitcoin).*(acheter|buy|investir|invest)\b", re.I),
]

REFUSALS: dict[str, dict[str, str]] = {
    "sensitive": {
        "fr": "Pour votre sécurité, ne partagez jamais votre code PIN, mot de passe ou numéro de "
        "carte, ni avec moi ni avec personne. Votre banque ne vous les demandera jamais. "
        "Comment puis-je vous aider autrement ?",
        "en": "For your safety, never share your PIN, password or card number, with me or "
        "anyone else. Your bank will never ask for them. How else can I help?",
    },
    "out_of_scope": {
        "fr": "Je ne peux pas donner de conseil d'investissement personnalisé. Je peux en revanche "
        "vous expliquer le fonctionnement des produits financiers et vos droits. Pour un conseil "
        "adapté à votre situation, adressez-vous à un professionnel agréé.",
        "en": "I can't give personalised investment advice. I can explain how financial "
        "products work and what your rights are. For advice tailored to you, please consult a "
        "licensed professional.",
    },
}


def check_question(question: str) -> str | None:
    """Renvoie la catégorie de refus ('sensitive', 'out_of_scope') ou None si la question passe."""
    if any(p.search(question) for p in _SENSITIVE_PATTERNS):
        return "sensitive"
    if any(p.search(question) for p in _OUT_OF_SCOPE_PATTERNS):
        return "out_of_scope"
    return None


def refusal_message(category: str, lang: Lang) -> str:
    return REFUSALS[category][lang]


def redact(text: str) -> str:
    """Masque les données sensibles avant journalisation."""
    for p in _SENSITIVE_PATTERNS:
        text = p.sub("[MASQUÉ]", text)
    return text
