"""Synthèse vocale (TTS) avec minutage des mots pour les sous-titres et le lip-sync."""

import re
from typing import Protocol

from src.config import Settings
from src.schemas import WordTiming


class TTS(Protocol):
    async def synthesize(self, text: str, lang: str) -> tuple[bytes, list[WordTiming]]: ...


def clean_for_speech(text: str) -> str:
    """Retire ce qui ne doit pas être lu : références [..], markdown, URLs."""
    text = re.sub(r"\[[^\]]+\]", "", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[*_#`>]", "", text)
    text = text.replace("FCFA", "francs CFA")
    return re.sub(r"\s+", " ", text).strip()


class FakeTTS:
    async def synthesize(self, text: str, lang: str) -> tuple[bytes, list[WordTiming]]:
        words = clean_for_speech(text).split()
        timings = [
            WordTiming(word=w, offset_ms=i * 300, duration_ms=280) for i, w in enumerate(words)
        ]
        return b"", timings


class EdgeTTS:
    """Voix neuronales Microsoft via edge-tts (gratuit, idéal pour le prototype).

    Pour la production, passer à Azure Speech (SLA, événements de visèmes) ou à une voix
    personnalisée enregistrée avec le consentement d'une locutrice de la sous-région.
    """

    def __init__(self, voice_fr: str, voice_en: str) -> None:
        self.voices = {"fr": voice_fr, "en": voice_en}

    async def synthesize(self, text: str, lang: str) -> tuple[bytes, list[WordTiming]]:
        import edge_tts

        voice = self.voices.get(lang, self.voices["fr"])
        communicate = edge_tts.Communicate(clean_for_speech(text), voice, boundary="WordBoundary")
        audio = bytearray()
        timings: list[WordTiming] = []
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                # Unités de 100 ns -> millisecondes
                timings.append(
                    WordTiming(
                        word=chunk["text"],
                        offset_ms=chunk["offset"] // 10_000,
                        duration_ms=chunk["duration"] // 10_000,
                    )
                )
        return bytes(audio), timings


def build_tts(settings: Settings) -> TTS:
    if settings.tts_provider == "fake":
        return FakeTTS()
    return EdgeTTS(settings.tts_voice_fr, settings.tts_voice_en)
