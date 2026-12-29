import { useEffect, useRef, useState } from "react";
import {
  SEGMENTS,
  base64ToBlob,
  sendText,
  sendVoice,
  speak,
  type ChatResponse,
  type Segment,
  type Source,
  type WordTiming,
} from "./api";
import Avatar from "./components/Avatar";
import MicButton from "./components/MicButton";
import Sources from "./components/Sources";
import { useLipSync } from "./hooks/useLipSync";
import { useRecorder } from "./hooks/useRecorder";
import { AVATAR_NAME, T, type Lang } from "./i18n";

type Tab = "all" | Segment;
const TABS: Tab[] = ["all", ...SEGMENTS];

interface Turn {
  role: "user" | "assistant";
  text: string;
  sources?: Source[];
  grounded?: boolean;
  /** Question à reposer dans un onglet plus adapté. */
  suggestion?: { tab: Segment; question: string };
}

/** Une conversation par onglet : l'historique d'un domaine n'influence pas les autres. */
interface Conversation {
  sessionId?: string;
  turns: Turn[];
}

const welcomeFor = (tab: Tab, lang: Lang) =>
  tab === "all" ? T[lang].welcome : T[lang].tabWelcome(T[lang].tabs[tab]);

const newConversations = (lang: Lang) =>
  Object.fromEntries(
    TABS.map((tab) => [tab, { turns: [{ role: "assistant", text: welcomeFor(tab, lang) }] }]),
  ) as Record<Tab, Conversation>;

interface Spoken {
  text: string;
  timings: WordTiming[];
  audio: Blob | null;
}

const wordsOf = (text: string) => text.split(/\s+/).filter(Boolean);

