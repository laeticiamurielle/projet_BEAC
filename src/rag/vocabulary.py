"""Passage du langage courant, français ou anglais, au vocabulaire des textes officiels.

« Annuler mon assurance » ou « cancel my policy » se dit « résiliation du contrat » dans le Code
CIMA. Ces mots ne servent qu'à chercher : ils n'apparaissent jamais dans la réponse.
"""

import re

from src.rag.segments import normalize

# expression de la question (sans accents) -> mots des textes officiels
_LEGAL_TERMS = {
    # Assurance
    r"annuler|arreter|quitter|cancel\w*|terminate|termination": "résiliation résilier",
    r"declarer|declaration|signaler|prevenir|report|notify": "aviser donner avis déclaration",
    r"refuse\w*|conteste\w*|litige|dispute\w*|reclam\w+|plainte|complain\w*": (
        "réclamation contestation litige"
    ),
    r"rembours\w+|indemnis\w+|dedommag\w+|compensat\w+": "indemnité indemnisation offre",
    r"insurance|insurer|policy": "assurance police contrat assureur",
    r"claim\w*": "sinistre indemnité",
    r"premiums?": "prime cotisation",
    r"(ne|n) (paie|paye|regle|verse)\w*|pas paye|impaye\w*|unpaid|late": "défaut paiement",
    r"accidents?": "accident victime",
    # Banque
    r"ouvrir|open\w*": "ouverture",
    r"fermer|cloturer|close|closing": "clôture",
    r"accounts?": "compte",
    r"banks?|banking": "banque établissement",
    r"frais|tarifs?|coute\w*|prix|fees?|charges?|cost\w*": "frais tarification commissions",
    r"loans?|credit|emprunt\w*|pret\w*": "crédit prêt",
    r"interest": "intérêt taux",
    r"che(que|ck)s?": "chèque",
    r"free": "gratuit gratuitement",
    r"droits?|rights?": "droit",
    r"voyage\w*|voyager|travel\w*": "voyageurs frontières",
    r"billets|cash|liquide|especes": "espèces",
    r"devises?|foreign currency|currency": "devises",
    r"blanchiment|money laundering": "blanchiment capitaux",
    r"(recevoir|recoit|prendre|accepter|collecter|accept|take)\b.*\b(depots?|epargne|deposits?)": (
        "collecte dépôts"
    ),
    # Prévoyance sociale
    r"social security": "prévoyance sociale organismes",
    r"supervis\w+|surveille\w*|controle\w*": "contrôle surveillance",
    r"retraites?|pensions?|retire\w*": "pension vieillesse",
    # Marché financier
    r"acheter|achat|buy\w*|purchase": "achat ordre",
    r"vendre|vente|sell\w*": "vente ordre",
    r"stock exchange": "bourse régionale cotation",
    r"stocks?|shares?": "actions",
    r"bonds?": "obligations",
    r"(role|mission|sert|fait|does|do) .*\b(cima|cosumaf|cobac|cipres|bvmac|beac|gimac|cip)": (
        "mission objet objectifs"
    ),
    # Paiement
    r"mobile money|momo|wallets?|orange money|airtel money|portefeuille\w*": (
        "monnaie électronique compte de paiement"
    ),
    r"protege\w*|protect\w*|garanti\w*|safe|securise\w*|faillite": (
        "protection cantonnement fonds reçus"
    ),
    r"mauvais numero|erreur|trompe\w*|wrong|mistake": "erreur restitution",
    r"vole\w*|perdu\w*|perte|stolen|lost": "perte vol opposition",
    r"envoye\w*|transfert\w*|transferer|sent|send|transfer\w*": "virement transfert",
}
_RULES = [(re.compile(rf"\b(?:{pattern})\b"), terms) for pattern, terms in _LEGAL_TERMS.items()]


def legal_terms(question: str) -> str:
    """Mots des textes officiels correspondant à une question en langage courant."""
    text = normalize(question)
    return " ".join(terms for rule, terms in _RULES if rule.search(text))
