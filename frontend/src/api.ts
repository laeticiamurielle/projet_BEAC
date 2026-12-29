import type { Lang } from "./i18n";

/** Identifiants des segments de la base (src/rag/segments.py). */
export const SEGMENTS = [
  "assurance",
  "banque_microfinance",
  "prevoyance_sociale",
  "marche_financier",
  "organismes_paiement",
] as const;
export type Segment = (typeof SEGMENTS)[number];

const BASE = import.meta.env.VITE_API_URL || "/api";

export interface Source {
  title: string;
  url: string | null;
  page: number | null;
  article: string | null;
  excerpt: string;
  /** true si l'extrait est l'article entier. */
  complete: boolean;
  document: string | null;
  score: number | null;
}

export interface WordTiming {
  word: string;
  offset_ms: number;
  duration_ms: number;
}

export interface ChatResponse {
  answer: string;
  sources: Source[];
  lang: Lang;
  session_id: string;
  grounded: boolean;
  refused: boolean;
  suggested_segment: Segment | null;
}

export interface VoiceResponse extends ChatResponse {
  transcript: string;
  audio_base64: string | null;
  audio_mime: string;
  word_timings: WordTiming[];
}

export async function sendText(
  question: string,
  lang: Lang,
  sessionId?: string,
  segment?: Segment,
) {
  const r = await fetch(`${BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, lang, session_id: sessionId, segment }),
  });
  if (!r.ok) throw new Error(`chat ${r.status}`);
  return (await r.json()) as ChatResponse;
}

export async function sendVoice(audio: Blob, lang: Lang, sessionId?: string, segment?: Segment) {
  const form = new FormData();
  form.append("audio", audio, "question.webm");
  form.append("lang", lang);
  if (sessionId) form.append("session_id", sessionId);
  if (segment) form.append("segment", segment);
  const r = await fetch(`${BASE}/voice`, { method: "POST", body: form });
  if (!r.ok) throw new Error(`voice ${r.status}`);
  return (await r.json()) as VoiceResponse;
}

export async function speak(text: string, lang: Lang): Promise<Blob> {
  const r = await fetch(`${BASE}/tts`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, lang }),
  });
  if (!r.ok) throw new Error(`tts ${r.status}`);
  return r.blob();
}

export function base64ToBlob(b64: string, mime: string): Blob {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Blob([bytes], { type: mime });
}

/** Adresse du texte officiel, ouvert à la bonne page quand c'est un PDF. */
export function sourceLink(source: Source): string | null {
  if (source.url) return source.url;
  if (!source.document) return null;
  return `${BASE}/documents/${source.document}${source.page ? `#page=${source.page}` : ""}`;
}
