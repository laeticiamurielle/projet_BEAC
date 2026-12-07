"""Reconnaissance vocale (ASR). faster-whisper par défaut, chargé à la demande."""

import tempfile
from typing import Protocol

from src.config import Settings


class ASR(Protocol):
    def transcribe(self, audio: bytes, lang: str | None = None) -> tuple[str, str]:
        """Renvoie (texte, langue détectée)."""
        ...


class FakeASR:
    """Pour les tests : l'« audio » est du texte UTF-8."""

    def transcribe(self, audio: bytes, lang: str | None = None) -> tuple[str, str]:
        return audio.decode("utf-8", errors="ignore").strip(), lang or "fr"


class WhisperASR:
    def __init__(self, model_size: str = "small") -> None:
        from faster_whisper import WhisperModel

        # int8 sur CPU : bon compromis vitesse/qualité pour un serveur sans GPU.
        self.model = WhisperModel(model_size, device="auto", compute_type="int8")

    def transcribe(self, audio: bytes, lang: str | None = None) -> tuple[str, str]:
        with tempfile.NamedTemporaryFile(suffix=".webm") as f:
            f.write(audio)
            f.flush()
            segments, info = self.model.transcribe(
                f.name,
                language=lang,
                vad_filter=True,
                # Vocabulaire du domaine : aide à reconnaître les sigles.
                initial_prompt="BEAC, COBAC, CEMAC, FCFA, microfinance, mobile money, compte "
                "bancaire, réclamation.",
            )
            text = " ".join(s.text.strip() for s in segments)
        return text.strip(), info.language


def build_asr(settings: Settings) -> ASR:
    if settings.asr_provider == "fake":
        return FakeASR()
    return WhisperASR(settings.whisper_model)
