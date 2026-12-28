"""Segmentation de la base de connaissances et orientation des questions.

Deux usages :
  - à l'indexation, `segment_from_path` rattache chaque document à un segment, d'après son
    dossier (prioritaire) ou, à défaut, d'après son nom de fichier ;
  - à la question, `route_question` choisit le ou les segments où chercher.

Règles par mots-clés, volontairement simples et explicables. Un document non reconnu est
« transversal » : il reste consultable quel que soit le segment de la question.
"""

import re
import unicodedata
from pathlib import PurePosixPath
from typing import Literal

Segment = Literal[
    "assurance",
    "banque_microfinance",
    "prevoyance_sociale",
    "marche_financier",
    "organismes_paiement",
]
TRANSVERSAL = "transversal"

LABELS: dict[str, dict[str, str]] = {
    "assurance": {"fr": "Assurance", "en": "Insurance"},
    "banque_microfinance": {"fr": "Banque et microfinance", "en": "Banking and microfinance"},
    "prevoyance_sociale": {"fr": "Prévoyance sociale", "en": "Social security"},
    "marche_financier": {"fr": "Marché financier", "en": "Financial market"},
    "organismes_paiement": {"fr": "Organismes de paiement", "en": "Payment institutions"},
    TRANSVERSAL: {"fr": "Transversal", "en": "Cross-cutting"},
}

# Noms de dossiers et de fichiers. L'ordre compte : la première règle qui correspond l'emporte
# (un règlement COBAC sur les établissements de paiement relève du paiement, pas de la banque).
_DOCUMENT_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("assurance", re.compile(r"\b(assurances?|cima|crca)\b")),
    ("prevoyance_sociale", re.compile(r"\b(prevoyance|cipres|securite sociale|cnps|cnss)\b")),
    (
        "marche_financier",
        re.compile(r"\b(marche(r|s)? financiers?|bourse|bvmac|cosumaf|fonds? d investissement)\b"),
    ),
    (
        "organismes_paiement",
        re.compile(
            r"\b(paiements?|gimac|monnaie electronique"
            r"|r 2019 ?0[12]"  # règlements COBAC R-2019/01 et R-2019/02
            r"|reglement n? ?04 18"  # règlement 04/18 : services de paiement
            r"|instruction du gr 001 gr 2018)\b"
        ),
    ),
    (
        "banque_microfinance",
        re.compile(
            r"\b(banques?|bancaires?|microfinance|emf|beac|cobac|baft|bic|cip|cnef|teg"
            r"|credit bureau|changes?|consommateurs?|blanchiment|agrement unique"
            r"|reglement n? ?02 (18|24))\b"  # 02/18 : changes ; 02/24 : blanchiment
        ),
    ),
]

