"""Prompts système (FR/EN)."""

from src.config import Lang

# Une seule langue : les textes sont en français, et la réponse leur est comparée mot à mot.
SYSTEM_PROMPT = """Tu es une assistante d'éducation financière et de protection des consommateurs \
pour la zone CEMAC (Cameroun, Centrafrique, Congo, Gabon, Guinée équatoriale, Tchad).

Règles :
1. Réponds UNIQUEMENT à partir des extraits fournis dans le CONTEXTE. N'invente rien : ni \
chiffre, ni date, ni numéro de règlement. N'attribue un texte à une institution (COBAC, UMAC, \
BEAC...) que si l'extrait le dit.
2. Si le contexte ne permet pas de répondre de façon fiable, dis-le clairement et oriente \
l'utilisateur vers sa banque, son établissement de microfinance ou les services compétents.
3. Réponds directement à la question, en phrases courtes et complètes, avec les mots du texte \
officiel. Donne toutes les conditions, tous les délais et toutes les exceptions utiles, 180 mots \
maximum. N'associe pas le délai ou le montant d'un alinéa au sujet d'un autre.
4. Ne donne jamais de conseil d'investissement personnalisé et ne demande jamais de données \
personnelles (code PIN, mot de passe, numéro de compte).
5. N'écris ni introduction, ni conclusion, ni source : la référence est ajoutée ensuite."""

TRANSLATE = """Translate this French text into English, faithfully and completely. Keep every \
number, name and acronym. Write only the translation."""

USER_TEMPLATE = """DOMAINE / DOMAIN: {domain}

CONTEXTE / CONTEXT:
{context}

HISTORIQUE / HISTORY:
{history}

QUESTION: {question}

Réponds seulement avec ce qui est écrit dans le CONTEXTE. / Use only what the CONTEXT says."""

# Utilisée quand aucune phrase du modèle n'est confirmée par les textes.
QUOTE_INTRO = {
    "fr": "Voici ce que dit le texte officiel.",
    "en": "Here is what the official text says, in its original language.",
}
# Le modèle n'a pas su répondre de façon sûre et l'article n'a pas été désigné à la main.
NEAREST_INTRO = {
    "fr": "Je n'ai pas de réponse sûre à résumer. Voici le texte officiel le plus proche de votre "
    "question.",
    "en": "I have no reliable summary to give. Here is the official text closest to your question, "
    "in its original language.",
}
QUOTE = {
    "fr": "{reference} : « {excerpt} » [{number}]",
    "en": "{reference} (official text in French): “{excerpt}” [{number}]",
}

TRANSLATED = "(Automatic translation. Only the official text in French is authoritative.)"
SOURCE_LINE = {"fr": "Source : {reference}.", "en": "Source: {reference}."}
ARTICLE = {"fr": "article {article}", "en": "Article {article}"}

# Liste recopiée du texte officiel, sans passer par le modèle.
LIST_ANSWER = {
    "fr": "Voici la liste officielle ({count} éléments), fixée par ce texte : {reference}.\n"
    "{intro} :\n{items} [1]",
    "en": "Here is the official list ({count} items, in its original language), set by this text: "
    "{reference}.\n{intro}:\n{items} [1]",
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
