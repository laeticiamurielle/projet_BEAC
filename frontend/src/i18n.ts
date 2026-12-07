export type Lang = "fr" | "en";

// Le nom et l'apparence de l'assistante sont à valider par la BEAC.
export const AVATAR_NAME = "Assistante";

export const T = {
  fr: {
    title: "Votre assistante d'éducation financière",
    subtitle: "Zone CEMAC · informations issues de sources officielles",
    placeholder: "Posez votre question (ex. : comment ouvrir un compte ?)",
    send: "Envoyer",
    holdToTalk: "Appuyez pour parler",
    listening: "Je vous écoute… appuyez pour arrêter",
    thinking: "Je réfléchis…",
    sources: "Sources",
    noSource: "Aucune source officielle trouvée pour cette question.",
    disclaimer:
      "Information pédagogique, pas un conseil financier personnalisé. Ne communiquez jamais votre code PIN ni vos mots de passe.",
    welcome:
      "Bonjour ! Je peux vous expliquer vos droits, l'ouverture d'un compte ou les recours en cas de litige. Que voulez-vous savoir ?",
    micError: "Micro indisponible. Vérifiez l'autorisation du navigateur.",
    error: "Désolée, une erreur est survenue. Réessayez dans un instant.",
  },
  en: {
    title: "Your financial education assistant",
    subtitle: "CEMAC region · answers from official sources",
    placeholder: "Ask your question (e.g. how do I open an account?)",
    send: "Send",
    holdToTalk: "Tap to talk",
    listening: "Listening… tap to stop",
    thinking: "Thinking…",
    sources: "Sources",
    noSource: "No official source found for this question.",
    disclaimer:
      "Educational information, not personalised financial advice. Never share your PIN or passwords.",
    welcome:
      "Hello! I can explain your rights, how to open an account, or what to do in a dispute. What would you like to know?",
    micError: "Microphone unavailable. Check your browser permissions.",
    error: "Sorry, something went wrong. Please try again.",
  },
} as const;