# Mots des questions (FR/EN). Un terme fort suffit à choisir le segment ; un terme faible,
# ambigu, doit être confirmé par un autre.
_STRONG, _WEAK = 3, 1
_QUESTION_TERMS: dict[str, tuple[str, str]] = {
    "assurance": (
        r"assurances?|assureurs?|cima|crca|sinistres?|souscripteurs?"
        r"|insurances?|insurers?|insured|policyholders?",
        r"assures?|assurer|primes?|indemnisations?|indemnites?|accidents?|courtiers?|garanties?|beneficiaires?"
        r"|premiums?|claims?|compensation",
    ),
    "banque_microfinance": (
        r"banques?|bancaires?|banquiers?|microfinances?|emf|cobac|beac|credits?|prets?"
        r"|emprunts?|emprunter|decouverts?|cheques?|chequiers?|teg|taux effectif global|agios?"
        r"|comptes? (courants?|d epargne|epargne)|livrets?|blanchiment|devises?"
        r"|(bureaux?|operations?|taux|marche|reglementation|controle) (de|des) changes?"
        r"|centrale des incidents|sbmg|services? minimums? garantis?|cip"
        r"|bureaux? d information sur le credit"
        r"|banks?|banking|loans?|overdrafts?|savings accounts?|money laundering"
        r"|foreign exchange",
        r"comptes?|epargne|epargner|interets?|frais|guichets?|agences?|depots?|virements?|taux"
        r"|accounts?|savings?|interest|fees?|deposits?",
    ),
    "prevoyance_sociale": (
        r"prevoyance|cipres|securite sociale|retraites?|pensions?|cnps|cnss"
        r"|allocations? familiales?|cotisations? sociales?|accidents? (du|de) travail"
        r"|maladies? professionnelles?|social security|retirement|family allowances?"
        r"|work accidents?",
        r"cotisations?|cotiser|invalidite|vieillesse|maternite|employeurs?|salaries?"
        r"|contributions?|disability|maternity|employers?",
    ),
    "marche_financier": (
        r"marches? financiers?|bourses?|boursiers?|boursieres?|bvmac|cosumaf|actionnaires?"
        r"|obligations? (d etat|du tresor|cotees?)|obligataires?|valeurs? mobilieres?"
        r"|fonds? (d investissement|communs? de placement)|opcvm|fcp|sicav|dividendes?"
        r"|societes? de bourse|introduction en bourse"
        r"|stock (exchange|market)s?|financial markets?|shareholders?|securities|dividends?"
        r"|investment funds?|mutual funds?|bonds?",
        r"actions?|obligations?|titres?|placements?|investisseurs?|investir|emetteurs?"
        r"|stocks?|shares?|investors?|invest",
    ),
    "organismes_paiement": (
        r"mobile money|momo|orange money|airtel money|monnaie electronique|gimac|gimacpay"
        r"|etablissements? de paiement|services? de paiement|moyens? de paiement"
        r"|organismes? de paiement|systemes? de paiement|paiements? mobiles?|portefeuilles?"
        r" electroniques?|porte monnaie|interoperabilite"
        r"|electronic money|e money|mobile payments?|payment (services?|institutions?|systems?)"
        r"|wallets?",
        r"paiements?|payer|transferts?|cartes?|retraits?|marchands?"
        r"|payments?|pay|transfers?|cards?|withdrawals?",
    ),
}
_QUESTION_RULES = {
    seg: [
        (re.compile(rf"\b({strong})\b"), _STRONG),
        (re.compile(rf"\b({weak})\b"), _WEAK),
    ]
    for seg, (strong, weak) in _QUESTION_TERMS.items()
}
_MIN_SCORE = 2  # au moins un terme fort ou deux termes faibles
_FOLLOW_UP_MAX_WORDS = 6


def normalize(text: str) -> str:
    """Minuscules, sans accents ni ponctuation : « Marché-Financier » -> « marche financier »."""
    text = unicodedata.normalize("NFKD", text.lower().replace("°", " "))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def segment_from_name(name: str) -> str | None:
    text = normalize(name)
    return next((seg for seg, rule in _DOCUMENT_RULES if rule.search(text)), None)


def segment_from_folder(key: str) -> str | None:
    """Segment donné par le dossier. Le dossier le plus haut reconnu l'emporte."""
    for folder in PurePosixPath(key).parts[:-1]:
        # Les dossiers du projet portent l'identifiant du segment, les autres un nom libre.
        if folder in LABELS:
            return folder
        if seg := segment_from_name(folder):
            return seg
    return None


def segment_from_path(key: str) -> str:
    """key : chemin relatif à data/raw, avec des « / »."""
    return segment_from_folder(key) or segment_from_name(PurePosixPath(key).stem) or TRANSVERSAL


def _match(question: str) -> list[str]:
    text = normalize(question)
    scores = {
        seg: sum(weight * len(set(m.group(0) for m in rx.finditer(text))) for rx, weight in rules)
        for seg, rules in _QUESTION_RULES.items()
    }
    best = max(scores.values())
    if best < _MIN_SCORE:
        return []
    # Une question peut porter sur deux segments (« assurance de mon crédit bancaire »).
    return [seg for seg, score in scores.items() if score >= _MIN_SCORE and score * 2 >= best]


def route_question(question: str, history: list[tuple[str, str]] | None = None) -> list[str]:
    """Segments où chercher la réponse. Liste vide : pas d'indice, on cherche partout.

    Une relance courte (« et combien ça coûte ? ») reprend le segment de l'échange précédent.
    """
    segments = _match(question)
    if segments or len(normalize(question).split()) > _FOLLOW_UP_MAX_WORDS:
        return segments
    for previous, _ in reversed(history or []):
        if segments := _match(previous):
            return segments
    return []
