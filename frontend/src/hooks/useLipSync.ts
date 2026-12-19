import { useEffect, useRef, useState } from "react";
import type { WordTiming } from "../api";

/**
 * Fait parler l'avatar et fournit :
 *  - mouthOpen (0..1) calculé sur l'énergie du signal (Web Audio AnalyserNode),
 *    ce qui marche avec n'importe quel moteur TTS ;
 *  - wordIndex, le mot en cours pour les sous-titres. Il vient des minutages du TTS
 *    quand il y en a, sinon il est estimé à partir de la durée de l'audio.
 *
 * Sans audio (son coupé, TTS désactivé ou en erreur), `simulate` anime quand même la
 * bouche et les sous-titres, comme dans le prototype.
 * Pour un lip-sync plus fin, remplacer l'énergie par les visèmes d'Azure Speech.
 */
export function useLipSync() {
  const [mouthOpen, setMouthOpen] = useState(0);
  const [wordIndex, setWordIndex] = useState(-1);
  const [speaking, setSpeaking] = useState(false);
  const ctxRef = useRef<AudioContext | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const rafRef = useRef<number>(0);
  const tokenRef = useRef(0);

  useEffect(() => () => stop(), []);

  function finish(token: number) {
    if (token !== tokenRef.current) return;
    cancelAnimationFrame(rafRef.current);
    setMouthOpen(0);
    setSpeaking(false);
    setWordIndex(-1);
  }

  /** Joue un audio. `wordCount` sert à estimer le mot en cours quand il n'y a pas de minutages. */
  async function play(blob: Blob, timings: WordTiming[] = [], wordCount = 0) {
    stop();
    const token = tokenRef.current;
    if (!blob.size) throw new Error("audio vide"); // TTS désactivé : l'appelant simule
    const ctx = ctxRef.current ?? new AudioContext();
    ctxRef.current = ctx;
    await ctx.resume();

    const audio = new Audio(URL.createObjectURL(blob));
    audioRef.current = audio;
    const source = ctx.createMediaElementSource(audio);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 512;
    source.connect(analyser);
    analyser.connect(ctx.destination);
    const data = new Uint8Array(analyser.fftSize);

    const tick = () => {
      if (token !== tokenRef.current) return;
      analyser.getByteTimeDomainData(data);
      let sum = 0;
      for (const v of data) sum += ((v - 128) / 128) ** 2;
      const rms = Math.sqrt(sum / data.length);
      setMouthOpen((prev) => prev + (Math.min(1, rms * 6) - prev) * 0.35);

      const t = audio.currentTime * 1000;
      let idx = -1;
      if (timings.length) {
        for (let i = 0; i < timings.length; i++) if (timings[i].offset_ms <= t) idx = i;
      } else if (wordCount && audio.duration) {
        idx = Math.min(wordCount - 1, Math.floor((audio.currentTime / audio.duration) * wordCount));
      }
      setWordIndex(idx);

      rafRef.current = requestAnimationFrame(tick);
    };

    audio.onended = () => finish(token);
    await audio.play();
    setSpeaking(true);
    tick();
  }

  /** Parole simulée, sans audio : bouche animée et un mot surligné toutes les 330 ms. */
  function simulate(wordCount: number) {
    stop();
    const token = tokenRef.current;
    const start = performance.now();
    let open = 0;
    setSpeaking(true);
    const tick = () => {
      if (token !== tokenRef.current) return;
      const now = performance.now();
      const idx = Math.floor((now - start) / 330);
      if (idx >= wordCount) return finish(token);
      const s = now / 1000;
      const target = Math.max(0, 0.35 + 0.35 * Math.sin(s * 17) + 0.25 * Math.sin(s * 7.3)) * (Math.random() * 0.4 + 0.7);
      open += (target - open) * 0.35;
      setMouthOpen(open);
      setWordIndex(idx);
      rafRef.current = requestAnimationFrame(tick);
    };
    tick();
  }

  function stop() {
    tokenRef.current++;
    cancelAnimationFrame(rafRef.current);
    audioRef.current?.pause();
    audioRef.current = null;
    setMouthOpen(0);
    setSpeaking(false);
    setWordIndex(-1);
  }

  return { mouthOpen, wordIndex, speaking, play, simulate, stop };
}
