import { useState } from "react";
import { base64ToBlob, sendText, sendVoice, speak, type Source, type WordTiming } from "./api";
import Avatar from "./components/Avatar";
import MicButton from "./components/MicButton";
import Sources from "./components/Sources";
import { useLipSync } from "./hooks/useLipSync";
import { useRecorder } from "./hooks/useRecorder";
import { AVATAR_NAME, T, type Lang } from "./i18n";

interface Turn {
  role: "user" | "assistant";
  text: string;
  sources?: Source[];
  grounded?: boolean;
}

export default function App() {
  const [lang, setLang] = useState<Lang>("fr");
  const [sessionId, setSessionId] = useState<string>();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [subtitle, setSubtitle] = useState<{ text: string; timings: WordTiming[] }>({
    text: "",
    timings: [],
  });
  const [error, setError] = useState("");
  const t = T[lang];
  const rec = useRecorder();
  const lip = useLipSync();

  const state = rec.recording ? "listening" : busy ? "thinking" : lip.speaking ? "speaking" : "idle";

  function addAnswer(answer: string, sources: Source[], grounded: boolean, sid: string) {
    setSessionId(sid);
    setTurns((prev) => [...prev, { role: "assistant", text: answer, sources, grounded }]);
  }

  async function onText(e: React.FormEvent) {
    e.preventDefault();
    const q = input.trim();
    if (!q || busy) return;
    setInput("");
    setError("");
    setTurns((prev) => [...prev, { role: "user", text: q }]);
    setBusy(true);
    try {
      const r = await sendText(q, lang, sessionId);
      addAnswer(r.answer, r.sources, r.grounded, r.session_id);
      setSubtitle({ text: r.answer, timings: [] });
      // L'assistante lit aussi la réponse écrite.
      lip.play(await speak(r.answer, lang)).catch(() => undefined);
    } catch {
      setError(t.error);
    } finally {
      setBusy(false);
    }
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
      const r = await sendVoice(blob, lang, sessionId);
      setTurns((prev) => [...prev, { role: "user", text: r.transcript }]);
      addAnswer(r.answer, r.sources, r.grounded, r.session_id);
      setSubtitle({ text: r.answer, timings: r.word_timings });
      if (r.audio_base64) await lip.play(base64ToBlob(r.audio_base64, r.audio_mime), r.word_timings);
    } catch {
      setError(t.error);
    } finally {
      setBusy(false);
    }
  }

  const words = subtitle.timings.length ? subtitle.timings.map((w) => w.word) : [];

  return (
    <div className="page">
      <header>
        <div>
          <h1>{t.title}</h1>
          <p className="muted">{t.subtitle}</p>
        </div>
        <div className="lang" role="group" aria-label="Langue / Language">
          {(["fr", "en"] as Lang[]).map((l) => (
            <button key={l} className={l === lang ? "active" : ""} onClick={() => setLang(l)}>
              {l.toUpperCase()}
            </button>
          ))}
        </div>
      </header>

      <main>
        <section className="stage">
          <Avatar mouthOpen={lip.mouthOpen} state={state} />
          <p className="name">{AVATAR_NAME}</p>
          <div className="subtitle" aria-live="polite">
            {busy
              ? t.thinking
              : rec.recording
                ? t.listening
                : words.length
                  ? words.map((w, i) => (
                      <span key={i} className={i === lip.wordIndex ? "word--on" : ""}>
                        {w}{" "}
                      </span>
                    ))
                  : subtitle.text || t.welcome}
          </div>
          <MicButton
            recording={rec.recording}
            disabled={busy}
            label={rec.recording ? t.listening : t.holdToTalk}
            onClick={onMic}
          />
          <p className="muted small">{rec.recording ? t.listening : t.holdToTalk}</p>
        </section>

        <section className="chat">
          <div className="turns">
            {turns.map((turn, i) => (
              <div key={i} className={`turn turn--${turn.role}`}>
                <p>{turn.text}</p>
                {turn.role === "assistant" &&
                  (turn.sources?.length ? (
                    <Sources sources={turn.sources} label={t.sources} />
                  ) : (
                    turn.grounded === false && <p className="muted small">{t.noSource}</p>
                  ))}
              </div>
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
