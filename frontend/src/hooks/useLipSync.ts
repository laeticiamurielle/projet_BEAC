import { useEffect, useRef, useState } from "react";
import type { WordTiming } from "../api";

/**
 * Joue un audio et fournit :
 *  - mouthOpen (0..1) calculé sur l'énergie du signal (Web Audio AnalyserNode),
 *    ce qui marche avec n'importe quel moteur TTS ;
 *  - wordIndex, le mot en cours, à partir des minutages renvoyés par le TTS (sous-titres).
 * Pour un lip-sync plus fin, remplacer l'énergie par les visèmes d'Azure Speech.
 */
export function useLipSync() {
  const [mouthOpen, setMouthOpen] = useState(0);
  const [wordIndex, setWordIndex] = useState(-1);
  const [speaking, setSpeaking] = useState(false);
  const ctxRef = useRef<AudioContext | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const rafRef = useRef<number>(0);

  useEffect(() => () => cancelAnimationFrame(rafRef.current), []);

  async function play(blob: Blob, timings: WordTiming[] = []) {
    stop();
    if (!blob.size) return; // TTS désactivé (mode test) : rien à jouer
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
      analyser.getByteTimeDomainData(data);
      let sum = 0;
      for (const v of data) sum += ((v - 128) / 128) ** 2;
      const rms = Math.sqrt(sum / data.length);
      setMouthOpen((prev) => prev * 0.5 + Math.min(1, rms * 6) * 0.5);

      const t = audio.currentTime * 1000;
      let idx = -1;
      for (let i = 0; i < timings.length; i++) if (timings[i].offset_ms <= t) idx = i;
      setWordIndex(idx);

      rafRef.current = requestAnimationFrame(tick);
    };

    audio.onended = () => {
      cancelAnimationFrame(rafRef.current);
      setMouthOpen(0);
      setSpeaking(false);
    };
    await audio.play();
    setSpeaking(true);
    tick();
  }

  function stop() {
    cancelAnimationFrame(rafRef.current);
    audioRef.current?.pause();
    setMouthOpen(0);
    setSpeaking(false);
    setWordIndex(-1);
  }

  return { mouthOpen, wordIndex, speaking, play, stop };
}