export default function App() {
  const [lang, setLang] = useState<Lang>("fr");
  const [tab, setTab] = useState<Tab>("all");
  const [conversations, setConversations] = useState(() => newConversations("fr"));
  const subtitleBox = useRef<HTMLDivElement>(null);
  const { turns, sessionId } = conversations[tab];
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [soundOn, setSoundOn] = useState(true);
  const [subtitle, setSubtitle] = useState<{ text: string; timings: WordTiming[] }>({
    text: T.fr.welcome,
    timings: [],
  });
  const [error, setError] = useState("");
  const last = useRef<Spoken | null>(null);
  const turnsRef = useRef<HTMLDivElement>(null);
  const t = T[lang];
  const rec = useRecorder();
  const lip = useLipSync();

  // Fait défiler la conversation jusqu'au dernier message.
  useEffect(() => {
    turnsRef.current?.scrollTo({ top: turnsRef.current.scrollHeight });
  }, [turns]);

  const state = rec.recording ? "listening" : busy ? "thinking" : lip.speaking ? "speaking" : "idle";

  /**
   * L'assistante prononce un texte : audio du backend si possible, sinon parole simulée
   * (bouche animée et sous-titres) pour que l'avatar reste vivant.
   */
  async function say(text: string, audio: Blob | null = null, timings: WordTiming[] = [], sound = soundOn) {
    setSubtitle({ text, timings });
    const spoken: Spoken = { text, timings, audio };
    last.current = spoken;
    const count = timings.length || wordsOf(text).length;
    if (!sound) return lip.simulate(count);
    try {
      spoken.audio = audio ?? (await speak(text, lang));
      if (last.current !== spoken) return; // une autre réponse a pris la parole entre-temps
      await lip.play(spoken.audio, timings, count);
    } catch {
      if (last.current === spoken) lip.simulate(count);
    }
  }

  function addTurn(target: Tab, turn: Turn, sid?: string) {
    setConversations((prev) => {
      const c = prev[target];
      return { ...prev, [target]: { sessionId: sid ?? c.sessionId, turns: [...c.turns, turn] } };
    });
  }

  function addAnswer(target: Tab, question: string, r: ChatResponse) {
    const { answer: text, sources, grounded, suggested_segment } = r;
    const suggestion = suggested_segment ? { tab: suggested_segment, question } : undefined;
    addTurn(target, { role: "assistant", text, sources, grounded, suggestion }, r.session_id);
  }

  function openTab(next: Tab) {
    if (next === tab) return;
    lip.stop();
    last.current = null;
    setError("");
    setTab(next);
    const answers = conversations[next].turns.filter((turn) => turn.role === "assistant");
    setSubtitle({ text: answers[answers.length - 1].text, timings: [] });
  }

  async function ask(question: string, target: Tab = tab) {
    const q = question.trim();
    if (!q || busy || rec.recording) return;
    openTab(target);
    lip.stop();
    setError("");
    addTurn(target, { role: "user", text: q });
    setBusy(true);
    try {
      const r = await sendText(
        q,
        lang,
        conversations[target].sessionId,
        target === "all" ? undefined : target,
      );
      addAnswer(target, q, r);
      setBusy(false);
      // L'assistante lit aussi la réponse écrite.
      await say(r.answer);
    } catch {
      setError(t.error);
    } finally {
      setBusy(false);
    }
  }

  function onText(e: React.FormEvent) {
    e.preventDefault();
    const q = input;
    setInput("");
    void ask(q);
  }

  async function onMic() {
    setError("");
    if (!rec.recording) {
      lip.stop();
      try {
        await rec.start();
      } catch {
        setError(t.micError);
      }
      return;
    }
    const blob = await rec.stop();
    setBusy(true);
    try {
      const r = await sendVoice(blob, lang, sessionId, tab === "all" ? undefined : tab);
      addTurn(tab, { role: "user", text: r.transcript });
      addAnswer(tab, r.transcript, r);
      setBusy(false);
      const audio = r.audio_base64 ? base64ToBlob(r.audio_base64, r.audio_mime) : null;
      await say(r.answer, audio, r.word_timings);
    } catch {
      setError(t.error);
    } finally {
      setBusy(false);
    }
  }

  function changeLang(l: Lang) {
    if (l === lang) return;
    lip.stop();
    last.current = null;
    setLang(l);
    setConversations(newConversations(l));
    setSubtitle({ text: welcomeFor(tab, l), timings: [] });
    setError("");
  }

  function toggleSound() {
    const next = !soundOn;
    setSoundOn(next);
    if (!next) lip.stop();
  }

  function replay() {
    const l = last.current;
    if (l) void say(l.text, l.audio, l.timings);
    else void say(subtitle.text);
  }

  // Un long texte défile dans son cadre pour garder visible le mot prononcé.
  useEffect(() => {
    const box = subtitleBox.current;
    const word = box?.querySelector<HTMLElement>(".on");
    if (box) box.scrollTop = word ? word.offsetTop - box.clientHeight / 2 : 0;
  }, [lip.wordIndex, subtitle]);

  const words = subtitle.timings.length ? subtitle.timings.map((w) => w.word) : wordsOf(subtitle.text);

  return (
    <div className="page">
      <header>
        <div>
          <h1>{t.title}</h1>
          <p className="muted">{t.subtitle}</p>
        </div>
        <div className="lang" role="group" aria-label="Langue / Language">
          {(["fr", "en"] as Lang[]).map((l) => (
            <button key={l} className={l === lang ? "on" : ""} onClick={() => changeLang(l)}>
              {l.toUpperCase()}
            </button>
          ))}
        </div>
      </header>

      <nav className="tabs" aria-label={t.tabsLabel}>
        {TABS.map((id) => (
          <button
            key={id}
            aria-current={id === tab ? "true" : undefined}
            onClick={() => openTab(id)}
            disabled={busy || rec.recording}
          >
            {t.tabs[id]}
          </button>
        ))}
      </nav>

      <main>
        <section className="stage">
          <Avatar mouthOpen={lip.mouthOpen} state={state} />
          <p className="name">{AVATAR_NAME}</p>
          <div className="sub" aria-live="polite" ref={subtitleBox}>
            {busy
              ? t.thinking
              : rec.recording
                ? t.listening
                : words.map((w, i) => (
                    <span key={i}>
                      <span className={i === lip.wordIndex ? "on" : ""}>{w}</span>{" "}
                    </span>
                  ))}
          </div>
          <MicButton
            recording={rec.recording}
            disabled={busy}
            label={rec.recording ? t.listening : t.holdToTalk}
            onClick={onMic}
          />
          <p className="muted small">{rec.recording ? t.listening : t.holdToTalk}</p>
          <div className="sound">
            <button aria-pressed={soundOn} onClick={toggleSound}>
              {soundOn ? t.soundOn : t.soundOff}
            </button>
            <button onClick={replay} disabled={busy}>
              {t.replay}
            </button>
          </div>
        </section>

        <section className="chat">
          <div className="turns" ref={turnsRef}>
            {turns.map((turn, i) => (
              <div key={i} className={`turn ${turn.role === "user" ? "u" : "b"}`}>
                <p>{turn.text}</p>
                {turn.role === "assistant" &&
                  (turn.sources?.length ? (
                    <Sources sources={turn.sources} lang={lang} answered={turn.grounded !== false} />
                  ) : (
                    turn.grounded === false && <p className="muted small">{t.noSource}</p>
                  ))}
                {turn.suggestion && (
                  <button
                    className="redirect"
                    onClick={() => void ask(turn.suggestion!.question, turn.suggestion!.tab)}
                    disabled={busy}
                  >
                    {t.askInTab(t.tabs[turn.suggestion.tab])}
                  </button>
                )}
              </div>
            ))}
          </div>
          <div className="chips">
            {t.suggestions[tab].map((q) => (
              <button key={q} onClick={() => void ask(q)} disabled={busy}>
                {q}
              </button>
            ))}
          </div>
          {error && <p className="error">{error}</p>}
          <form onSubmit={onText}>
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={t.placeholder}
              maxLength={2000}
            />
            <button type="submit" disabled={busy || !input.trim()}>
              {t.send}
            </button>
          </form>
        </section>
      </main>

      <footer className="muted small">{t.disclaimer}</footer>
    </div>
  );
}
