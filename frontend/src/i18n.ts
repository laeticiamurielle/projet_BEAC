export type Lang = "fr" | "en";

// Le nom et l'apparence de l'assistante sont à valider par la BEAC.
export const AVATAR_NAME = "Assistante";

export const T = {
  fr: {
    title: "Votre assistante d'éducation financière",
    subtitle: "Zone CEMAC · informations issues de sources officielles",
    placeholder: "Posez votre question…",
    send: "Envoyer",
    holdToTalk: "Appuyez pour parler",
    listening: "Je vous écoute… appuyez pour arrêter",
    thinking: "Je réfléchis…",
    sources: "Textes officiels",
    nearSources: "Textes proches, sans réponse directe",
    article: "article",
    openSource: "Ouvrir le document",
    noSource: "Aucune source officielle trouvée pour cette question.",
    disclaimer:
      "Information pédagogique, pas un conseil financier personnalisé. Ne communiquez jamais votre code PIN ni vos mots de passe.",
    welcome:
      "Bonjour et bienvenue ! Je suis là pour vous aider. Je peux vous expliquer vos droits, l'ouverture d'un compte ou les recours en cas de litige. Que voulez-vous savoir ?",
    tabsLabel: "Domaine de la question",
    tabs: {
      all: "Tous",
      assurance: "Assurance",
      banque_microfinance: "Banque et microfinance",
      prevoyance_sociale: "Prévoyance sociale",
      marche_financier: "Marché financier",
      organismes_paiement: "Paiement",
    },
    tabWelcome: (tab: string) =>
      `Vous êtes dans l'onglet « ${tab} ». Je cherche mes réponses dans les textes de ce domaine. Quelle est votre question ?`,
    askInTab: (tab: string) => `Poser cette question dans « ${tab} »`,
    suggestions: {
      all: [
        "Comment ouvrir un compte bancaire ?",
        "Que faire en cas de litige avec ma banque ?",
        "Ma banque peut-elle me demander mon code PIN ?",
        "Dans quoi dois-je investir mon argent ?",
      ],
      assurance: ["Quel est le rôle de la CIMA ?", "Quel est le délai pour déclarer un sinistre ?"],
      banque_microfinance: ["Que sont les SBMG ?", "Qu'est-ce que le TEG d'un crédit ?"],
      prevoyance_sociale: ["Quel est le rôle de la CIPRES ?"],
      marche_financier: ["Quel est le rôle de la COSUMAF ?", "Qu'est-ce que la BVMAC ?"],
      organismes_paiement: ["Qu'est-ce qu'un établissement de paiement ?", "À quoi sert la GIMAC ?"],
    },
    soundOn: "Son activé",
    soundOff: "Son coupé",
    replay: "Réécouter",
    micError: "Micro indisponible. Vérifiez l'autorisation du navigateur.",
    error: "Désolée, une erreur est survenue. Réessayez dans un instant.",
  },
  en: {
    title: "Your financial education assistant",
    subtitle: "CEMAC region · answers from official sources",
    placeholder: "Ask your question…",
    send: "Send",
    holdToTalk: "Tap to talk",
    listening: "Listening… tap to stop",
    thinking: "Thinking…",
    sources: "Official texts",
    nearSources: "Related texts, no direct answer",
    article: "Article",
    openSource: "Open the document",
    noSource: "No official source found for this question.",
    disclaimer:
      "Educational information, not personalised financial advice. Never share your PIN or passwords.",
    welcome:
      "Hello and welcome! I'm here to help. I can explain your rights, how to open an account, or what to do in a dispute. What would you like to know?",
    tabsLabel: "Question topic",
    tabs: {
      all: "All",
      assurance: "Insurance",
      banque_microfinance: "Banking and microfinance",
      prevoyance_sociale: "Social security",
      marche_financier: "Financial market",
      organismes_paiement: "Payments",
    },
    tabWelcome: (tab: string) =>
      `You are in the "${tab}" tab. I look for answers in the texts on this topic. What is your question?`,
    askInTab: (tab: string) => `Ask this question in "${tab}"`,
    suggestions: {
      all: [
        "How do I open a bank account?",
        "What can I do in a dispute with my bank?",
        "Can my bank ask for my PIN?",
        "What should I invest my money in?",
      ],
      assurance: ["What does CIMA do?", "How long do I have to file a claim?"],
      banque_microfinance: ["What is the SBMG?", "What is the TEG of a loan?"],
      prevoyance_sociale: ["What does CIPRES do?"],
      marche_financier: ["What does COSUMAF do?", "What is the BVMAC?"],
      organismes_paiement: ["What is a payment institution?", "What is GIMAC for?"],
    },
    soundOn: "Sound on",
    soundOff: "Sound off",
    replay: "Replay",
    micError: "Microphone unavailable. Check your browser permissions.",
    error: "Sorry, something went wrong. Please try again.",
  },
} as const;
