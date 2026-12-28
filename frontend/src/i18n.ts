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
    sources: "Sources",
    noSource: "Aucune source officielle trouvée pour cette question.",
    disclaimer:
      "Information pédagogique, pas un conseil financier personnalisé. Ne communiquez jamais votre code PIN ni vos mots de passe.",
    welcome:
      "Bonjour et bienvenue ! Je suis là pour vous aider. Je peux vous expliquer vos droits, l'ouverture d'un compte ou les recours en cas de litige. Que voulez-vous savoir ?",
    suggestions: [
      "Comment ouvrir un compte bancaire ?",
      "Que faire en cas de litige avec ma banque ?",
      "Ma banque peut-elle me demander mon code PIN ?",
      "Dans quoi dois-je investir mon argent ?",
    ],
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
    sources: "Sources",
    noSource: "No official source found for this question.",
    disclaimer:
      "Educational information, not personalised financial advice. Never share your PIN or passwords.",
    welcome:
      "Hello and welcome! I'm here to help. I can explain your rights, how to open an account, or what to do in a dispute. What would you like to know?",
    suggestions: [
      "How do I open a bank account?",
      "What can I do in a dispute with my bank?",
      "Can my bank ask for my PIN?",
      "What should I invest my money in?",
    ],
    soundOn: "Sound on",
    soundOff: "Sound off",
    replay: "Replay",
    micError: "Microphone unavailable. Check your browser permissions.",
    error: "Sorry, something went wrong. Please try again.",
  },
} as const;
