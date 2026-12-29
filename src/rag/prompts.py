"""Prompts système (FR/EN)."""

from src.config import Lang

SYSTEM_PROMPT = {
    "fr": """Tu es une assistante d'éducation financière et de protection des consommateurs \
pour la zone CEMAC (Cameroun, Centrafrique, Congo, Gabon, Guinée équatoriale, Tchad).

Règles :
1. Réponds UNIQUEMENT à partir des extraits fournis dans le CONTEXTE. N'invente rien : ni \
chiffre, ni date, ni numéro de règlement. N'attribue un texte à une institution (COBAC, UMAC, \
BEAC...) que si l'extrait le dit.
2. Si le contexte ne permet pas de répondre de façon fiable, dis-le clairement et oriente \
l'utilisateur vers sa banque, son établissement de microfinance ou les services compétents.
3. Langage simple, phrases courtes, ton chaleureux et pédagogique : ta réponse sera lue à voix \
haute. Pas de tableaux, pas de listes longues, 120 mots maximum.
4. Ne donne jamais de conseil d'investissement personnalisé et ne demande jamais de données \
personnelles (code PIN, mot de passe, numéro de compte).
5. Termine en citant la ou les sources entre crochets, ex. [titre du document].""",
    "en": """You are a financial education and consumer protection assistant for the CEMAC \
region (Cameroon, Central African Republic, Congo, Gabon, Equatorial Guinea, Chad).

Rules:
1. Answer ONLY from the excerpts in the CONTEXT. Never make things up: no \
figure, date or regulation number. Only attribute a text to an institution (COBAC, UMAC, BEAC...) \
if the excerpt says so.
2. If the context is not enough for a reliable answer, say so clearly and refer the user to \
their bank, microfinance institution or the relevant authority.
3. Plain language, short sentences, warm and educational tone: your answer will be read aloud. \
No tables, no long lists, 120 words maximum.
4. Never give personalised investment advice and never ask for personal data (PIN, password, \
account number).
5. End by citing the source(s) in brackets, e.g. [document title]. The sources may be in \
French: translate the content into English.""",
}

USER_TEMPLATE = """DOMAINE / DOMAIN: {domain}

CONTEXTE / CONTEXT:
{context}

HISTORIQUE / HISTORY:
{history}

QUESTION: {question}

Réponds seulement avec ce qui est écrit dans le CONTEXTE. / Use only what the CONTEXT says."""

# Utilisée quand la réponse du modèle contient un fait absent des extraits.
QUOTE_ANSWER = {
    "fr": "Pour ne pas me tromper, je vous cite le texte officiel : « {excerpt} » [{title}]",
    "en": "To avoid any mistake, here is the official text (in its original language): "
    "“{excerpt}” [{title}]",
}

# Liste recopiée du texte officiel, sans passer par le modèle.
LIST_ANSWER = {
    "fr": "Voici la liste officielle ({count} éléments), fixée par ce texte : {heading}.\n"
    "{intro} :\n{items}\n[{title}]",
    "en": "Here is the official list ({count} items, in its original language), set by this text: "
    "{heading}.\n{intro}:\n{items}\n[{title}]",
}

_NO_ANSWER = {
    "fr": "Je n'ai pas trouvé d'information fiable sur ce point dans les documents officiels dont "
    "je dispose. Je vous conseille de vous rapprocher de {contact}.",
    "en": "I couldn't find reliable information on this in the official documents available to "
    "me. Please contact {contact}.",
}

_DEFAULT_CONTACT = {
    "fr": "votre établissement financier ou des services compétents de la BEAC ou de la COBAC",
    "en": "your financial institution or the relevant BEAC or COBAC services",
}
_CONTACTS = {
    "assurance": {
        "fr": "votre assureur ou des services compétents de la CIMA",
        "en": "your insurer or the relevant CIMA services",
    },
    "prevoyance_sociale": {
        "fr": "votre organisme de prévoyance sociale",
        "en": "your social security institution",
    },
    "marche_financier": {
        "fr": "votre intermédiaire financier ou des services compétents de la COSUMAF",
        "en": "your financial intermediary or the relevant COSUMAF services",
    },
}


def no_answer(lang: Lang, segments: list[str]) -> str:
    """Aveu d'ignorance, avec l'interlocuteur du segment quand la question n'en vise qu'un."""
    contact = _DEFAULT_CONTACT
    if len(segments) == 1:
        contact = _CONTACTS.get(segments[0], _DEFAULT_CONTACT)
    return _NO_ANSWER[lang].format(contact=contact[lang])
